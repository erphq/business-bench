import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
import desk_matrix as matrix


class DeskMatrixTests(unittest.TestCase):
    def test_full_offline_plan(self):
        with patch.object(matrix, 'fetch', side_effect=AssertionError('unexpected network access')):
            plan = matrix.plan('offline', 'all', 'all', 3)
        catalog = json.loads(matrix.CATALOG.read_text())
        self.assertEqual(len(plan['tasks']), 187)
        self.assertEqual(plan['attempts'], 561 * len(catalog))
        self.assertEqual({row['open_weight'] for row in catalog}, {True, False})
        for arm in plan['arms'].values():
            self.assertTrue(arm['omit_cost'])
            self.assertTrue((ROOT / arm['configuration']['adapter']).is_file())

    def test_invalid_plans_and_wrong_attempt_count(self):
        for args in [('../bad', 'astra', 'all', 1), ('desk', 'all', 'all', 1),
                     ('ok', 'astra,astra', 'all', 2), ('ok', 'none', 'all', 2),
                     ('ok', 'all', 'bad-task', 1), ('ok', 'all', 'all', 0)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                matrix.plan(*args)
        with (patch.object(sys, 'argv', ['desk_matrix.py', '--label', 'ok', '--execute', '1']),
              patch.object(matrix, 'execute') as execute, contextlib.redirect_stderr(io.StringIO()),
              self.assertRaises(SystemExit)):
            matrix.main()
        execute.assert_not_called()
        argv = ['desk_matrix.py', '--label', 'ok', '--cells', 'astra', '--check-routes', '--execute', '561']
        with (patch.object(sys, 'argv', argv), patch.object(matrix, 'execute') as execute,
              contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit)):
            matrix.main()
        execute.assert_not_called()

    def test_artifact_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / 'ws'
            ws.mkdir()
            (ws / 'link').symlink_to(root)
            with self.assertRaises(ValueError):
                matrix.run.checked_files(ws)
            with self.assertRaises(ValueError):
                matrix.run.checked_files(ws / 'link')

    def test_route_or_revision_drift(self):
        plan = matrix.plan('check', 'astra', 'address-standardize', 1)
        c = plan['arms']['reference-router-astra']['configuration']
        catalog = [{'id': c['model'], 'canonical_slug': c['revision'], 'is_open_weight': c['open_weight']}]
        route = dict(provider_name='OpenAI', tag=c['provider'], status=0, max_completion_tokens=c['max_tokens'],
                     supported_parameters=['tools', 'reasoning', 'max_tokens'])
        with patch.object(matrix, 'fetch', side_effect=[catalog, {'endpoints': [route]}]):
            matrix.check_routes(plan)
        with patch.object(matrix, 'fetch', side_effect=[catalog, {'endpoints': [dict(route, tag='other')]}]):
            with self.assertRaisesRegex(ValueError, 'Route unavailable'):
                matrix.check_routes(plan)
        catalog[0]['canonical_slug'] = 'different'
        with patch.object(matrix, 'fetch', return_value=catalog), self.assertRaisesRegex(ValueError, 'changed'):
            matrix.check_routes(plan)

    def test_adapter_uses_fresh_config_and_forwards_only_requested_route(self):
        # Stand in for the private Node runtime. No external model or Docker required.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node = root / 'node'
            node.write_text(f'#!{sys.executable}\n' + """
import json, os
from pathlib import Path
home = Path(os.environ['PROTO_APP_HOME_OVERRIDE'])
cfg = json.loads((home / '.proto/config.json').read_text())
assert cfg['selectedModel'] == 'custom::example/model'
assert cfg['llm']['maxTokens'] == 64000
assert cfg['llmProviders']['custom']['apiKey'] == 'fixture'
assert os.environ['CACHE_BENCH_PROVIDER_ONLY'] == 'example/fp8'
assert 'OPENROUTER_API_KEY' not in os.environ
assert Path(os.environ['PROTO_PROVIDER_TRACE_DIR']).is_dir()
print(home)
""")
            node.chmod(0o755)
            (root / 'ws').mkdir()
            (root / 'prompt').write_text('Test adapter.')
            env = dict(PATH=tmp + os.pathsep + os.environ['PATH'], TMPDIR=tmp, OPENROUTER_API_KEY='fixture',
                       BENCH_ROUTER_MODEL='example/model', CACHE_BENCH_PROVIDER_ONLY='example/fp8',
                       PROTO_REQUEST_MAX_TOKENS='64000', BENCH_PROTO_CLI='/dummy/index.mjs')
            attempts = [subprocess.check_output(
                [ROOT / 'harnesses/proto-router.sh', root / 'ws', root / 'prompt', root / 'out'],
                env=env, text=True).strip() for _ in range(2)]
            self.assertNotEqual(*attempts)

    def test_frozen_receipts_and_private_export(self):
        task = 'address-standardize'
        with (tempfile.TemporaryDirectory() as tmp, patch.object(matrix, 'RESULTS', Path(tmp)),
              patch.object(matrix.desk, 'expected_tasks', return_value={task})):
            plan = matrix.plan('fixture', 'astra,glm', task, 1)
            plan['execution_window_utc'] = ['fixture', 'fixture']
            root = Path(tmp)
            (root / 'fixture').mkdir()
            matrix.save(root / 'fixture/campaign.json', plan)
            for i, arm in enumerate(plan['arms'].values()):
                cfg, label = arm['configuration'], arm['label']
                run_id = task + '__reference-router__r1'
                folder = root / label / run_id
                source = 'workspace' if i else 'reference_solution'
                shutil.copytree(matrix.TASKS / task / source, folder / 'ws')
                receipts = root / 'receipts' / label
                receipts.mkdir(parents=True)
                row = dict(task=task, run_id=run_id, router=cfg, run=1, category='reformatting',
                           wall_s=1, passed=False, timed_out=False, exit_code=0, cost_usd=None,
                           usage=dict(input=1, by_model={'custom::' + cfg['model']: {'input': 1}}))
                matrix.save(folder / 'result.json', row)
                matrix.write_receipt(folder, receipts, cfg)
                receipt = json.loads((receipts / (run_id + '.json')).read_text())
                self.assertEqual(receipt['original_result_sha256'], matrix.sha(folder / 'result.json'))
                self.assertTrue(receipt['artifact_hashes'])
                with self.assertRaises(FileExistsError):
                    matrix.write_receipt(folder, receipts, cfg)
            with contextlib.redirect_stdout(io.StringIO()):
                matrix.desk.export('fixture', None, root, root / 'receipts', desk=root)
                summary = matrix.desk.verify_campaign(root / 'fixture')
            self.assertEqual([s['passed'] for s in summary], [1, 0])
            self.assertTrue(all(s['estimated_cost_mean_usd'] is None for s in summary))
            provenance = root / 'fixture/provenance.json'
            original = json.loads(provenance.read_text())
            for key, value in [('included_arms', []), ('configurations', {}), ('repetitions', 2)]:
                with self.subTest(key=key), self.assertRaisesRegex(AssertionError, 'Provenance'):
                    provenance.write_text(json.dumps({**original, key: value}))
                    matrix.desk.verify_campaign(root / 'fixture')
            provenance.write_text(json.dumps(original))
            # Repetitions have identical raw IDs across models. A label swap must fail.
            command = [sys.executable, '-c', matrix.desk.REMOTE, str(root), str(root / 'receipts')]
            swapped = [['reference-router-astra', label, {}, True, plan['arms']['reference-router-astra']['configuration']]]
            export = subprocess.run(command, input=json.dumps(swapped), capture_output=True, text=True)
            self.assertNotEqual(export.returncode, 0)
            self.assertIn('Router configuration mismatch', export.stderr)
            row['usage']['by_model'] = {'other': {'input': 1}}
            (folder / 'result.json').write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, 'unexpected model'):
                matrix.write_receipt(folder, receipts, cfg)


if __name__ == '__main__':
    unittest.main()
