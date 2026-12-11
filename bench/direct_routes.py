"""Plan the eight direct-output tasks offline or run them on pinned OpenRouter routes."""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
import math
import os
from pathlib import Path
import time
from urllib.request import Request, urlopen

import yaml

import desk_matrix as matrix
import direct_pilot as pilot
import reference_router as router

MAX_TOKENS = 8192
MAX_XAI_REASONING = 65536  # Local audit ceiling for reasoning outside the answer limit.
INCONSISTENT_REASONING_ROUTES = {('cohere/command-a-plus', 'cohere/fp8'),
                                 ('baidu/ernie-5.5-flash-preview', 'baidu'),
                                 ('xiaomi/mimo-v2.6-pro', 'xiaomi/fp8')}


def plan(cells):
    rows = json.loads(matrix.CATALOG.read_text())
    if cells != 'all':
        rows.extend(json.loads(Path(__file__).with_name('direct_free.json').read_text()))
    catalog = {r['cell']: r for r in rows}
    if len(rows) != len(catalog) or len({r['model'] for r in rows}) != len(rows):
        raise ValueError('Duplicate catalog entry')
    arms = {name: dict(configuration=dict(**catalog[name], max_tokens=MAX_TOKENS))
            for name in matrix.select(cells, catalog)}
    # At launch the native routes rejected the very first requests (HTTP 404).
    # Pin the same two published model versions on one available host instead.
    for cell in ('deepseek-flash', 'deepseek-pro'):
        if cell in arms:
            arms[cell]['configuration']['provider'] = 'alibaba'
    return dict(arms=arms, prompts={t: pilot.sha(pilot.prompt(t).encode()) for t in pilot.TASKS},
                scorer_manifest_sha256=matrix.desk.SCORER_HASH, reasoning='medium', tool_choice='none',
                attempts=len(pilot.TASKS) * len(arms))


def payload(config, text):
    request = dict(model=config['model'], messages=[dict(role='user', content=text)],
                   provider=dict(only=[config['provider']], allow_fallbacks=False, require_parameters=True),
                   max_tokens=MAX_TOKENS, reasoning=dict(effort='medium'), stream=False)
    # These four endpoints report supports_tool_choice.none=false. No request
    # declares tools, and validate() rejects any tool activity on every route.
    if config['model'] not in {'z-ai/glm-5.4', 'stepfun/step-5', 'xiaomi/mimo-v2.6-pro', 'cohere/command-a-plus'}:
        request['tool_choice'] = 'none'
    return request


def check_budget(cap):
    if not cap.is_finite() or cap <= 0:
        raise ValueError('Specify a finite, positive --max-usd')
    key = os.environ.get('OPENROUTER_API_KEY', '').strip()
    if not key:
        raise ValueError('Set OPENROUTER_API_KEY to a dedicated capped key')
    request = Request('https://openrouter.ai/api/v1/key', headers={'Authorization': 'Bearer ' + key})
    with urlopen(request, timeout=20) as response:
        data = json.load(response, parse_float=Decimal)['data']
    limit, remaining = data.get('limit'), data.get('limit_remaining')
    if (any(type(v) not in (int, Decimal) or not math.isfinite(v) for v in (limit, remaining))
            or not 0 < remaining <= limit <= cap or data.get('limit_reset') is not None):
        raise ValueError('Use a nonresetting funded key with a limit no greater than --max-usd')
    return remaining


def reported_cost(data):
    cost = (data.get('usage') or {}).get('cost')
    if cost is not None and (type(cost) not in (float, int) or not math.isfinite(cost) or cost < 0):
        raise ValueError('Invalid reported cost')
    return cost


