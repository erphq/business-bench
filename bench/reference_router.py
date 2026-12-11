"""Reference desk agent. The controller handles HTTP and JSON, never executing model output on the host."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

URL = 'https://openrouter.ai/api/v1/chat/completions'
SYSTEM = """Complete the business request using the files in your working directory. Use run_python
to inspect inputs, create the requested files and verify them. Each call starts a fresh Python 3
process in an offline container. Only the working directory persists. Print what you need to see.
You have pandas, openpyxl, xlsxwriter, pypdf, pdfplumber, python-docx, Pillow and reportlab.
Calls have a 60-second limit and return at most 16000 bytes. Finish with a brief answer."""
TOOL = dict(type='function', function=dict(
    name='run_python', description='Run Python against the task files and return stdout and stderr.',
    parameters=dict(type='object', properties={'code': dict(type='string')},
                    required=['code'], additionalProperties=False)))


def request(payload, timeout):
    req = Request(URL, data=json.dumps(payload).encode(), headers={
        'Content-Type': 'application/json', 'Authorization': 'Bearer ' + os.environ['OPENROUTER_API_KEY']})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def run_python(code, workspace, config, name):
    image = config['image_id']
    if sys.platform != 'linux' or not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('The reference tool requires a local Linux Docker image ID')
    # Fixed entrypoint and command. Never interpolate tool input into arguments or shell strings.
    cmd = ['docker', 'run', '--rm', '--pull=never', '--name', name, '-i', '--network=none',
           '--cap-drop=ALL', '--security-opt=no-new-privileges', '--read-only', '--tmpfs', '/tmp:size=128m',
           '--cpus', config['cpus'], '--memory', config['memory'], '--pids-limit', '128',
           '--user', f'{os.getuid()}:{os.getgid()}', '--mount', f'type=bind,src={workspace},dst=/work',
           '-w', '/work', '--entrypoint', '/bin/bash', image, '-o', 'pipefail', '-c',
           'timeout -k 3 60 env -i PATH=/usr/bin:/bin HOME=/tmp python3 -I - 2>&1 | head -c 16000']
    # Match the Docker CLI context used for image inspection and timeout cleanup, without forwarding API keys.
    docker_env = {key: value for key, value in os.environ.items()
                  if key in ('PATH', 'HOME', 'XDG_RUNTIME_DIR', 'DOCKER_CONTEXT', 'DOCKER_HOST',
                             'DOCKER_CONFIG', 'DOCKER_CERT_PATH', 'DOCKER_TLS_VERIFY')}
    result = subprocess.run(cmd, input=code.encode(), stdout=subprocess.PIPE, env=docker_env)
    if result.returncode in (125, 126, 127):
        raise RuntimeError('Docker failed to start the reference tool')
    return f'Exit {result.returncode}\n' + result.stdout[:16000].decode(errors='replace')


def token_counts(data, config):
    if data.get('model') not in (config['model'], config['revision']) or 'error' in data:
        raise ValueError('Provider error or unexpected response model')
    if data.get('provider') != config['provider_name']:
        raise ValueError('Missing or unexpected serving provider')
    usage = data.get('usage') or {}
    counts = dict(input=usage.get('prompt_tokens'), output=usage.get('completion_tokens'),
                  cached_input=(usage.get('prompt_tokens_details') or {}).get('cached_tokens', 0),
                  reasoning=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens', 0))
    if (any(type(n) is not int or n < 0 for n in counts.values()) or not counts['input']
            or counts['cached_input'] > counts['input'] or counts['reasoning'] > counts['output']):
        raise ValueError('Incomplete or invalid token usage')
    return dict(requests=1, **counts)


def evaluate(prompt, config, deadline, trace, tool):
    messages = [dict(role='system', content=SYSTEM), dict(role='user', content=prompt)]
    totals = {}
    for _ in range(config['max_iterations']):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        data = request(dict(model=config['model'], messages=messages, tools=[TOOL], stream=False,
                            reasoning=dict(effort='high'), max_tokens=config['max_tokens'],
                            provider=dict(only=[config['provider']], allow_fallbacks=False, require_parameters=True)),
                       remaining)
        counts = token_counts(data, config)
        for key, value in counts.items():
            totals[key] = totals.get(key, 0) + value
        choice = data['choices'][0]
        if choice.get('error') or choice.get('finish_reason') == 'error':
            raise ValueError('Provider returned an error')
        message = choice['message']
        trace.write(json.dumps(dict(id=data.get('id'), model=data['model'], provider=data['provider'],
                                    tokens=counts, finish=choice.get('finish_reason'))) + '\n')
        trace.flush()
        calls = message.get('tool_calls') or []
        if not calls:
            break
        # Retain the provider's reasoning_details and call IDs for multi-step models.
        messages.append(message)
        for call in calls:
            if time.monotonic() >= deadline:
                break
            function = call['function']
            try:
                code = json.loads(function['arguments'])['code']
                if function['name'] != 'run_python' or not isinstance(code, str):
                    raise ValueError
            except (KeyError, TypeError, ValueError):
                output = 'Call run_python with a JSON object containing a code string.'
            else:
                output = tool(code)
            messages.append(dict(role='tool', tool_call_id=call['id'], content=output))
    if not totals:
        raise ValueError('No model requests completed')
    return dict(**totals, by_model={config['model']: totals})


def main():
    if sys.platform != 'linux':
        raise SystemExit('Use the Linux Docker matrix runner')
    workspace, prompt, out = map(Path, sys.argv[1:])
    config = json.loads(os.environ['BENCH_REFERENCE_CONFIG'])
    deadline = time.monotonic() + int(os.environ['BENCH_TIMEOUT_MS']) / 1000
    with (out / 'requests.jsonl').open('x') as trace:
        usage = evaluate(prompt.read_text(), config, deadline, trace,
                         lambda code: run_python(code, workspace, config, os.environ['BENCH_CONTAINER_NAME']))
    (out / 'usage.json').write_text(json.dumps(usage))
    if time.monotonic() >= deadline:
        raise SystemExit(124)


if __name__ == '__main__':
    main()
