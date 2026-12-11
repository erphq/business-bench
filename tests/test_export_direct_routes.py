"""Replay a synthetic provider run without credentials or network access."""
import contextlib
from decimal import Decimal
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
import export_direct_routes as ledger


class ExportDirectRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / 'private'
        spec = ledger.plan(['neon'])
        model = spec['arms']['neon']['configuration']['model']
        responses = []
        for task, target in ledger.pilot.TASKS.items():
            path = ledger.pilot.ROOT / 'tasks/desk' / task / 'reference_solution' / target
            responses.append(dict(model=model, provider='Google AI Studio', id='secret-request-id',
                                  usage=dict(prompt_tokens=105, completion_tokens=30, cost=0.125),
                                  choices=[dict(finish_reason='stop',
                                                message=dict(role='assistant', content=path.read_text()))]))
        with patch.object(ledger.routes.matrix, 'check_routes'), \
                patch.object(ledger.routes, 'check_budget', return_value=Decimal(1)), \
                patch.object(ledger.routes.router, 'request', side_effect=responses), \
                patch.object(ledger.routes.time, 'monotonic', side_effect=range(16)), \
                contextlib.redirect_stdout(io.StringIO()):
            ledger.routes.execute(spec, cls.folder, Decimal(1))

    def test_complete_public_ledger_is_redacted_and_consistent(self):
        data = ledger.export(self.folder)
        ledger.verify(data)
        self.assertEqual(len(data['attempts']), 8)
        self.assertTrue(all(row['passed'] for row in data['attempts']))
        self.assertTrue(all(row['finish'] == 'stop' for row in data['attempts']))
        for field in ['secret-request-id', 'messages', 'content', 'detail', 'max_usd']:
            self.assertNotIn(field, json.dumps(data))
        data['attempts'].pop()
        del data['sha256']
        data['sha256'] = ledger.pilot.sha(ledger.canonical(data))
        with self.assertRaises(ValueError):
            ledger.verify(data)

    def test_public_grok_receipts_retain_usage_and_bound_separate_reasoning(self):
        spec = ledger.plan(['grok'])
        rows = [json.loads(line) for line in (self.folder / 'attempts.jsonl').read_text().splitlines()]
        for row in rows:
            row.update(model='x-ai/grok-4.7', provider='xAI', finish='stop')
            del row['cell'], row['returned_model']
        data = dict(**ledger.header(spec), attempts=rows)
        rows[0]['usage'].update(output=11672, reasoning=11012)
        ledger.verify(dict(**data, sha256=ledger.pilot.sha(ledger.canonical(data))))
        self.assertEqual(rows[0]['reported_usd'], 0.125)
        for reasoning, output in [(11012, 11012 + 8193), (65537, 65538)]:
            rows[0]['usage'].update(output=output, reasoning=reasoning)
            with self.assertRaisesRegex(ValueError, 'Invalid usage'):
                ledger.verify(dict(**data, sha256=ledger.pilot.sha(ledger.canonical(data))))

    def test_public_missing_reasoning_is_route_specific(self):
        rows = [json.loads(line) for line in (self.folder / 'attempts.jsonl').read_text().splitlines()]
        for row in rows:
            row.update(finish='stop')
            del row['cell'], row['returned_model']
        rows[0]['usage']['reasoning'] = None
        for cell in ['command', 'ernie', 'neon']:
            spec = ledger.plan([cell])
            config = spec['arms'][cell]['configuration']
            for row in rows:
                row.update(model=config['model'], provider=config['provider_name'])
            data = dict(**ledger.header(spec), attempts=rows)
            data['sha256'] = ledger.pilot.sha(ledger.canonical(data))
            if cell == 'neon':
                with self.assertRaisesRegex(ValueError, 'Invalid usage'):
                    ledger.verify(data)
            else:
                ledger.verify(data)

    def test_free_ledger_rejects_positive_cost_even_with_new_checksum(self):
        spec = ledger.plan(['gemma-free'])
        rows = [json.loads(line) for line in (self.folder / 'attempts.jsonl').read_text().splitlines()]
        for row in rows:
            row['model'] = spec['arms']['gemma-free']['configuration']['model']
            row['reported_usd'] = 0
            row['finish'] = 'stop'
            del row['cell'], row['returned_model']
        data = dict(**ledger.header(spec), attempts=rows)
        ledger.verify(dict(**data, sha256=ledger.pilot.sha(ledger.canonical(data))))
        rows[0]['reported_usd'] = 0.01
        with self.assertRaisesRegex(ValueError, 'charge on a free route'):
            ledger.verify(dict(**data, sha256=ledger.pilot.sha(ledger.canonical(data))))

    def test_export_truncation_keeps_time_charge_usage_and_failed_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'replayed'
            shutil.copytree(self.folder, folder)
            path = folder / 'attempts.jsonl'
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            row = rows[1]
            task = row['task']
            work = folder / row['cell'] / task
            response = json.loads((work / 'response.json').read_text())
            response['choices'][0] = dict(finish_reason='length', message=dict(role='assistant', content=None))
            response['usage']['completion_tokens'] = 8192
            config = ledger.plan(['neon'])['arms']['neon']['configuration']
            answer, usage, grade = ledger.routes.grade_receipt(task, response, config)
            (work / 'response.json').write_text(json.dumps(response))
            (work / 'grade.json').write_text(json.dumps(grade))
            (work / ledger.pilot.TASKS[task]).write_bytes(answer)
            row.update(response_sha256=ledger.pilot.sha(answer), usage=usage, met=None, passed=False)
            path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            public = ledger.export(folder)
            out = public['attempts'][1]
            self.assertEqual(len(public['attempts']), 8)
            self.assertEqual(out['finish'], 'length')
            self.assertEqual(out['response_sha256'], ledger.pilot.sha(b''))
            for field in ('seconds', 'usage', 'reported_usd', 'started', 'passed', 'required', 'met'):
                self.assertEqual(out[field], row[field])
            del public['sha256']
            for changes in [dict(met=0), dict(passed=True), dict(finish='stop'), dict(finish='unknown')]:
                with patch.dict(out, changes), self.assertRaises(ValueError):
                    ledger.verify(dict(**public, sha256=ledger.pilot.sha(ledger.canonical(public))))

    def test_reject_edited_request_provider_and_cost(self):
        work = self.folder / 'neon' / next(iter(ledger.pilot.TASKS))
        for name, changes in [('request', dict(messages=[])), ('response', dict(provider='wrong')),
                              ('response', dict(usage=dict(prompt_tokens=105, completion_tokens=30, cost=0)))]:
            path = work / (name + '.json')
            original = path.read_bytes()
            try:
                path.write_text(json.dumps({**json.loads(original), **changes}))
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    ledger.export(self.folder)
            finally:
                path.write_bytes(original)
