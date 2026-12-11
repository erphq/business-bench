"""Exercise reservations and interrupted runs with fake balances, pricing and receipts."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
from decimal import Decimal as D
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
import direct_batch as batch


class DirectBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = dict(limit_remaining='5')
        self.balance = dict(total_credits='10', total_usage='2')
        self.pricing = dict(prompt='0.000001', completion='0.000002')
        self.config = dict(cell='astra', model='openai/gpt-6.3-astra', provider='openai')
        self.mock(batch, 'authenticated', side_effect={'key': self.key, 'credits': self.balance}.__getitem__)
        self.mock(batch.routes.matrix, 'fetch', return_value={
            'endpoints': [dict(tag='openai', status=0, pricing=self.pricing)]})
        self.mock(batch.routes.matrix, 'check_routes')
        self.request = self.mock(batch.routes.router, 'request', side_effect=AssertionError('Unexpected inference'))
        self.mock(batch, 'urlopen', side_effect=AssertionError('Unexpected HTTP'))
        self.mock(batch.routes, 'check_budget', side_effect=AssertionError('Unexpected key access'))

    def mock(self, obj, name, **options):
        patcher = patch.object(obj, name, **options)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def records(self):
        return [json.loads(line) for line in (self.root / 'reservations.jsonl').read_text().splitlines()]

    def test_reserve_uses_highest_rates_and_rejects_unknown_pricing(self):
        price = dict(self.pricing, input_cache_write='0.000003', request='0.005',
                     overrides=[dict(internal_reasoning='0.000004', input_cache_read='0.000006')])
        expected = D('1.25') * (4098 * D('0.000006') + 8192 * D('0.000004') + D('0.005'))
        self.assertEqual(batch.reserve_amount(price, 2), expected)
        with self.assertRaises(ValueError):
            batch.reserve_amount(dict(prompt='0.000001'), 2)

    def test_reject_invalid_cap_and_limit_reservations_to_remaining_balance(self):
        for cap in ('0', '-1', 'NaN', 'Infinity'):
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                batch.Reservations(D(cap), self.root)
        self.balance['total_usage'] = '9.999'
        budget = batch.Reservations(D('2'), self.root)
        self.assertEqual(budget.available(), D('0.001'))
        with self.assertRaises(ValueError):
            budget.reserve(self.config, 'a', 'job')
        self.assertEqual(self.records(), [])

    def test_two_concurrent_reservations_cannot_spend_the_same_credit(self):
        amount = batch.reserve_amount(self.pricing, len('é'.encode()))
        budget = batch.Reservations(amount, self.root)

        def attempt(task):
            try:
                budget.reserve(self.config, task, 'é')
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt, ['a', 'b'])), 1)
        self.assertEqual(budget.available(), 0)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(D(self.records()[0]['usd']), amount)

    def test_duplicate_before_and_after_settlement_and_unfinished_hold(self):
        budget = batch.Reservations(D('9'), self.root)
        self.assertEqual(budget.available(), D('5'))
        budget.reserve(self.config, 'unfinished', 'x')
        held = batch.reserve_amount(self.pricing, 1)
        budget.reserve(self.config, 'complete', 'x')
        with self.assertRaises(ValueError):
            budget.reserve(self.config, 'complete', 'x')
        budget.settle(self.config, 'complete', '0.001')
        with self.assertRaises(ValueError):
            budget.reserve(self.config, 'complete', 'x')
        self.assertEqual(budget.available(), D('4.999') - held)
        self.assertEqual([r['action'] for r in self.records()], ['reserved', 'reserved', 'charged'])
        self.assertEqual(D(self.records()[-1]['remaining']), budget.available())
        self.assertEqual((self.root / 'reservations.jsonl').stat().st_mode & 0o077, 0)
        with self.assertRaises(FileExistsError):
            batch.Reservations(D('9'), self.root)

    def test_unexpected_charge_blocks_further_requests(self):
        budget = batch.Reservations(D('1'), self.root)
        budget.reserve(self.config, 'first', 'x')
        with self.assertRaises(ValueError):
            budget.settle(self.config, 'first', '0.5')
        with self.assertRaises(ValueError):
            budget.reserve(self.config, 'second', 'z')
        self.assertEqual([row['action'] for row in self.records()], ['reserved'])

    def spec(self):
        spec = batch.routes.plan('astra')
        spec['arms']['astra']['configuration']['provider_name'] = 'OpenAI'
        return spec

    def test_timeout_leaves_charge_reserved_and_stops(self):
        budget = batch.Reservations(D('1'), self.root)
        self.request.side_effect = TimeoutError('stub timeout')
        with self.assertRaises(TimeoutError), contextlib.redirect_stdout(io.StringIO()):
            batch.routes.execute(self.spec(), self.root / 'run', budget.cap, budget=budget)
        self.request.assert_called_once()
        self.assertEqual([r['action'] for r in self.records()], ['reserved'])
        self.assertEqual(budget.available(), D('1') - D(self.records()[0]['usd']))

    def prefix(self):
        folder = self.root / 'old'
        task = next(iter(batch.routes.pilot.TASKS))
        work = folder / 'astra' / task
        work.mkdir(parents=True)
        req = batch.routes.payload(self.config, batch.routes.pilot.prompt(task))
        batch.routes.matrix.save(work / 'request.json', req)
        response = dict(model=self.config['model'], provider='OpenAI',
                        usage=dict(prompt_tokens=500, completion_tokens=8192, cost=0.001),
                        choices=[dict(finish_reason='length', message=dict(role='assistant', content=None))])
        batch.routes.matrix.save(work / 'response.json', response)
        row = dict(task=task, cell='astra', model=response['model'], returned_model=response['model'],
                   provider='OpenAI', started='2026-12-11T08:00:00+00:00', seconds=1.25,
                   reported_usd=0.001, error='ValueError')
        (folder / 'attempts.jsonl').write_text(json.dumps(row) + '\n')
        return folder, work, response, row

    def test_replay_preserves_immutable_prefix_and_charges_only_the_suffix(self):
        old, _, response, first = self.prefix()
        originals = {p: p.read_bytes() for p in old.rglob('*') if p.is_file()}
        self.request.side_effect = None
        self.request.return_value = response
        budget = batch.Reservations(D('1'), self.root)
        new = self.root / 'new'
        with contextlib.redirect_stdout(io.StringIO()):
            batch.routes.execute(self.spec(), new, budget.cap, budget=budget, prefix=old)
        rows = [json.loads(line) for line in (new / 'attempts.jsonl').read_text().splitlines()]
        self.assertEqual([row['task'] for row in rows], list(batch.routes.pilot.TASKS))
        self.assertEqual(self.request.call_count, 7)
        self.assertEqual([r['action'] for r in self.records()], ['reserved', 'charged'] * 7)
        self.assertNotIn(first['task'], {r['task'] for r in self.records()})
        self.assertEqual(budget.available(), D('0.993'))
        for key in ('seconds', 'started', 'reported_usd', 'task', 'model'):
            self.assertEqual(rows[0][key], first[key])
        self.assertNotIn('error', rows[0])
        self.assertFalse(rows[0]['passed'])
        self.assertIsNone(rows[0]['met'])
        self.assertEqual({p: p.read_bytes() for p in old.rglob('*') if p.is_file()}, originals)

    def test_inconsistent_prefix_rejected_before_reserving_or_sending(self):
        old, work, _, first = self.prefix()
        budget = batch.Reservations(D('1'), self.root)
        for case, row in [('gap', dict(first, task=list(batch.routes.pilot.TASKS)[1])),
                          ('cost', dict(first, reported_usd=0.012)), ('request', first)]:
            (old / 'attempts.jsonl').write_text(json.dumps(row) + '\n')
            if case == 'request':
                (work / 'request.json').write_text('{}')
            with self.subTest(case=case), self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()):
                batch.routes.execute(self.spec(), self.root / case, budget.cap, budget=budget, prefix=old)
        self.request.assert_not_called()
        self.assertEqual(self.records(), [])