def _receipt_counts(raw, config):
    usage = raw.get('usage') or {}
    prompt, output = usage.get('prompt_tokens'), usage.get('completion_tokens')
    reasoning = (usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
    if ((config['model'], config['provider']) in INCONSISTENT_REASONING_ROUTES
            and type(reasoning) is int and type(output) is int and reasoning > output):
        # Validate the billed totals independently. Leave the original receipt
        # intact and explicitly withhold the inconsistent component.
        total = usage.get('total_tokens')
        if type(prompt) is not int or type(total) is not int or total != prompt + output:
            raise ValueError('Cannot verify billed token totals')
        billed = {k: v for k, v in usage.items() if k != 'completion_tokens_details'}
        counts = router.token_counts(dict(raw, usage=billed), config)
        return dict(counts, reasoning=None)
    return router.token_counts(raw, config)


def valid_receipt_usage(config, usage):
    output, reasoning = usage['output'], usage['reasoning']
    if reasoning is None:
        return (config['model'], config['provider']) in INCONSISTENT_REASONING_ROUTES and 0 < output <= MAX_TOKENS
    if not 0 <= reasoning <= output or output <= 0:
        return False
    # Grok receipts include separately counted reasoning in the billed output.
    # Preserve both counters and apply the requested maximum to the answer only.
    if (config['model'], config['provider']) == ('x-ai/grok-4.7', 'xai'):
        return reasoning <= MAX_XAI_REASONING and output - reasoning <= MAX_TOKENS
    return output <= MAX_TOKENS


def _completion(data, config, *, allow_length):
    tokens = _receipt_counts(data, config) if allow_length else router.token_counts(data, config)
    if config['model'].endswith(':free') and reported_cost(data) != 0:
        raise ValueError('Expected a reported zero charge for a free route')
    valid = valid_receipt_usage(config, tokens) if allow_length else 0 < tokens['output'] <= MAX_TOKENS
    if not valid or data['usage'].get('is_byok'):
        raise ValueError('Invalid completion usage or external billing')
    if len(data['choices']) != 1:
        raise ValueError('Expected one completion')
    choice = data['choices'][0]
    message = choice['message']
    truncated = allow_length and choice.get('finish_reason') == 'length'
    text = message.get('content')
    if truncated and text is None:
        text = ''
    if (choice.get('error') or (not truncated and choice.get('finish_reason') != 'stop')
            or message.get('role') != 'assistant'
            or message.get('tool_calls') or message.get('function_call') or message.get('refusal')
            or not isinstance(text, str) or (not truncated and not text.strip())):
        raise ValueError('Incomplete, refused or tool-bearing completion')
    if (any((data['usage'].get('server_tool_use') or {}).values())
            or (data['usage'].get('cost_details') or {}).get('server_tool_cost')):
        raise ValueError('Unexpected server tool usage')
    return text.encode(), tokens


def validate(data, config):
    """The original live runner stops on a truncated completion."""
    return _completion(data, config, allow_length=False)


def required_count(task):
    if task not in pilot.TASKS:
        raise ValueError('Unknown direct task')
    path = pilot.SCORER.parent / 'tasks/desk' / task / 'task.yaml'
    return sum(bool(c.get('required', True)) for c in yaml.safe_load(path.read_text())['checks'])


def grade_receipt(task, raw, config):
    """Replay a billed response. An unfinished deliverable fails without grading a fragment."""
    if config.get('max_tokens') != MAX_TOKENS or reported_cost(raw) is None:
        raise ValueError('Expected the fixed completion limit and an explicit charge')
    answer, usage = _completion(raw, config, allow_length=True)
    count = required_count(task)
    if raw['choices'][0]['finish_reason'] == 'length':
        grade = dict(task=task, passed=False, finish='length', required=count, met=None,
                     checks=[], grader_errors=[])
    else:
        grade = pilot.grade(task, answer)
        if (grade['task'] != task or grade['grader_errors']
                or sum(c['required'] for c in grade['checks']) != count):
            raise ValueError('Invalid frozen grade for ' + task)
    return answer, usage, grade


def free_plan(spec):
    return bool(spec['arms']) and all(a['configuration']['model'].endswith(':free') for a in spec['arms'].values())


def check_free(spec):
    if not os.environ.get('OPENROUTER_API_KEY', '').strip() or not free_plan(spec):
        raise ValueError('Zero budget requires a key and explicitly free routes only')
    for arm in spec['arms'].values():
        config = arm['configuration']
        endpoint = next((e for e in matrix.fetch('/' + config['model'] + '/endpoints')['endpoints']
                         if e['tag'] == config['provider'] and e['status'] == 0), None)
        rates = endpoint['pricing'] if endpoint else {}
        if any(Decimal(str(rates.get(k, '1' if k in ('prompt', 'completion') else '0'))) != 0
               for k in ('prompt', 'completion', 'internal_reasoning', 'request', 'input_cache_read', 'input_cache_write')):
            raise ValueError('Expected a free text endpoint')


def execute(spec, folder, cap, *, budget=None, prefix=None):
    if not __debug__:
        raise ValueError('Enable Python assertions for scorer verification')
    matrix.desk.scorer_fingerprint()
    free = cap.is_zero()
    if free:
        check_free(spec)
    if budget is not None:
        if free or cap != budget.cap:
            raise ValueError('Invalid shared budget')
        remaining = budget.available()
    else:
        remaining = Decimal(0) if free else check_budget(cap)
    matrix.check_routes(spec)
    folder.mkdir(mode=0o700)
    names = list(spec['arms'])
    previous = []
    if prefix is not None:
        previous = [json.loads(line) for line in (prefix / 'attempts.jsonl').read_text().splitlines()]
        if len(names) != 1 or not previous or len(previous) > len(pilot.TASKS):
            raise ValueError('Expected an interrupted single-model run')
        if [r['task'] for r in previous] != list(pilot.TASKS)[:len(previous)]:
            raise ValueError('Non-contiguous prefix')
        if set(p.name for p in (prefix / names[0]).iterdir()) != {r['task'] for r in previous}:
            raise ValueError('Unrecorded or missing attempt')
    # The shared wallet only reserves new calls. The exported evidence includes
    # all attempts in this cell, including the prefix already charged to its prior wallet.
    prior_cost = sum((Decimal(str(row['reported_usd'])) for row in previous), Decimal(0))
    if not prior_cost.is_finite() or prior_cost < 0:
        raise ValueError('Invalid cost in replay prefix')
    remaining += prior_cost
    matrix.save(folder / 'plan.json', dict(**spec, max_usd=str(cap + prior_cost),
                                          initial_available_usd=str(remaining)))
    with (folder / 'attempts.jsonl').open('x') as ledger:
        for i, task in enumerate(pilot.TASKS):
            text = pilot.prompt(task)
            if pilot.sha(text.encode()) != spec['prompts'][task]:
                raise ValueError('Input changed after planning')
            offset = i % len(names)
            for name in names[offset:] + names[:offset]:
                if not free and remaining <= 0:
                    raise ValueError('Spending limit reached. Stopped before further requests.')
                config = spec['arms'][name]['configuration']
                work = folder / name / task
                work.mkdir(parents=True)
                req = payload(config, text)
                matrix.save(work / 'request.json', req)
                row = dict(task=task, cell=name, model=config['model'], started=matrix.utc(), reported_usd=None)
                try:
                    if i < len(previous):
                        original = prefix / name / task
                        if json.loads((original / 'request.json').read_text()) != req:
                            raise ValueError('Attempted to change an existing request')
                        data = json.loads((original / 'response.json').read_text())
                        row.update(started=previous[i]['started'], seconds=previous[i]['seconds'])
                    else:
                        if budget is not None:
                            budget.reserve(config, task, text)
                        start = time.monotonic()
                        data = router.request(req, 1200)
                        row['seconds'] = round(time.monotonic() - start, 3)
                    matrix.save(work / 'response.json', data)
                    cost = reported_cost(data)
                    if budget is not None and cost is not None and i >= len(previous):
                        budget.settle(config, task, cost)
                    row.update(reported_usd=cost, provider=data.get('provider'), returned_model=data.get('model'))
                    if budget is not None or prefix is not None:
                        answer, usage, grade = grade_receipt(task, data, config)
                    else:
                        answer, usage = validate(data, config)
                        grade = pilot.grade(task, answer)
                    row.update(usage=usage, response_sha256=pilot.sha(answer))
                    (work / pilot.TASKS[task]).write_bytes(answer)
                    matrix.save(work / 'grade.json', grade)
                    required = [c for c in grade['checks'] if c['required']]
                    row.update(passed=grade['passed'], required=len(required), met=sum(c['passed'] for c in required))
                    if grade.get('finish') == 'length':
                        row.update(required=grade['required'], met=None)
                    if i < len(previous) and any(row[k] != v for k, v in previous[i].items() if k != 'error'):
                        raise ValueError('Prior observation differs from its receipt')
                    if cost is None:
                        raise ValueError('Missing reported cost. Review the private receipt before continuing.')
                    remaining -= Decimal(str(cost))
                    if remaining < 0:
                        raise ValueError('Spending limit reached. Stopped before further requests.')
                except Exception as error:
                    row['error'] = type(error).__name__
                    raise
                finally:
                    ledger.write(json.dumps(row, allow_nan=False) + '\n')
                    ledger.flush()
                    print(name, task, row.get('error', row.get('passed')), row['reported_usd'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cells', default='all', help='Comma-separated desk_models.json cell IDs or all')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--check-routes', action='store_true')
    action.add_argument('--execute', type=int, metavar='N')
    parser.add_argument('--max-usd', help='Required total spending cap for execution')
    parser.add_argument('--run', type=Path, help='New private directory in an existing parent')
    args = parser.parse_args()
    try:
        spec = plan(args.cells)
        if args.execute is not None:
            if args.execute != spec['attempts'] or not args.max_usd or not args.run:
                parser.error(f"Execution requires --execute {spec['attempts']} --max-usd USD --run NEW_DIRECTORY")
            execute(spec, args.run, Decimal(args.max_usd))
        else:
            if args.run or args.max_usd:
                parser.error('--run and --max-usd require --execute')
            if args.check_routes:
                matrix.check_routes(spec)
            print(json.dumps(spec, indent=2))
    except (ValueError, ArithmeticError, OSError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
