"""Isolated higher-limit sensitivity study. Same jobs and scorer, new responses, independent ledgers."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
import json
from pathlib import Path
import time
from urllib.error import HTTPError

import direct_batch as batch
import direct_routes as routes
import export_direct_routes as export

CELLS = ('neon', 'kimi', 'deepseek-flash', 'qwen-35b', 'fable', 'astra', 'sonnet')
LIMIT = 32768
TASKS = routes.pilot.TASKS


def execute(folder, cap):
    spec = routes.plan(','.join(CELLS))
    routes.matrix.desk.scorer_fingerprint()
    routes.matrix.check_routes(spec)
    folder.mkdir(mode=0o700)
    budget = batch.Reservations(cap, folder)
    initial = budget.available()
    for name in CELLS:
        run = folder / name
        run.mkdir(mode=0o700)
        one = routes.plan(name)
        one['arms'][name] = spec['arms'][name]
        routes.matrix.save(run / 'plan.json', dict(**one, max_usd=str(cap), initial_available_usd=str(initial)))

    def send(cell, task):
        config = spec['arms'][cell]['configuration']
        work = folder / cell / cell / task
        work.mkdir(parents=True)
        text = routes.pilot.prompt(task)
        if routes.pilot.sha(text.encode()) != spec['prompts'][task]:
            raise ValueError('Prompt changed')
        req = routes.payload(config, text)
        routes.matrix.save(work / 'request.json', req)
        budget.reserve(config, task, text)
        started = routes.matrix.utc()
        start = time.monotonic()
        data = routes.router.request(req, 1200)
        seconds = round(time.monotonic()-start, 3)
        routes.matrix.save(work / 'response.json', data)
        cost = routes.reported_cost(data)
        row = dict(task=task, cell=cell, model=config['model'], started=started, reported_usd=cost,
                   seconds=seconds, provider=data['provider'], returned_model=data['model'])
        routes.matrix.save(folder / (cell+'-'+task+'.json'), row)
        budget.settle(config, task, cost)
        answer, usage, grade = routes.grade_receipt(task, data, config)
        required = [c for c in grade['checks'] if c['required']]
        row.update(usage=usage, response_sha256=routes.pilot.sha(answer), passed=grade['passed'],
                   required=grade.get('required',len(required)), met=grade.get('met',sum(c['passed'] for c in required)))
        routes.matrix.save(work / 'grade.json', grade)
        (work / TASKS[task]).write_bytes(answer)
        print(cell, task, row['passed'], seconds, cost, flush=True)
        return row

    results = {cell:{} for cell in CELLS}
    # Start the longest jobs first. At most 12 concurrent requests across model routes.
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs = {pool.submit(send, name, task):(name, task) for task in reversed(TASKS) for name in CELLS}
        for job in as_completed(jobs):
            cell, task = jobs[job]
            try:
                results[cell][task] = job.result()
            except Exception as exc:
                print(cell, task, type(exc).__name__, exc.code if isinstance(exc, HTTPError)
                      else str(exc)[:100] if isinstance(exc, ValueError) else '', flush=True)
                continue
            if len(results[cell]) == len(TASKS):
                with (folder / cell / 'attempts.jsonl').open('x') as ledger:
                    for t in TASKS:
                        ledger.write(json.dumps(results[cell][t], allow_nan=False) + '\n')
    if any(len(v) != len(TASKS) for v in results.values()):
        raise ValueError('Incomplete sensitivity study, inspect private receipts')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path)
    parser.add_argument('--max-usd',type=Decimal)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--execute',type=int)
    action.add_argument('--verify',type=Path)
    action.add_argument('--output',type=Path)
    args = parser.parse_args()
    # The command runs in a separate interpreter. Validation and export use the same fixed limit.
    routes.MAX_TOKENS = LIMIT
    if args.verify:
        public = export.load(args.verify.read_bytes())
        export.verify(public)
        if len(public['cells']) != 1 or public['cells'][0] not in CELLS:
            parser.error('Unknown experiment cell')
    elif args.run and args.output:
        public = export.export(args.run)
        if public['cells'] != [args.run.name] or args.run.name not in CELLS:
            parser.error('Unknown experiment cell')
        routes.matrix.save(args.output, public)
    elif args.run and args.max_usd and args.execute == len(CELLS)*len(TASKS) and __debug__:
        execute(args.run, args.max_usd)
    else:
        parser.error('Supply --run DIR --execute 56 --max-usd USD, --run DIR/CELL --output FILE, or --verify FILE')


if __name__ == '__main__':
    main()
