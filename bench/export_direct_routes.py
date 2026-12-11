"""Regrade a complete private direct-route run or verify its redacted ledger offline.

Public verification checks the catalog, prompts, scorer, checksum and row arithmetic.
Only a private export can replay answers or compare usage and costs with receipts.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re

import direct_routes as routes
from direct_routes import pilot
from export_direct_pilot import canonical, inventory, load, require

# Pin public display names as well as catalog endpoint tags. Never copy arbitrary
# strings from an API response or the private plan into a public provider field.
PROVIDERS = {
    'openai': 'OpenAI', 'anthropic': 'Anthropic', 'google-ai-studio': 'Google AI Studio',
    'xai': 'xAI', 'alibaba': 'Alibaba', 'minimax': 'Minimax', 'deepseek': 'DeepSeek',
    'z-ai/fp8': 'Z.AI', 'moonshotai/mxfp4': 'Moonshot AI', 'mistral/zdr': 'Mistral',
    'together': 'Together', 'stepfun/fp8': 'StepFun', 'tencent/fp4': 'Tencent',
    'baidu': 'Baidu', 'xiaomi/fp8': 'Xiaomi', 'amazon-bedrock/global': 'Amazon Bedrock',
    'cohere/fp8': 'Cohere', 'nvidia': 'Nvidia',
}
FIELDS = {'model', 'task', 'provider', 'seconds', 'started', 'response_sha256', 'passed', 'finish',
          'required', 'met', 'reported_usd', 'usage'}


def plan(cells):
    require(isinstance(cells, list) and cells and all(re.fullmatch('[a-z0-9-]+', c) for c in cells),
            'Invalid cells')
    spec = routes.plan(','.join(cells))
    require(list(spec['arms']) == cells and len(spec['prompts']) == 8, 'Unexpected route plan')
    require(__debug__, 'Enable assertions for frozen scorer verification')
    routes.matrix.desk.scorer_fingerprint()
    for arm in spec['arms'].values():
        config = arm['configuration']
        config['provider_name'] = PROVIDERS[config['provider']]
    return spec


def header(spec):
    options = {} if routes.MAX_TOKENS == 8192 else {'max_tokens': routes.MAX_TOKENS}
    return dict(**options, schema='direct-routes-v1', client='OpenRouter', cells=list(spec['arms']),
                prompts=spec['prompts'], scorer_manifest_sha256=spec['scorer_manifest_sha256'])


def jobs(spec):
    cells = list(spec['arms'])
    for i, task in enumerate(pilot.TASKS):
        offset = i % len(cells)
        for cell in cells[offset:] + cells[:offset]:
            yield cell, task, spec['arms'][cell]['configuration']


def verify(public):
    spec = plan(public['cells'])
    rows = public['attempts']
    payload = dict(**header(spec), attempts=rows)
    require(public == dict(**payload, sha256=pilot.sha(canonical(payload))), 'Invalid metadata or checksum')
    require(isinstance(rows, list) and len(rows) == spec['attempts'], 'Incomplete route run')
    counts = {task: routes.required_count(task) for task in pilot.TASKS}
    for row, (_, task, config) in zip(rows, jobs(spec)):
        require(set(row) == FIELDS and row['task'] == task and row['model'] == config['model']
                and row['provider'] == config['provider_name'], 'Route or task mismatch')
        require(re.fullmatch('[a-f0-9]{64}', row['response_sha256']), 'Invalid response digest')
        started = datetime.fromisoformat(row['started'])
        require(started.tzinfo == timezone.utc and started.isoformat(timespec='seconds') == row['started']
                and type(row['seconds']) in (float, int) and 0 < row['seconds'] <= 1200
                and round(row['seconds'], 3) == row['seconds'], 'Invalid timestamp or duration')
        require(routes.reported_cost({'usage': {'cost': row['reported_usd']}}) is not None,
                'Missing provider-reported charge')
        if config['model'].endswith(':free'):
            require(row['reported_usd'] == 0, 'Unexpected charge on a free route')
        u = row['usage']
        require(set(u) == {'input', 'output', 'requests', 'cached_input', 'reasoning'}
                and all((k == 'reasoning' and n is None) or (type(n) is int and 0 <= n < 2**53)
                        for k, n in u.items())
                and u['requests'] == 1 and u['input'] > 0 and u['cached_input'] <= u['input']
                and routes.valid_receipt_usage(config, u), 'Invalid usage')
        require(type(row['required']) is int and row['required'] == counts[task] > 0,
                'Invalid required check count')
        if row['finish'] == 'length':
            require(row['met'] is None and row['passed'] is False, 'Truncated deliverable must fail ungraded')
        else:
            require(row['finish'] == 'stop' and type(row['met']) is int and 0 <= row['met'] <= counts[task]
                    and row['passed'] is (row['met'] == counts[task]), 'Inconsistent grade')


def export(folder):
    recorded = load((folder / 'plan.json').read_bytes())
    spec = plan(list(recorded['arms']))
    available = Decimal(recorded.pop('initial_available_usd'))
    cap = Decimal(recorded.pop('max_usd'))
    require(cap.is_finite() and (0 < available <= cap or (available == cap == 0 and routes.free_plan(spec)))
            and canonical(spec) == canonical(recorded),
            'Run plan mismatch')
    inventory(folder, spec['arms'], ['plan.json', 'attempts.jsonl'])
    for cell in spec['arms']:
        inventory(folder / cell, pilot.TASKS, [])
    lines = (folder / 'attempts.jsonl').read_bytes().splitlines()
    require(len(lines) == spec['attempts'], 'Incomplete route run')
    rows = []
    for line, (cell, task, config) in zip(lines, jobs(spec)):
        row = load(line)
        work = folder / cell / task
        target = pilot.TASKS[task]
        inventory(work, [], ['request.json', 'response.json', 'grade.json', target])
        expected = routes.payload(config, pilot.prompt(task))
        require(canonical(load((work / 'request.json').read_bytes())) == canonical(expected), 'Request mismatch')
        raw = load((work / 'response.json').read_bytes())
        answer, usage, grade = routes.grade_receipt(task, raw, config)
        finish = raw['choices'][0]['finish_reason']
        cost = routes.reported_cost(raw)
        require(cost is not None and (available > 0 or cap == cost == 0), 'Missing charge or empty budget')
        available -= Decimal(str(cost))
        require(available >= 0, 'Run exceeded budget')
        require((work / target).read_bytes() == answer, 'Response mismatch')
        require(grade['task'] == task and not grade['grader_errors']
                and canonical(load((work / 'grade.json').read_bytes())) == canonical(grade), 'Grade mismatch')
        checks = [c for c in grade['checks'] if c['required']]
        required = grade['required'] if finish == 'length' else len(checks)
        met = None if finish == 'length' else sum(c['passed'] for c in checks)
        clean = dict(model=config['model'], task=task, provider=config['provider_name'],
                     started=row['started'], seconds=row['seconds'], reported_usd=cost, usage=usage,
                     response_sha256=pilot.sha(answer), passed=grade['passed'],
                     required=required, met=met)
        require(canonical(row) == canonical(dict(**clean, cell=cell, returned_model=raw['model'])),
                'Private ledger mismatch')
        rows.append(dict(**clean, finish=finish))
    public = dict(**header(spec), attempts=rows)
    public['sha256'] = pilot.sha(canonical(public))
    verify(public)
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', nargs='?', type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--output', type=Path)
    action.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if bool(args.run) != bool(args.output):
        parser.error('Specify RUN --output FILE or --verify FILE')
    try:
        if args.verify:
            verify(load(args.verify.read_bytes()))
            print('Verified direct-route ledger')
        else:
            data = export(args.run)
            routes.matrix.save(args.output, data)
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, AttributeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
