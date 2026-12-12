"""Opt-in private collection for the seven-model Business Bench text study.

Run with the repository venv. Only run_study may request paid responses. The
caller supplies OPENROUTER_API_KEY via the environment and an explicit lifetime
USD cap for this folder. Pass the same prompts and folder to resume. No automatic
retries. An ambiguous charge requires review before any further requests.

Each <cell>/<task>/attempt.json marks a completed observation. read_attempt
verifies its request, receipt, usage, timing and exact answer offline. Grade
the returned bytes only for finish == "stop". A length cutoff is a failed
file with no check score. Never execute model output or publish raw receipts.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import fcntl
import hashlib
import importlib.util
import json
from functools import lru_cache
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib.error import HTTPError

BENCH = Path(__file__).resolve().parents[2] / 'bench'
_original_path = sys.path[:]
try:
    sys.path.insert(0, str(BENCH))
    import direct_batch as batch
    from direct_extended import CELLS as SOURCE_CELLS, LIMIT
    from export_direct_routes import PROVIDERS
    # Isolated copy so the 8,192-token runner remains unchanged in this process.
    _spec = importlib.util.spec_from_file_location('_study_direct', BENCH / 'direct_routes.py')
    routes = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(routes)
    routes.MAX_TOKENS = LIMIT
finally:
    sys.path[:] = _original_path

# Pre-generation HTTP rejections may be retried on an explicit later invocation.
# Never infer a zero charge from a timeout, 5xx, malformed reply or missing usage.
CELLS = ('deepseek-flash', 'qwen-35b', 'astra', 'sonnet', 'kimi', 'fable', 'neon')
if set(CELLS) != set(SOURCE_CELLS) or LIMIT != 32768:
    raise ValueError('Study routes or output limit changed')
_REJECTED = {400, 401, 402, 403, 404, 413, 422, 429}
D = Decimal


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False, separators=(',', ':')) + '\n').encode()


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Expected a regular private file at {path}')
    return path.read_bytes()


def _json(path):
    return json.loads(_read(path))


def _create(path, data):
    """Exclusive, flushed writes. A partial write must never trigger a new charge."""
    raw = data if isinstance(data, bytes) else _encode(data)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def _match(path, value, *, create=False):
    if create and not path.exists():
        _create(path, value)
    expected = value if isinstance(value, bytes) else _encode(value)
    if _read(path) != expected:
        raise ValueError(f'Changed study record at {path}')


def _private(path):
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or not path.is_dir() or path.stat().st_mode & 0o077:
        raise ValueError(f'Use a dedicated private directory (0700) at {path}')


@contextmanager
def _locked(folder):
    _private(folder)
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


@lru_cache(maxsize=1)
def _pinned_arms():
    arms = routes.plan(','.join(CELLS))['arms']
    for cell, arm in arms.items():
        config = arm['configuration']
        config['provider_name'] = PROVIDERS[config['provider']]
        study = _json(BENCH.parent / 'site/src/data/extended' / (cell + '.json'))
        if (study['cells'] != [cell] or study['max_tokens'] != config['max_tokens']
                or not study['attempts'] or any((r['model'], r['provider']) !=
                    (config['model'], config['provider_name']) for r in study['attempts'])):
            raise ValueError(f'Route differs from the seven-model study for {cell}')
    return arms


def _plan(prompts):
    return dict(schema='business-bench-text-v1', client='OpenRouter', arms=_pinned_arms(),
                reasoning='medium', tool_choice='none', max_tokens=LIMIT,
                attempts=len(CELLS)*len(prompts), scorer_manifest_sha256=routes.matrix.desk.SCORER_HASH,
                prompts={task: _digest(text.encode()) for task, text in prompts.items()})


def _funds(cap, spent):
    if cap <= spent:
        raise ValueError('Study budget already spent')
    key = batch.authenticated('key')
    if key.get('limit_reset') not in (None, 'daily', 'weekly') or key.get('limit') is None or key.get('limit_remaining') is None:
        raise ValueError('Use a dedicated funded key with a fixed, daily or weekly cap')
    credits = batch.authenticated('credits')
    values = [key['limit'], key['limit_remaining'], credits['total_credits'], credits['total_usage']]
    if any(isinstance(n, bool) or n is None for n in values):
        raise ValueError('Missing budget metadata')
    limit, left, total, used = [D(str(n)) for n in values]
    if (not all(n.is_finite() for n in (limit, left, total, used))
            or not 0 < left <= limit or not 0 <= used < total):
        raise ValueError('Insufficient funds or invalid budget metadata')
    return min(left, total - used, cap - spent)


def _pricing(plan):
    # Equivalent to desk_matrix.check_routes but use the same endpoint snapshot
    # to validate the route and price its requests. No metadata calls per task.
    available = {m['id']: m for m in routes.matrix.fetch('')}
    prices = {}
    for cell, arm in plan['arms'].items():
        c = arm['configuration']
        item = available.get(c['model'])
        if (not item or item['canonical_slug'] != c['revision']
                or item['is_open_weight'] != c['open_weight']):
            raise ValueError(f'Missing or changed model metadata for {cell}')
        endpoints = routes.matrix.fetch('/' + c['model'] + '/endpoints')['endpoints']
        endpoint = next((e for e in endpoints if e['tag'] == c['provider']
                         and e.get('provider_name') == c['provider_name'] and e['status'] == 0
                         and (e.get('max_completion_tokens') or 0) >= LIMIT
                         and {'tools', 'reasoning', 'max_tokens'} <= set(e['supported_parameters'])), None)
        if not endpoint:
            raise ValueError(f'Pinned provider missing or incompatible for {cell}')
        price = endpoint['pricing']
        for tier in [price, *price.get('overrides', [])]:
            for key in ('prompt', 'completion', 'internal_reasoning', 'request', 'input_cache_read',
                        'input_cache_write', 'input_cache_write_1h'):
                n = D(str(tier.get(key, 0)))
                if not n.is_finite() or n < 0:
                    raise ValueError(f'Invalid price for {cell}')
        prices[cell] = price
    return prices


def _hold(price, text):
    # Reuse the original UTF-8 byte bound, wrapping allowance, highest tier,
    # highest cache rate and 25% headroom with the extended output limit.
    amount = batch.reserve_amount(price, len(text.encode()), LIMIT - batch.routes.MAX_TOKENS)
    if not amount.is_finite() or amount <= 0:
        raise ValueError('Missing reservation amount')
    return amount


def _slot(work):
    """Retain evidence for every non-billable HTTP rejection on manual resume."""
    i = 0
    while (work / f'rejected-{i}.json').exists():
        rejected = _json(work / f'rejected-{i}.json')
        if (rejected.get('status') not in _REJECTED or
                rejected.get('hold_sha256') != _digest(_read(work / f'hold-{i}.json'))):
            raise ValueError(f'Inconsistent prior rejection at {work}')
        i += 1
    return i


def _replay(work, plan, *, finish_writes=False):
    cell, task = work.parent.name, work.name
    config = plan['arms'][cell]['configuration']
    req = _json(work / 'request.json')
    text = req['messages'][0]['content']
    if req != routes.payload(config, text) or _digest(text.encode()) != plan['prompts'][task]:
        raise ValueError(f'Wrong request at {work}')
    hold = _json(work / f'hold-{_slot(work)}.json')
    if hold['request_sha256'] != _digest(_encode(req)):
        raise ValueError('Wrong request reservation')
    raw = _read(work / 'response.json')
    timing = _json(work / 'timing.json')
    start, seconds = timing['started'], timing['seconds']
    dt = datetime.fromisoformat(start)
    if (timing['receipt_sha256'] != _digest(raw) or dt.tzinfo != timezone.utc
            or dt.isoformat(timespec='seconds') != start or type(seconds) not in (float, int)
            or not 0 < seconds <= 1200 or round(seconds, 3) != seconds):
        raise ValueError(f'Invalid response timing or hash at {work}')
    response = json.loads(raw)
    answer, usage = routes._completion(response, config, allow_length=True)
    cost = routes.reported_cost(response)
    reserved = D(hold['reserved_usd'])
    if cost is None or not reserved.is_finite() or not 0 < D(str(cost)) <= reserved:
        raise ValueError(f'Unverified or unexpected charge at {work}')
    total = response['usage'].get('total_tokens')
    if total is not None and (type(total) is not int or total != usage['input'] + usage['output']):
        raise ValueError(f'Unexpected token total at {work}')
    row = dict(cell=cell, task=task, model=config['model'], provider=response['provider'],
               returned_model=response['model'], started=start, seconds=seconds, reported_usd=cost,
               usage=usage, finish=response['choices'][0]['finish_reason'],
               prompt_sha256=plan['prompts'][task], response_sha256=_digest(answer))
    _match(work / 'answer.txt', answer, create=finish_writes)
    _match(work / 'attempt.json', row, create=finish_writes)
    return row, answer


def read_attempt(folder: Path, cell: str, task: str) -> tuple[dict, bytes]:
    """Offline replay of an existing observation. Does not edit any files."""
    folder = Path(folder)
    if cell not in CELLS or not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', task):
        raise ValueError('Unknown cell or unsafe task ID')
    plan = _json(folder / 'plan.json')
    if plan['arms'] != _pinned_arms() or plan['max_tokens'] != LIMIT:
        raise ValueError('Unexpected model configuration')
    return _replay(folder / cell / task, plan)


def _send(work, plan, slot, req, stopped):
    try:
        started = routes.matrix.utc()
        begin = time.monotonic()
        try:
            response = routes.router.request(req, 1200)
        except HTTPError as error:
            stopped.set()
            if error.code in _REJECTED:
                _create(work / f'rejected-{slot}.json', dict(status=error.code, started=started,
                        hold_sha256=_digest(_read(work / f'hold-{slot}.json'))))
            raise RuntimeError(f'HTTP {error.code} at {work}. Collection halted.') from None
        seconds = round(time.monotonic() - begin, 3)
        raw = _encode(response)
        _create(work / 'response.json', raw)
        _create(work / 'timing.json', dict(started=started, seconds=seconds, receipt_sha256=_digest(raw)))
        row, _ = _replay(work, plan, finish_writes=True)
        return D(str(row['reported_usd']))
    except BaseException:
        stopped.set()
        raise


def _remaining(folder, plan):
    """Count settled calls exactly once. Never resend a possibly billed request."""
    pending, spent = [], D(0)
    for cell in CELLS:
        for task in plan['prompts']:
            work = folder / cell / task
            if work.is_symlink():
                raise ValueError('Symlinked attempt directory')
            if work.exists():
                slot = _slot(work)
                if (work / f'hold-{slot}.json').exists():
                    if not (work / 'timing.json').exists() or not (work / 'response.json').exists():
                        raise ValueError(f'Unresolved reservation at {work}. Review billing before resuming.')
                    row, _ = _replay(work, plan, finish_writes=True)
                    spent += D(str(row['reported_usd']))
                    continue
                allowed = {'request.json'} | {f'{kind}-{j}.json' for j in range(slot)
                                               for kind in ('hold', 'rejected')}
                if {p.name for p in work.iterdir()} - allowed:
                    raise ValueError(f'Incomplete reservation history at {work}')
            pending.append((cell, task))
    return pending, spent


def run_study(prompts: dict[str, str], folder: Path, max_usd: Decimal, *, workers: int = 6,
              per_model: int = 4) -> None:
    """Collect exactly one response per task and cell under a lifetime study cap."""
    if (not __debug__ or type(workers) is not int or not 1 <= workers <= 12
            or type(per_model) is not int or not 1 <= per_model <= 12
            or not isinstance(max_usd, D) or not max_usd.is_finite() or max_usd <= 0):
        raise ValueError('Require assertions, 1–12 workers and a positive finite Decimal cap')
    prompts = dict(prompts)
    if not prompts or any(not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', task)
                          or not isinstance(text, str) or not text.strip() for task, text in prompts.items()):
        raise ValueError('Expected safe task IDs and nonempty prompts')
    folder = Path(folder)
    routes.matrix.desk.scorer_fingerprint()
    plan = _plan(prompts)
    with _locked(folder):
        if not (folder / 'plan.json').exists() and any(folder.iterdir()):
            raise ValueError('Use a new private directory or a matching study folder')
        _match(folder / 'plan.json', plan, create=True)
        for cell in CELLS:
            _private(folder / cell)
        pending, spent = _remaining(folder, plan)
        if spent > max_usd:
            raise ValueError('Prior charges exceed supplied cap')
        if not pending:
            return
        prices = _pricing(plan)
        available = _funds(max_usd, spent)
        # Insertion order gives each available slot to the earliest eligible
        # model and prompt, skipping blocked models or temporarily costly jobs.
        pending = {(c, t): _hold(prices[c], prompts[t]) for c, t in pending}
        stopped = threading.Event()
        running = {}
        active = Counter()
        # Only the coordinator may deduct/release credit or enqueue work. At
        # most workers holds can be outstanding. Stop on the first failure
        # while allowing already-dispatched requests to persist their receipts.
        with ThreadPoolExecutor(max_workers=workers) as pool:
            while pending or running:
                while pending and not stopped.is_set() and len(running) < workers:
                    job = next((pair for pair, hold in pending.items()
                                if active[pair[0]] < per_model and hold <= available), None)
                    if job is None:
                        if running:
                            break
                        raise ValueError(f'Insufficient unreserved USD for {len(pending)} remaining calls. '
                                         f'Need at least {min(pending.values())}, have {available}, spent {spent}.')
                    cell, task = job
                    amount = pending[job]
                    config = plan['arms'][cell]['configuration']
                    req = routes.payload(config, prompts[task])
                    work = folder / cell / task
                    _private(work)
                    _match(work / 'request.json', req, create=True)
                    slot = _slot(work)
                    if stopped.is_set():
                        break
                    available -= amount
                    _create(work / f'hold-{slot}.json', dict(reserved_usd=str(amount),
                            max_usd=str(max_usd), available_after_usd=str(available),
                            request_sha256=_digest(_encode(req)), reserved_at=routes.matrix.utc()))
                    running[pool.submit(_send, work, plan, slot, req, stopped)] = (cell, amount)
                    active[cell] += 1
                    del pending[job]
                if not running:
                    raise RuntimeError('Study halted before completing pending requests')
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    cost = future.result()
                    cell, held = running.pop(future)
                    active[cell] -= 1
                    available += held - cost
                    spent += cost
