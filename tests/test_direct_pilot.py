"""Offline pilot checks. No subscription, model calls, or private pilot files."""
import contextlib
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
import export_direct_pilot as ledger


class DirectPilotTests(unittest.TestCase):
    def setUp(self):
        self.model, self.task = 'gpt-6-luna', 'cash-drawer-variance'
        self.name = ledger.pilot.TASKS[self.task]
        patcher = patch.multiple(ledger.pilot, MODELS=[self.model], TASKS={self.task: self.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / 'private'
        self.folder = self.run_dir / self.model / self.task
        self.folder.mkdir(parents=True)
        self.spec = ledger.plan('codex-cli 0.177.1')
        (self.run_dir / 'plan.json').write_text(json.dumps(self.spec))
        answer = (ROOT / 'tasks/desk' / self.task / 'reference_solution' / self.name).read_bytes()
        self.events = [
            dict(type='thread.started', thread_id='private-thread-id'),
            dict(type='turn.started'),
            dict(type='item.completed', item=dict(id='item', type='agent_message',
                                                  phase='final_answer', text=answer.decode())),
            dict(type='turn.completed', usage=dict(input_tokens=101, cached_input_tokens=5,
                                                   cache_write_input_tokens=0, output_tokens=49,
                                                   reasoning_output_tokens=7)),
        ]
        self.timing = dict(model=self.model, task=self.task, started=datetime.now(timezone.utc).isoformat(),
                           seconds=2.125, exit=0)
        self.put('timing.json', self.timing)
        (self.folder / 'prompt.txt').write_text(ledger.pilot.prompt(self.task))
        (self.folder / self.name).write_bytes(answer)
        (self.folder / 'stderr.txt').write_text('WARNING: This thread is configured to ask a human for approval. PRIVATE\n')
        self.grade = ledger.pilot.grade(self.task, answer)
        self.put('grade.json', self.grade)
        log = self.folder / 'events.jsonl'
        log.write_bytes(self.log())
        end = datetime.fromisoformat(self.timing['started']).timestamp() + self.timing['seconds']
        os.utime(log, (end, end))

    def log(self):
        return b'\n'.join(ledger.canonical(event) for event in self.events)

    def put(self, name, data):
        (self.folder / name).write_text(json.dumps(data))

    def test_regrade_then_verify_without_private_records(self):
        data = ledger.export(self.run_dir)
        self.run_dir.rename(self.run_dir.with_name('moved'))
        ledger.verify(data)
        row = data['attempts'][0]
        self.assertTrue(row['passed'])
        self.assertEqual(row['met'], row['required'])
        self.assertEqual(row['usage']['input_tokens'], 101)
        for private in ['private-thread-id', 'PRIVATE', 'detail', 'thread_id', 'stderr',
                        self.events[2]['item']['text'].splitlines()[0]]:
            self.assertNotIn(private, json.dumps(data))

    def test_invalid_public_fields_even_when_rehashed(self):
        data = ledger.export(self.run_dir)
        for change in [dict(passed=False), dict(met=0), dict(seconds=30), dict(required=True),
                       dict(model='different'), dict(prompt_sha256='0' * 64), dict(stderr='redact'),
                       dict(usage=dict(self.events[-1]['usage'], input_tokens=-1))]:
            payload = {k: v for k, v in data.items() if k != 'sha256'}
            payload['attempts'] = [{**data['attempts'][0], **change}]
            payload['sha256'] = ledger.pilot.sha(ledger.canonical(payload))
            with self.subTest(fields=list(change)), self.assertRaises(ValueError):
                ledger.verify(payload)

    def test_reject_tools_extra_turns_and_invalid_usage(self):
        ledger.extract(self.log(), set())
        with self.assertRaises(ValueError):
            ledger.extract(self.log(), {'private-thread-id'})
        for target, change in [(self.events[2]['item'], dict(type='command_execution')),
                               (self.events[2], dict(tool='shell')),
                               (self.events[-1]['usage'], dict(cached_input_tokens=102)),
                               (self.events[-1]['usage'], dict(key='sensitive')),
                               (self.events[-1]['usage'], dict(output_tokens=True))]:
            with patch.dict(target, change), self.assertRaises(ValueError):
                ledger.extract(self.log(), set())
        self.events.insert(2, self.events[1])
        with self.assertRaises(ValueError):
            ledger.extract(self.log(), set())
        with self.assertRaises(ValueError):
            ledger.load('{"type":"tool","type":"agent_message"}')

    def test_reject_incomplete_or_changed_inputs_timing_and_results(self):
        for name, content in [('timing.json', json.dumps(dict(self.timing, seconds=99))),
                              ('timing.json', json.dumps(dict(self.timing, exit=1))),
                              ('stderr.txt', 'ERROR unexpected diagnostic'), ('prompt.txt', 'changed'),
                              (self.name, 'changed'), ('grade.json', json.dumps(dict(self.grade, passed=False)))]:
            path = self.folder / name
            original, mtime = path.read_bytes(), path.stat().st_mtime
            path.write_text(content)
            with self.subTest(file=name), self.assertRaises(ValueError):
                ledger.export(self.run_dir)
            path.write_bytes(original)
            os.utime(path, (mtime, mtime))
        (self.folder / 'events.jsonl').unlink()
        with self.assertRaises(ValueError):
            ledger.export(self.run_dir)

    def test_output_never_overwritten(self):
        out = self.run_dir.parent / 'public.json'
        out.write_text('keep')
        args = ['export_direct_pilot.py', str(self.run_dir), '--output', str(out)]
        with patch.object(sys, 'argv', args), patch.object(ledger, 'export', return_value={}), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ledger.main()
        self.assertEqual(out.read_text(), 'keep')
