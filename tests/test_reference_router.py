"""Offline tests. The model transport and all Docker invocations are test doubles."""
import io
import json
import os
from pathlib import Path
import sys
import time
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'bench'))
import desk_matrix as matrix
import reference_router as agent


class ReferenceRouterTests(unittest.TestCase):
    def setUp(self):
        plan = matrix.plan('smoke', 'glm', 'address-standardize', 1)
        self.config = plan['arms']['reference-router-glm']['configuration']
        self.config.update(image_id='sha256:' + 'a' * 64, provider_name='Z.AI')
        self.response = dict(model=self.config['model'], provider='Z.AI',
                             choices=[dict(message=dict(role='assistant', content='Done.'), finish_reason='stop')],
                             usage=dict(prompt_tokens=20, completion_tokens=9,
                                        prompt_tokens_details=dict(cached_tokens=10),
                                        completion_tokens_details=dict(reasoning_tokens=3)))

    def test_public_default_and_private_opt_in(self):
        self.assertEqual(self.config['adapter'], 'harnesses/reference-router.sh')
        private = matrix.plan('private', 'glm', 'all', 1, 'proto')
        self.assertEqual(private['arms']['proto-router-glm']['configuration']['adapter'], 'harnesses/proto-router.sh')
        with self.assertRaises(ValueError):
            matrix.run.run_one('', 'example', 'reference-router', 1, 'example', None)

    def test_multiturn_offline(self):
        call = dict(id='read', type='function', function=dict(
            name='run_python', arguments=json.dumps(dict(code='print(7)'))))
        message = dict(role='assistant', content=None, reasoning_details=[dict(type='reasoning.text')], tool_calls=[call])
        first = dict(self.response, choices=[dict(message=message, finish_reason='tool_calls')])
        trace, tool = io.StringIO(), Mock(return_value='7')
        with patch.object(agent, 'request', side_effect=[first, self.response]) as send:
            usage = agent.evaluate('Task', self.config, time.monotonic() + 60, trace, tool)
        tool.assert_called_once_with('print(7)')
        payload = send.call_args.args[0]
        self.assertEqual(payload['provider'], dict(only=['z-ai/fp8'], allow_fallbacks=False, require_parameters=True))
        self.assertEqual(payload['messages'][-2], message)
        self.assertEqual(payload['messages'][-1], dict(role='tool', tool_call_id='read', content='7'))
        self.assertEqual(usage['by_model'][self.config['model']],
                         dict(requests=2, input=40, output=18, cached_input=20, reasoning=6))
        self.assertEqual(len(trace.getvalue().splitlines()), 2)

    def test_identity_and_usage_checked_before_tools(self):
        for invalid in [dict(model='wrong'), dict(provider='wrong'), dict(usage={}),
                        dict(usage=dict(prompt_tokens=3, completion_tokens=-1)), dict(error='unavailable')]:
            tool = Mock()
            with (self.subTest(invalid=invalid), patch.object(agent, 'request', return_value=dict(self.response, **invalid)),
                  self.assertRaises(ValueError)):
                agent.evaluate('Task', self.config, time.monotonic() + 60, io.StringIO(), tool)
            tool.assert_not_called()

    def test_generated_code_only_reaches_networkless_container_stdin(self):
        code = 'print("untrusted task input")'
        with (patch.object(agent.sys, 'platform', 'linux'),
              patch.dict(os.environ, {'OPENROUTER_API_KEY': 'fixture-secret', 'DOCKER_CONTEXT': 'rootless'}),
              patch.object(agent.subprocess, 'run', return_value=Mock(returncode=0, stdout=b'ok')) as run):
            self.assertEqual(agent.run_python(code, '/opaque/ws', self.config, 'dummy'), 'Exit 0\nok')
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:2], ['docker', 'run'])
        self.assertEqual(run.call_args.kwargs['input'], code.encode())
        self.assertEqual(run.call_args.kwargs['env']['DOCKER_CONTEXT'], 'rootless')
        self.assertNotIn('OPENROUTER_API_KEY', run.call_args.kwargs['env'])
        self.assertNotIn(code, str(cmd))
        self.assertNotIn('fixture-secret', str(run.call_args))
        self.assertIn('--network=none', cmd)
        self.assertIn('--read-only', cmd)
        self.assertIn('--cap-drop=ALL', cmd)
        self.assertIn('env -i ', cmd[-1])
        self.assertEqual(cmd[cmd.index('--mount') + 1], 'type=bind,src=/opaque/ws,dst=/work')

    def test_deadline_marked_separately_from_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt = Path(tmp) / 'task'
            prompt.write_text('Task')
            env = dict(BENCH_REFERENCE_CONFIG=json.dumps(self.config), BENCH_TIMEOUT_MS='1000')
            with (patch.object(agent.sys, 'platform', 'linux'), patch.dict(os.environ, env),
                  patch.object(agent.sys, 'argv', ['controller', tmp, str(prompt), tmp]),
                  patch.object(agent.time, 'monotonic', side_effect=[0, 0, 2]),
                  patch.object(agent, 'request', return_value=self.response), self.assertRaises(SystemExit) as stopped):
                agent.main()
            self.assertEqual(stopped.exception.code, 124)
            self.assertEqual(json.loads((Path(tmp) / 'usage.json').read_text())['requests'], 1)

    def test_no_host_fallback(self):
        with patch.object(agent.subprocess, 'run') as run:
            with patch.object(agent.sys, 'platform', 'darwin'), self.assertRaises(ValueError):
                agent.run_python('x', '/opaque/ws', self.config, 'dummy')
            with patch.object(agent.sys, 'platform', 'linux'), self.assertRaises(ValueError):
                agent.run_python('x', '/opaque/ws', dict(self.config, image_id='unresolved'), 'dummy')
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
