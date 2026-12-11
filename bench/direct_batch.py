"""Run distinct direct model routes with a shared, persistent USD reservation ledger."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import json
import os
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import direct_routes as routes

D = Decimal


def reserve_amount(pricing, size, extra_tokens=0):
    # Bound text input by UTF-8 bytes with additional headroom for prompt wrapping.
    # Include every published time/volume tier, including the highest cache price.
    tiers = [pricing, *pricing.get('overrides', [])]
    def high(*fields):
        return max(D(str(row.get(field, 0))) for field in fields for row in tiers)
    prompt = high('prompt', 'input_cache_read', 'input_cache_write', 'input_cache_write_1h')
    output = high('completion', 'internal_reasoning')
    if min(prompt, output) <= 0:
        raise ValueError('Missing text rates')
    return D('1.25') * ((size + 4096) * prompt + (routes.MAX_TOKENS + extra_tokens) * output + high('request'))


def authenticated(path):
    key = os.environ.get('OPENROUTER_API_KEY', '').strip()
    if not key:
        raise ValueError('Set OPENROUTER_API_KEY')
    req = Request('https://openrouter.ai/api/v1/' + path, headers={'Authorization': 'Bearer ' + key})
    with urlopen(req, timeout=20) as response:
        return json.load(response, parse_float=D)['data']


class Reservations:
    def __init__(self, cap, folder):
        if not cap.is_finite() or cap <= 0:
            raise ValueError('Specify a positive total budget')
        self.cap = cap
        key, credits = authenticated('key'), authenticated('credits')
        balance = D(credits['total_credits']) - D(credits['total_usage'])
        self.remaining = min(cap, balance, D(key['limit_remaining']))
        if self.remaining <= 0:
            raise ValueError('No credit')
        self.lock = threading.Lock()
        self.holds = {}
        self.file = folder / 'reservations.jsonl'
        self.file.touch(mode=0o600, exist_ok=False)

    def available(self):
        with self.lock:
            return self.remaining

    def record(self, slot, action, usd):
        with self.file.open('a') as f:
            f.write(json.dumps(dict(cell=slot[0], task=slot[1], action=action, usd=str(usd),
                                    remaining=str(self.remaining))) + '\n')
            f.flush()
            os.fsync(f.fileno())

    def reserve(self, config, task, text):
        endpoints = routes.matrix.fetch('/' + config['model'] + '/endpoints')['endpoints']
        price = next(e['pricing'] for e in endpoints if e['tag'] == config['provider'] and e['status'] == 0)
        extra = routes.MAX_XAI_REASONING if config['model'] == 'x-ai/grok-4.7' else 0
        amount = reserve_amount(price, len(text.encode()), extra)
        slot = config['cell'], task
        with self.lock:
            if slot in self.holds or not amount.is_finite() or not 0 < amount <= self.remaining:
                raise ValueError('Duplicate attempt or insufficient unreserved budget')
            self.remaining -= amount
            self.holds[slot] = amount
            self.record(slot, 'reserved', amount)

    def settle(self, config, task, cost):
        slot = config['cell'], task
        with self.lock:
            amount = D(str(cost))
            reserved = self.holds[slot]
            if not amount.is_finite() or not 0 <= amount <= reserved:
                self.remaining = D('-Infinity')
                raise ValueError('Unexpected charge, stopped new requests')
            self.remaining += reserved - amount
            self.holds[slot] = None
            self.record(slot, 'charged', amount)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cells', required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--max-usd', type=D, required=True)
    parser.add_argument('--execute', type=int, required=True)
    parser.add_argument('--workers', type=int, default=5)
    args = parser.parse_args()
    spec = routes.plan(args.cells)
    if args.execute != spec['attempts'] or not 1 <= args.workers <= 12:
        parser.error('Confirm the exact number of attempts and use 1 to 12 workers')
    routes.matrix.check_routes(spec)
    args.run.mkdir(mode=0o700)
    budget = Reservations(args.max_usd, args.run)
    routes.matrix.save(args.run / 'batch.json', dict(**spec, max_usd=str(args.max_usd), workers=args.workers))

    def start(cell):
        print(cell, 'starting', flush=True)
        try:
            routes.execute(routes.plan(cell), args.run / cell, args.max_usd, budget=budget)
            print(cell, 'complete', flush=True)
            return True
        except HTTPError as exc:
            print(cell, 'HTTP', exc.code, flush=True)
        except Exception as exc:
            print(cell, type(exc).__name__, str(exc)[:110] if isinstance(exc, ValueError) else '', flush=True)
        return False

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(start, spec['arms']))
    if not all(results):
        raise SystemExit('Some routes need review. Unsettled requests stay reserved.')


if __name__ == '__main__':
    main()
