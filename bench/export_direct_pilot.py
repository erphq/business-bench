"""Regrade one private Codex direct-response pilot, or check its redacted public ledger.

Private export needs the original prompt and event file timestamps. Public verification
checks the plan, scorer, counts, timing receipts and ledger integrity without private
data. It cannot replay the responses or attest model identity or elapsed time.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

import yaml

if __package__:
    from . import direct_pilot as pilot
    from .export_desk_campaign import SCORER_HASH
else:
    import direct_pilot as pilot
    from export_desk_campaign import SCORER_HASH

USAGE = {'input_tokens', 'cached_input_tokens', 'cache_write_input_tokens',
         'output_tokens', 'reasoning_output_tokens'}
HASHES = {'prompt_sha256', 'events_sha256', 'response_sha256', 'grade_sha256', 'timing_sha256'}
FIELDS = HASHES | {'model', 'task', 'started', 'seconds', 'passed', 'met', 'required', 'usage'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), 'Duplicate JSON field')
        return obj
    return json.loads(raw, object_pairs_hook=unique)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def plan(client):
    require(isinstance(client, str) and re.fullmatch(r'codex-cli [0-9]+\.[0-9]+\.[0-9]+', client),
            'Unexpected CLI version')
    scorer = pilot.SCORER.parent
    manifest = (scorer / 'manifest.json').read_bytes()
    require(pilot.sha(manifest) == SCORER_HASH, 'Incorrect frozen scorer manifest')
    for name, digest in load(manifest)['files'].items():
        require(pilot.sha((scorer / name).read_bytes()) == digest, 'Frozen scorer drift')
    return dict(client=client, models=pilot.MODELS, tasks=pilot.TASKS, flags=pilot.FLAGS,
                calls=len(pilot.MODELS) * len(pilot.TASKS), scorer=pilot.sha(pilot.SCORER.read_bytes()),
                prompts={t: pilot.sha(pilot.prompt(t).encode()) for t in pilot.TASKS})


def metadata(spec):
    return dict(schema='direct-pilot-v1', client=spec['client'], model_ids='requested',
                plan_sha256=pilot.sha(canonical(spec)), scorer_manifest_sha256=SCORER_HASH)


def timing_start(timing, model, task):
    require(set(timing) == {'model', 'task', 'started', 'seconds', 'exit'}
            and timing['model'] == model and timing['task'] == task
            and type(timing['exit']) is int and timing['exit'] == 0, 'Invalid process receipt')
    seconds = timing['seconds']
    require(type(seconds) in (float, int) and 0 < seconds <= 1200 and round(seconds, 3) == seconds,
            'Invalid CLI duration')
    started = datetime.fromisoformat(timing['started'])
    require(started.tzinfo == timezone.utc and started.isoformat() == timing['started'],
            'Expected canonical UTC timestamp')
    return started.timestamp()


def check_usage(u):
    require(isinstance(u, dict) and set(u) == USAGE
            and all(type(n) is int and 0 <= n < 2**53 for n in u.values())
            and u['input_tokens'] > 0 and u['output_tokens'] > 0
            and u['cached_input_tokens'] + u['cache_write_input_tokens'] <= u['input_tokens']
            and u['reasoning_output_tokens'] <= u['output_tokens'], 'Invalid token usage')


def extract(raw, threads):
    # This CLI version emits one completed agent message. Reject all additional
    # events, even when a later final answer would otherwise be accepted.
    events = [load(line) for line in raw.splitlines()]
    require([e.get('type') for e in events] ==
            ['thread.started', 'turn.started', 'item.completed', 'turn.completed'],
            'Unexpected event sequence or tool use')
    first, _, message, last = events
    require([set(e) for e in events] ==
            [{'type', 'thread_id'}, {'type'}, {'type', 'item'}, {'type', 'usage'}],
            'Unexpected event fields')
    thread = first['thread_id']
    require(isinstance(thread, str) and thread and thread not in threads, 'Missing or reused session')
    threads.add(thread)
    item = message['item']
    require(set(item) == {'id', 'type', 'text', 'phase'} and item['type'] == 'agent_message'
            and item['phase'] == 'final_answer' and isinstance(item['text'], str)
            and item['text'].strip(), 'Expected a single text response without tools')
    answer, usage = pilot.extract(events)
    check_usage(usage)
    return answer.encode(), usage


def inventory(folder, directories, files):
    require(folder.is_dir() and not folder.is_symlink()
            and set(p.name for p in folder.iterdir()) == set(directories) | set(files)
            and all(not p.is_symlink() for p in folder.iterdir())
            and all((folder / name).is_file() for name in files), 'Invalid private inventory')


def read_attempt(folder, model, task, spec, threads):
    name = pilot.TASKS[task]
    inventory(folder, [], [name, 'events.jsonl', 'prompt.txt', 'stderr.txt', 'grade.json', 'timing.json'])
    prompt = folder / 'prompt.txt'
    events = folder / 'events.jsonl'
    require(pilot.sha(prompt.read_bytes()) == spec['prompts'][task], 'Prompt mismatch')
    timing = load((folder / 'timing.json').read_bytes())
    start = timing_start(timing, model, task)
    # The CLI emits no timestamps per event. File times provide a consistency
    # check against the runner's wall-clock start and monotonic duration.
    require(abs(prompt.stat().st_mtime - start) <= 1
            and abs(events.stat().st_mtime - start - timing['seconds']) <= 1,
            'Timing does not match original file timestamps')
    # The captured CLI writes nonfatal setup and cleanup warnings even on success.
    # Anything else needs private review before publishing a run.
    for line in (folder / 'stderr.txt').read_text(encoding='utf-8').splitlines():
        require(line.startswith(('WARNING: This thread is configured to ask a human for approval.',
                                 '- To review requests yourself,', "- To change the thread's saved reviewer,",
                                 '- To disable approval prompts for this and future turns,'))
                or re.match(r'^\S+ +WARN (codex_skills::metadata: ignoring dependencies.tools|'
                            r'codex_core::shell_snapshot: Failed to delete shell snapshot)', line),
                'Unexpected CLI diagnostic')
    raw = events.read_bytes()
    response, usage = extract(raw, threads)
    require(response == (folder / name).read_bytes(), 'Saved response differs from the final message')
    recorded = load((folder / 'grade.json').read_bytes())
    grade = pilot.grade(task, response)
    require(grade['task'] == task and not grade['grader_errors']
            and canonical(recorded) == canonical(grade), 'Regrade mismatch')
    checks = [c for c in grade['checks'] if c['required']]
    return dict(model=model, task=task, started=timing['started'], seconds=timing['seconds'],
                usage=usage, passed=grade['passed'], required=len(checks), met=sum(c['passed'] for c in checks),
                prompt_sha256=spec['prompts'][task], timing_sha256=pilot.sha(canonical(timing)),
                events_sha256=pilot.sha(raw), response_sha256=pilot.sha(response),
                grade_sha256=pilot.sha(canonical(grade)))


def verify(public):
    spec = plan(public['client'])
    header = metadata(spec)
    require(set(public) == set(header) | {'attempts', 'sha256'}
            and all(public[k] == v for k, v in header.items()), 'Incorrect public metadata')
    payload = {**header, 'attempts': public['attempts']}
    require(public['sha256'] == pilot.sha(canonical(payload)), 'Public ledger checksum mismatch')
    required = {}
    for task in pilot.TASKS:
        path = pilot.SCORER.parent / 'tasks/desk' / task / 'task.yaml'
        required[task] = sum(bool(c.get('required', True)) for c in yaml.safe_load(path.read_text())['checks'])
    pairs = [(m, t) for m in pilot.MODELS for t in pilot.TASKS]
    rows = public['attempts']
    require(isinstance(rows, list) and len(rows) == len(pairs), 'Incomplete pilot')
    seen = set()
    for (model, task), row in zip(pairs, rows):
        require(set(row) == FIELDS and (row['model'], row['task']) == (model, task),
                'Invalid attempt or model/task order')
        require(all(re.fullmatch('[a-f0-9]{64}', row[k]) for k in HASHES)
                and row['prompt_sha256'] == spec['prompts'][task] and row['events_sha256'] not in seen,
                'Invalid attempt hash or duplicate event stream')
        seen.add(row['events_sha256'])
        timing = dict(model=model, task=task, started=row['started'], seconds=row['seconds'], exit=0)
        timing_start(timing, model, task)
        require(row['timing_sha256'] == pilot.sha(canonical(timing)), 'Timing checksum mismatch')
        check_usage(row['usage'])
        require(type(row['required']) is int and type(row['met']) is int
                and row['required'] == required[task] > 0 and 0 <= row['met'] <= row['required']
                and row['passed'] is (row['met'] == row['required']), 'Inconsistent required checks')


def export(folder):
    inventory(folder, pilot.MODELS, ['plan.json'])
    recorded = load((folder / 'plan.json').read_bytes())
    spec = plan(recorded['client'])
    require(canonical(recorded) == canonical(spec), 'Run plan mismatch')
    rows, threads = [], set()
    for model in pilot.MODELS:
        inventory(folder / model, pilot.TASKS, [])
        for task in pilot.TASKS:
            rows.append(read_attempt(folder / model / task, model, task, spec, threads))
    public = dict(**metadata(spec), attempts=rows)
    public['sha256'] = pilot.sha(canonical(public))
    verify(public)
    return public


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path, nargs='?', help='Private direct_pilot.py run directory')
    parser.add_argument('--verify', type=Path, metavar='LEDGER')
    parser.add_argument('--output', type=Path, help='Create a new public ledger instead of printing')
    args = parser.parse_args()
    if (args.verify and (args.run or args.output)) or not (args.run or args.verify):
        parser.error('Supply either RUN [--output FILE] or --verify LEDGER')
    try:
        if args.verify:
            verify(load(args.verify.read_bytes()))
            print('Verified direct pilot ledger')
            return
        text = json.dumps(export(args.run), indent=2, allow_nan=False) + '\n'
        if args.output:
            with args.output.open('x', encoding='utf-8') as out:
                out.write(text)
        else:
            sys.stdout.write(text)
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
