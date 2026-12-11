#!/usr/bin/env python3
"""Plan a fixed desk campaign offline. --execute N opts in to N potentially billed attempts."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from urllib.request import urlopen

import export_desk_campaign as desk
import release_manifest
import run

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'bench/desk_models.json'
RESULTS = ROOT / 'results'
TASKS = ROOT / 'tasks/desk'
MAX_TOKENS = 64000


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2)
        f.write('\n')


def select(names, available):
    selected = list(available) if names == 'all' else names.split(',')
    if not selected or len(selected) != len(set(selected)) or set(selected) - set(available):
        raise ValueError(f'Expected distinct, known IDs in {names!r}')
    return selected


def plan(label, cells, tasks, runs, harness='reference'):
    if harness not in ('reference', 'proto'):
        raise ValueError('Unknown matrix harness')
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,47}', label) or label in ('latest', 'process', 'desk'):
        raise ValueError('Choose a fresh lower-case campaign label with up to 48 letters, digits or dashes')
    if runs < 1:
        raise ValueError('Repetitions must be positive')
    rows = json.loads(CATALOG.read_text())
    catalog = {row['cell']: row for row in rows}
    if len(catalog) != len(rows) or len({r['model'] for r in rows}) != len(rows):
        raise ValueError('Duplicate model or cell in catalog')
    ids = select(tasks, sorted(desk.expected_tasks()))
    arms = {}
    for name in select(cells, catalog):
        row = catalog[name]
        if not re.fullmatch('[a-z0-9-]+', name) or not re.fullmatch(r'[a-z0-9.-]+/[a-z0-9.-]+', row['model']):
            raise ValueError('Invalid cell name or model ID')
        arms[f'{harness}-router-{name}'] = dict(label=f'{label}-{name}', omit_cost=True, configuration=dict(
            **row, system=harness.title(), adapter=f'harnesses/{harness}-router.sh', gateway='OpenRouter',
            reasoning='high requested', max_tokens=MAX_TOKENS, max_iterations=150, concurrency=1,
            cpus='2', memory='6g', timeout='task.yaml timeout_s or 1200 s, plus 60 s shutdown allowance',
            home='fresh container per Python call' if harness == 'reference' else 'fresh container directory, no supplied skills'))
    return dict(campaign=label, harness=harness, track='desk', repetitions=runs, tasks=ids, arms=arms,
                attempts=len(ids) * runs * len(arms), source_manifest_sha256=sha(release_manifest.OUT),
                scorer_manifest_sha256=desk.SCORER_HASH,
                cost_note='No verified prices for these routes. Costs are withheld.',
                usage_note='Provider traces. Audit request coverage and the actual route before publication.',
                limitations='Public tasks with repeated fixed inputs. Provider behavior and load can vary.',
                exclusions='No retries or excluded attempts.')


def fetch(path):
    with urlopen('https://openrouter.ai/api/v1/models' + path, timeout=20) as response:
        return json.load(response)['data']


def check_routes(spec):
    available = {m['id']: m for m in fetch('')}
    for arm in spec['arms'].values():
        config = arm['configuration']
        model = config['model']
        item = available.get(model)
        if not item or item['canonical_slug'] != config['revision'] or item['is_open_weight'] != config['open_weight']:
            raise ValueError(f'Missing or changed model metadata for {model}. Review catalog before running.')
        endpoints = fetch(f'/{model}/endpoints')['endpoints']
        endpoint = next((e for e in endpoints if e['tag'] == config['provider'] and e['status'] == 0
                         and (e['max_completion_tokens'] or 0) >= config['max_tokens']
                         and {'tools', 'reasoning', 'max_tokens'} <= set(e['supported_parameters'])), None)
        if not endpoint or not endpoint.get('provider_name'):
            raise ValueError(f'Route unavailable or incompatible for {model} on {config["provider"]}')
        if config.setdefault('provider_name', endpoint['provider_name']) != endpoint['provider_name']:
            raise ValueError(f'Changed serving provider for {model}')


def write_receipt(folder, destination, config):
    path = folder / 'result.json'
    row = json.loads(path.read_text())
    adapter = Path(config['adapter']).stem
    run_id = f"{row['task']}__{adapter}__r{row['run']}"
    if row['run_id'] != folder.name or folder.name != run_id or row['router'] != config:
        raise ValueError(f'Attempt identity mismatch at {folder}')
    observed = {name.removeprefix('custom::') for name in row['usage'].get('by_model', {})}
    if not row['usage'].get('input') or observed != {config['model']}:
        raise ValueError(f'Missing usage or unexpected model for {run_id}. Inspect traces before continuing.')
    ws = folder / 'ws'
    files = {p.relative_to(ws).as_posix(): sha(p) for p in run.checked_files(ws)}
    # The frozen scorer installs its own 'grade' module. Keep it in a separate interpreter.
    verdict = json.loads(subprocess.check_output(
        [sys.executable, desk.SCORER / 'scorer.py', row['task'], ws]))
    save(destination / (run_id + '.json'), dict(run_id=run_id, original_result_sha256=sha(path),
         scorer_manifest_sha256=desk.SCORER_HASH, artifact_hashes=files, verdict=verdict))
    if verdict.get('grader_errors'):
        raise ValueError(f'Frozen grading error in {run_id}. Inspect the receipt.')


def image_id(name):
    return subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', name],
                                   text=True).strip()


def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def execute(spec, image, recalc):
    if sys.platform != 'linux' or not os.environ.get('OPENROUTER_API_KEY'):
        raise ValueError('Execution needs Linux, Docker and a benchmark-owned OPENROUTER_API_KEY')
    if not __debug__:
        raise ValueError('Enable Python assertions for release verification')
    if release_manifest.manifest() != json.loads(release_manifest.OUT.read_text()):
        raise ValueError('Benchmark sources differ from release-manifest.json')
    desk.scorer_fingerprint()
    agent = image_id(image)
    os.environ['BENCH_RECALC_DOCKER_IMAGE'] = image_id(recalc)
    os.environ['BENCH_RECALC'] = 'auto'
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    packages = [line.split('==')[0] for line in (ROOT / 'requirements.txt').read_text().splitlines() if '==' in line]
    spec['grading_environment'] = dict(python=platform.python_version(), machine=platform.machine(),
                                       packages={name: version(name) for name in packages})
    for arm in spec['arms'].values():
        arm['configuration'].update(bench_commit=revision, image_id=agent,
                                    recalc_image_id=os.environ['BENCH_RECALC_DOCKER_IMAGE'])
    check_routes(spec)
    root = RESULTS / spec['campaign']
    receipts = root / 'receipts'
    root.mkdir(mode=0o700)
    for arm in spec['arms'].values():
        (RESULTS / arm['label']).mkdir(mode=0o700)
        (receipts / arm['label']).mkdir(parents=True)
    start = utc()
    save(root / 'plan.json', dict(spec, started_utc=start))
    # Keep the same task and repetition adjacent across all models.
    for rep in range(1, spec['repetitions'] + 1):
        if rep > 1:
            check_routes(spec)
        for task in spec['tasks']:
            for arm in spec['arms'].values():
                label, config = arm['label'], arm['configuration']
                print(f'{label} {task} repetition {rep}', flush=True)
                row = run.run_one(str(TASKS), task, Path(config['adapter']).stem, rep, label, None, agent,
                                  config['cpus'], config['memory'], router=config)
                write_receipt(RESULTS / label / row['run_id'], receipts / label, config)
    if set(spec['tasks']) == desk.expected_tasks():
        check_routes(spec)
        candidate = root / 'candidate' / spec['campaign']
        candidate.mkdir(parents=True)
        save(candidate / 'campaign.json', dict(spec, execution_window_utc=[start, utc()]))
        desk.export(spec['campaign'], None, RESULTS, receipts, desk=candidate.parent)
        print(f'Private candidate verified at {candidate}. Review before release.')
    else:
        print(f'Subset only. Retained private receipts in {receipts}.')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--label', required=True)
    ap.add_argument('--cells', default='all', help='comma-separated names from bench/desk_models.json or all')
    ap.add_argument('--tasks', default='all', help='comma-separated desk task IDs or all')
    ap.add_argument('--runs', type=int, default=3)
    action = ap.add_mutually_exclusive_group()
    action.add_argument('--check-routes', action='store_true', help='verify public provider metadata without inference')
    action.add_argument('--execute', type=int, metavar='N', help='billable run, N must equal the planned attempt count')
    ap.add_argument('--harness', choices=['reference', 'proto'], default='reference')
    ap.add_argument('--image', help='override the selected harness Docker image')
    ap.add_argument('--recalc', default='bench-recalc:release')
    args = ap.parse_args()
    try:
        spec = plan(args.label, args.cells, args.tasks, args.runs, args.harness)
        if args.execute is None:
            if args.check_routes:
                check_routes(spec)
            print(json.dumps(spec, indent=2))
        elif args.execute != spec['attempts']:
            ap.error(f"Planned {spec['attempts']} attempts, received --execute {args.execute}")
        else:
            image = 'business-bench:release' + ('-proto' if args.harness == 'proto' else '')
            execute(spec, args.image or image, args.recalc)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))


if __name__ == '__main__':
    main()
