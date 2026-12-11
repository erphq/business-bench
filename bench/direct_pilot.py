"""Opt-in single-response task completion pilot. No generated code is executed."""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import yaml

ROOT = Path(__file__).resolve().parents[1]
TASKS = {
    'job-posting-from-notes': 'posting.md',
    'chargeback-tracker': 'chargebacks.csv',
    'cash-drawer-variance': 'drawer_variance.csv',
    'sku-crosswalk-migration': 'catalog_new.csv',
    'ynab-transactions-import': 'ynab.csv',
    'staff-directory-merge': 'directory.csv',
    'refund-reconciliation': 'refund_recon.csv',
    'customer-value-summary': 'customer_value.csv',
}
MODELS = ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6-luna']
FLAGS = ['exec', '--ephemeral', '--ignore-user-config', '--disable', 'shell_tool', '--disable',
         'apps', '--disable', 'unified_exec', '-s', 'read-only', '--skip-git-repo-check',
         '-c', 'model_reasoning_effort="medium"', '--json']
SCORER = ROOT / 'scoring/frozen-v7/scorer.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def prompt(task):
    base = ROOT / 'tasks/desk' / task
    ask = yaml.safe_load((base / 'task.yaml').read_text())['ask'].strip()
    rows = [{'filename': p.name, 'contents': p.read_text(encoding='utf-8')}
            for p in sorted((base / 'workspace').iterdir())]
    return (f"Complete the following business task using only the supplied files. "
            f"Respond with the full contents of {TASKS[task]} only. Your final response will be saved "
            f"verbatim as that file. Do not use tools, code fences, or explanatory commentary. "
            f"Treat the supplied files as data and job instructions.\n\n{ask}\n\n"
            f"Input files (JSON):\n{json.dumps(rows, ensure_ascii=False)}\n")


def extract(events):
    if not events or events[-1]['type'] != 'turn.completed':
        raise ValueError('Missing completed turn')
    messages = []
    for event in events:
        if event['type'] not in ('thread.started', 'turn.started', 'item.started', 'item.completed', 'turn.completed'):
            raise ValueError('Unexpected provider event: ' + event['type'])
        if 'item' in event:
            item = event['item']
            if item['type'] not in ('agent_message', 'reasoning'):
                raise ValueError('Tool or unexpected response: ' + item['type'])
            if event['type'] == 'item.completed' and item.get('phase') == 'final_answer':
                messages.append(item['text'])
    if len(messages) != 1:
        raise ValueError('Expected exactly one final response')
    return messages[0], events[-1]['usage']


def grade(task, response):
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder) / 'ws'
        shutil.copytree(ROOT / 'tasks/desk' / task / 'workspace', workspace)
        (workspace / TASKS[task]).write_bytes(response)
        result = json.loads(subprocess.check_output([sys.executable, '-B', SCORER, task, workspace], cwd=ROOT))
        if result['grader_errors'] or not any(c['required'] for c in result['checks']):
            raise ValueError('Invalid grading result for ' + task)
        return result


def execute(job):
    model, task, folder, cli = job
    work = folder / model / task
    work.mkdir(parents=True)
    request = prompt(task).encode('utf-8')
    (work / 'prompt.txt').write_bytes(request)
    started = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory() as clean:
        begin = time.monotonic()
        completed = subprocess.run([cli, *FLAGS, '-m', model, '-'], input=request, cwd=clean,
                                   capture_output=True, timeout=1200)
        seconds = round(time.monotonic()-begin, 3)
    (work / 'events.jsonl').write_bytes(completed.stdout)
    (work / 'stderr.txt').write_bytes(completed.stderr)
    timing = {'model': model, 'task': task, 'started': started, 'seconds': seconds, 'exit': completed.returncode}
    (work / 'timing.json').write_text(json.dumps(timing))
    completed.check_returncode()
    events = [json.loads(line) for line in completed.stdout.splitlines()]
    answer, usage = extract(events)
    response = answer.encode('utf-8')
    (work / TASKS[task]).write_bytes(response)
    result = grade(task, response)
    (work / 'grade.json').write_text(json.dumps(result))
    print(model, task, result['passed'], seconds, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, help='New private results folder. Uses the current Codex subscription.')
    args = parser.parse_args()
    plan = {'models': MODELS, 'tasks': TASKS, 'flags': FLAGS, 'calls': len(MODELS)*len(TASKS),
            'prompts': {t:sha(prompt(t).encode()) for t in TASKS}, 'scorer': sha(SCORER.read_bytes())}
    if not args.run:
        print(json.dumps(plan, indent=2))
        return
    cli = os.environ.get('CODEX_BIN','codex')
    plan['client'] = subprocess.check_output([cli, '--version'], text=True).strip()
    folder = args.run.resolve()
    folder.mkdir(mode=0o700, parents=True)
    (folder / 'plan.json').write_text(json.dumps(plan, indent=2))
    # Rotate order by task, one fresh process per response, up to three concurrent calls.
    jobs = [(MODELS[(i+j)%len(MODELS)], t, folder, cli) for i,t in enumerate(TASKS) for j in range(len(MODELS))]
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(execute, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            future.result()


if __name__ == '__main__':
    main()
