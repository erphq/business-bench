"""The direct-route tests use only bundled tasks and stubbed HTTP responses."""
import contextlib
from decimal import Decimal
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
import direct_routes as direct


class DirectRoutesTests(unittest.TestCase):
    def setUp(self):
        self.spec = direct.plan('astra')
        self.route = self.spec['arms']['astra']['configuration']
        self.route['provider_name'] = 'OpenAI'
        task = next(iter(direct.pilot.TASKS))
        name = direct.pilot.TASKS[task]
        self.answer = (ROOT / 'tasks/desk' / task / 'reference_solution' / name).read_text()
        self.data = dict(model=self.route['model'], provider='OpenAI',
                         usage=dict(prompt_tokens=100, completion_tokens=50, cost=0.125),
                         choices=[dict(finish_reason='stop', message=dict(role='assistant', content=self.answer))])

    def test_offline_plan_and_exact_prompt(self):
        with patch.object(direct.matrix, 'fetch', side_effect=AssertionError('No HTTP')):
            spec = direct.plan('fable,neon,astra,deepseek-flash')
        self.assertEqual(spec['attempts'], 32)
        self.assertEqual(len(spec['prompts']), 8)
        for task, digest in spec['prompts'].items():
            prompt = direct.pilot.prompt(task)
            req = direct.payload(self.route, prompt)
            self.assertEqual(req['messages'], [dict(role='user', content=prompt)])
            self.assertEqual(direct.pilot.sha(prompt.encode()), digest)
            self.assertNotIn('tools', req)
            self.assertEqual(req['tool_choice'], 'none')
            self.assertEqual(req['max_tokens'], 8192)
            self.assertEqual(req['provider'], dict(only=['openai'], allow_fallbacks=False, require_parameters=True))

    def test_routes_without_explicit_none_still_forbid_tools(self):
        spec = direct.plan('glm,step,mimo,command')
        for arm in spec['arms'].values():
            config = dict(arm['configuration'], provider_name='Test provider')
            request = direct.payload(config, 'task')
            self.assertNotIn('tools', request)
            self.assertNotIn('tool_choice', request)
            self.assertEqual(request['provider']['only'], [config['provider']])
            self.assertTrue(request['provider']['require_parameters'])
            data = dict(self.data, model=config['model'], provider=config['provider_name'])
            direct.validate(data, config)
            with patch.dict(data['choices'][0]['message'], tool_calls=[{}]), self.assertRaises(ValueError):
                direct.validate(data, config)

    def test_confirm_attempt_count_and_explicit_cap_before_network(self):
        for args in [['--execute', '7', '--max-usd', '1', '--run', 'abc'], ['--execute', '8', '--run', 'abc']]:
            with patch.object(sys, 'argv', ['direct_routes.py', '--cells', 'astra', *args]), \
                    patch.object(direct, 'execute') as execute, contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit):
                direct.main()
            execute.assert_not_called()

    def test_spending_cap(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            direct.check_budget(Decimal('1'))
        for limit, remaining, reset in [(None, None, None), (2, 2, None), (1, 0.5, 'daily'), (1, 0, None)]:
            info = dict(limit=limit, limit_remaining=remaining, limit_reset=reset)
            with patch.dict(os.environ, OPENROUTER_API_KEY='test'), \
                    patch.object(direct, 'urlopen', return_value=io.BytesIO(json.dumps(dict(data=info)).encode())), \
                    self.assertRaises(ValueError):
                direct.check_budget(Decimal('1'))
        for invalid in ('0', 'Infinity', '-1', 'NaN'):
            with self.assertRaises(ValueError):
                direct.check_budget(Decimal(invalid))

    def test_free_route_requires_an_explicit_zero_even_in_a_paid_plan(self):
        spec = direct.plan('astra,gemma-free')
        config = dict(spec['arms']['gemma-free']['configuration'], provider_name='Google AI Studio')
        data = dict(self.data, model=config['model'], provider=config['provider_name'])
        for charge in [0.01, None, False]:
            with patch.dict(data['usage'], cost=charge), self.assertRaises(ValueError):
                direct.validate(data, config)
        with patch.dict(data['usage'], cost=0):
            self.assertEqual(direct.validate(data, config)[0].decode(), self.answer)

    def test_reject_route_tool_usage_and_price_errors(self):
        answer, counts = direct.validate(self.data, self.route)
        self.assertEqual(answer.decode(), self.answer)
        self.assertEqual(counts['output'], 50)
        choice = self.data['choices'][0]
        for target, changes in [(self.data, dict(provider='other')), (self.data, dict(model='other')),
                                (self.data, dict(usage={})), (choice, dict(finish_reason='length')),
                                (choice['message'], dict(tool_calls=[{}])),
                                (self.data['usage'], dict(is_byok=True)),
                                (self.data['usage'], dict(server_tool_use={'web_search_requests': 1}))]:
            with patch.dict(target, changes), self.assertRaises(ValueError):
                direct.validate(self.data, self.route)
        for value in (True, -1, float('nan'), 'unknown'):
            with self.assertRaises(ValueError):
                direct.reported_cost(dict(usage=dict(cost=value)))
        self.assertIsNone(direct.reported_cost({'usage': {}}))
        self.assertEqual(direct.reported_cost({'usage': {'cost': 0}}), 0)

    def test_replay_length_retains_partial_text_or_empty_output_without_grading(self):
        choice = self.data['choices'][0]
        choice['finish_reason'] = 'length'
        self.data['usage']['completion_tokens'] = direct.MAX_TOKENS
        task = 'cash-drawer-variance'
        with patch.object(direct.pilot, 'grade', side_effect=AssertionError('Partial output must not be graded')):
            for content in [{}, {'content': None}, {'content': ''}, {'content': 'partial,é\r\n  '}]:
                choice['message'] = dict(role='assistant', **content)
                with self.assertRaises(ValueError):
                    direct.validate(self.data, self.route)
                answer, usage, grade = direct.grade_receipt(task, self.data, self.route)
                self.assertEqual(answer, (content.get('content') or '').encode())
                self.assertEqual(usage['output'], 8192)
                self.assertEqual(grade, dict(task=task, passed=False, finish='length', checks=[],
                                             grader_errors=[], required=6, met=None))

    def test_grok_replay_counts_separate_reasoning_without_reducing_billed_usage(self):
        config = dict(direct.plan('grok')['arms']['grok']['configuration'], provider_name='xAI')
        data = dict(self.data, model=config['model'], provider='xAI')
        data['usage'].update(completion_tokens=11672, completion_tokens_details=dict(reasoning_tokens=11012))
        task = next(iter(direct.pilot.TASKS))
        with self.assertRaises(ValueError):
            direct.validate(data, config)
        _, usage, grade = direct.grade_receipt(task, data, config)
        self.assertTrue(grade['passed'])
        self.assertEqual((usage['output'], usage['reasoning']), (11672, 11012))
        self.assertEqual(direct.reported_cost(data), 0.125)
        with self.assertRaises(ValueError):
            direct.grade_receipt(task, self.data, self.route)
        for reasoning, visible in [(11012, 8193), (65537, 1), (11012, -1)]:
            data['usage'].update(completion_tokens=reasoning + visible,
                                 completion_tokens_details=dict(reasoning_tokens=reasoning))
            with self.assertRaises(ValueError):
                direct.grade_receipt(task, data, config)

    def test_bad_reasoning_subtotal_only_with_verifiable_billed_totals(self):
        task = next(iter(direct.pilot.TASKS))
        for cell, provider, output, detail in [('command', 'Cohere', 1848, 1850), ('ernie', 'Baidu', 8192, 8197)]:
            config = dict(direct.plan(cell)['arms'][cell]['configuration'], provider_name=provider)
            self.data['usage'].update(completion_tokens=output, total_tokens=output + 100,
                                      completion_tokens_details=dict(reasoning_tokens=detail))
            data = dict(self.data, model=config['model'], provider=provider)
            saved = json.dumps(data)
            _, usage, grade = direct.grade_receipt(task, data, config)
            self.assertTrue(grade['passed'])
            self.assertEqual(json.dumps(data), saved)
            self.assertEqual((usage['input'], usage['output'], usage['reasoning']), (100, output, None))
            with self.assertRaises(ValueError):
                direct.validate(data, config)
            with self.assertRaises(ValueError):
                direct.grade_receipt(task, self.data, self.route)
            for total in (None, output + 101, str(output + 100), True):
                with patch.dict(data['usage'], total_tokens=total), self.assertRaises(ValueError):
                    direct.grade_receipt(task, data, config)

    def test_length_replay_still_checks_route_cost_tools_and_usage(self):
        choice = self.data['choices'][0]
        choice['finish_reason'] = 'length'
        for target, change in [(self.data, dict(provider='wrong')), (self.data, dict(model='other')),
                               (self.route, dict(max_tokens=4096)), (self.data['usage'], dict(cost=None)),
                               (self.data['usage'], dict(completion_tokens=8193)),
                               (self.data['usage'], dict(prompt_tokens=0)), (choice, dict(finish_reason='error')),
                               (choice['message'], dict(tool_calls=[{}])), (choice['message'], dict(content=[]))]:
            with patch.dict(target, change), self.assertRaises(ValueError):
                direct.grade_receipt('chargeback-tracker', self.data, self.route)

    def test_unknown_cost_and_exhausted_key_stop_after_one_call(self):
        for cost in (None, 0.125):
            self.data['usage']['cost'] = cost
            with tempfile.TemporaryDirectory() as tmp, patch.object(direct.matrix, 'check_routes'), \
                    patch.object(direct, 'check_budget', return_value=Decimal('0.125')), \
                    patch.object(direct.router, 'request', return_value=self.data) as request, \
                    contextlib.redirect_stdout(io.StringIO()):
                run = Path(tmp) / 'pilot'
                with self.assertRaises(ValueError):
                    direct.execute(self.spec, run, Decimal('0.125'))
                request.assert_called_once()
                row = json.loads((run / 'attempts.jsonl').read_text())
                self.assertTrue(row['passed'])
                self.assertEqual(row['reported_usd'], cost)
                self.assertEqual(bool(row.get('error')), cost is None)
                self.assertEqual(run.stat().st_mode & 0o077, 0)
                self.assertEqual(len(list(run.glob('*/*/grade.json'))), 1)
