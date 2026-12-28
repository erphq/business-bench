"""Rehearsal adapters and offline receipt checks. Never call a real model."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/failure_prediction"))
import rehearsal_lm
import rehearsal_scores
import rehearsal_transfer as transfer
import rehearse


class RehearsalChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def test_cli_adapter_subscription_and_workspace(self):
        cli = self.d / "fake claude"
        cli.write_text(
            "#!"
            + sys.executable
            + "\n"
            + """
import json,os,sys
if sys.argv[1]=="auth":
    print(json.dumps(dict(loggedIn=True,authMethod=os.environ["METHOD"])))
else:
    assert os.getcwd()==os.path.realpath(os.environ["TARGET"])
    assert sys.stdin.read()=="Make a spreadsheet.\\n"
    assert all(f in sys.argv for f in ["--no-session-persistence","--strict-mcp-config","--restricted","--disable-slash-commands","--output-format","json","dontAsk"])
    assert "bypassPermissions" not in sys.argv
    print(json.dumps(dict(type="result",subtype="success",is_error=False,modelUsage={"sonnet-test":{}},num_turns=2)))
"""
        )
        cli.chmod(0o700)
        prompt = self.d / "task.txt"
        prompt.write_text("Make a spreadsheet.\n")
        ws = self.d / "my workspace"
        ws.mkdir()
        cmd = [ROOT / "harnesses/claude-code.sh", ws, prompt, self.d]
        env = dict(PATH=os.environ["PATH"], CLAUDE_BIN=str(cli), METHOD="claude.ai", TARGET=str(ws))
        subprocess.run(cmd, env=env, capture_output=True, check=True)
        self.assertEqual(rehearse.validate("claude-code", self.d)["models"], ["sonnet-test"])
        for change in (dict(METHOD="api_key"), dict(ANTHROPIC_API_KEY="fixture")):
            self.assertNotEqual(subprocess.run(cmd, env=env | change, capture_output=True).returncode, 0)

    def test_unfinished_turn(self):
        p = self.d / "codex_events.jsonl"
        p.write_text('{"type":"turn.started"}\n{"type":"error"}\n')
        with self.assertRaises(ValueError):
            rehearse.validate("codex-rehearsal", self.d)
        p.write_text('{"type":"turn.completed","usage":{"output_tokens":120}}\n')
        self.assertEqual(rehearse.validate("codex-rehearsal", self.d)["usage"]["output_tokens"], 120)

    def test_agent_error_even_on_exit_zero(self):
        (self.d / "claude.json").write_text('{"type":"result","subtype":"success","is_error":true}')
        with self.assertRaises(ValueError):
            rehearse.validate("claude-code", self.d)

    def test_reject_non_rehearsal(self):
        (self.d / "ready").mkdir()
        (self.d / "ready/cases.csv").write_text("case,track\nfresh-other,text\n")
        (self.d / "bank.csv").write_text("case,input_sha256\nfresh-other,abc\n")
        with self.assertRaisesRegex(ValueError, "99 rehearsal"):
            rehearse.verify(self.d)

    def fixture(self, inputs=70, output=80, seen=82):
        name = "bb-qwen3-4b"
        (self.d / "inputs.tokens").write_text(json.dumps(dict(task=inputs)))
        (self.d / "model.meta").write_text(
            json.dumps(
                dict(key="qwen3-4b", loaded_instances=[dict(id=name, config={"context_length": 40960})])
            )
        )
        row = dict(case="task", prompt_sha256="digest")
        record = dict(
            row,
            config=rehearsal_lm.config(name),
            response=dict(
                model_instance_id=name,
                output=[dict(type="message", content="a,b\n1,2\n")],
                stats=dict(total_output_tokens=output, input_tokens=seen),
            ),
        )
        path = self.d / "task.json"
        path.write_text(json.dumps(record))
        return row, name, path

    def test_message_integrity(self):
        row, name, path = self.fixture()
        self.assertEqual(rehearsal_scores.read_message(row, name, path)[1:], ("stop", b"a,b\n1,2\n"))
        with self.assertRaises(ValueError):
            rehearsal_scores.read_message(dict(row, prompt_sha256="wrong"), name, path)
        with self.assertRaises(ValueError):
            rehearsal_scores.read_message(row, "bb-qwen38-27b", path)

    def test_limits(self):
        for options, want in [
            (dict(output=8192), "length"),
            (dict(inputs=50000), "context"),
            (dict(seen=55), "context"),
            (dict(inputs=38500, seen=38512, output=3000), "context"),
        ]:
            self.assertEqual(rehearsal_scores.read_message(*self.fixture(**options))[1], want)

    def test_recheck_requires_malformed_csv_and_independent_failure(self):
        self.assertFalse(rehearsal_scores.ragged_csv(b'x,y\r\n"one,two",3\r\n'))
        (self.d / "workspace").mkdir()
        raw = dict(
            grader_errors=["lines"],
            checks=[
                dict(
                    name="lines",
                    detail="grader error: ParserError: tokenizing data",
                    required=True,
                    passed=False,
                ),
                dict(name="row count", detail="wrong", required=True, passed=False),
            ],
        )
        with (
            patch.object(rehearsal_scores.pilot, "assess", side_effect=ValueError("Grader error in test")),
            patch.object(rehearsal_scores.grade, "grade", return_value=raw),
        ):

            def replay(blob):
                return rehearsal_scores.text_grade(self.d, ["a.csv"], "stop", blob)

            with self.assertRaises(ValueError):
                replay(b'x,y\n"one,two",3\n')
            bad = b"x,y\none,two,3\n"
            self.assertIn("ParserError", replay(bad)["grader_error"])
            raw["checks"][1]["passed"] = True
            with self.assertRaises(ValueError):
                replay(bad)
            raw["checks"][1]["passed"] = False
            raw["checks"][0]["detail"] = "grader error: KeyError: missing"
            with self.assertRaises(ValueError):
                replay(bad)

    def test_four_system_panel(self):
        references, grades, targets = [], [], []
        for i in range(99):
            track = "text" if i < 51 else "workspace"
            ref = dict(
                track=track, workflow=str(i), case=f"old-{i}", **{k: 0.25 for k in transfer.pf.METHODS}
            )
            references.append(ref)
            grades.extend(
                dict(ref, system=s, model=s, status="fail" if i % 2 else "pass") for s in transfer.ARMS[track]
            )
            targets.extend(dict(ref, case=f"new-{i}-{j}") for j in range(4))
        panel = transfer.four_system(targets, grades, references)
        self.assertEqual(len(panel), 1584)
        self.assertEqual(panel[0]["probabilities"], panel[1]["probabilities"])
        self.assertNotEqual(panel[0]["rep"], panel[1]["rep"])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            transfer.four_system(targets, grades[:-1], references)
        with self.assertRaisesRegex(ValueError, "Reused"):
            transfer.four_system([references[0]] + targets[1:], grades, references)

    def test_no_server_request_by_default(self):
        for module in ("rehearse.py", "rehearsal_lm.py"):
            p = subprocess.run(
                [sys.executable, ROOT / "studies/failure_prediction" / module, "--help"], capture_output=True
            )
            self.assertEqual(p.returncode, 0)
            self.assertIn(b"--execute", p.stdout)
