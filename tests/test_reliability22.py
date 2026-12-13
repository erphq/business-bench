"""Guard the additive, offline study without running models or editing website data."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from studies.reliability22 import pilot


class ReliabilityPilot(unittest.TestCase):
    def test_join_and_scope(self):
        selected, cases = pilot.inputs()
        self.assertEqual(len(selected), 22)
        self.assertEqual(len(cases), 1182)
        self.assertEqual(len({r["case_id"] for r in cases}), 1182)
        self.assertEqual({r["split"] for r in cases}, {"evaluation"})
        self.assertEqual({r["workflow"] for r in cases}, set(selected))
        self.assertEqual(sum(r["kind"] == "pitfall" for r in selected.values()), 15)
        self.assertEqual(sum(r["kind"] == "difficulty" for r in selected.values()), 7)
        self.assertEqual(sum(r["indexed_cases"] for r in selected.values()
                             if r["kind"] == "difficulty"), 294)
        self.assertEqual(sum(len(r["december"]) for r in selected.values()), 154)
        self.assertNotIn("duplicate-payments", selected)  # development case family
        self.assertNotIn("duplicate-invoice-finder", selected)  # no September controls
        self.assertEqual(selected["inventory-count-reconcile"]["indexed_cases"], 110)

    def test_incorrect_joins_rejected(self):
        case = dict(case_id="one", split="evaluation", workflow="test")
        with self.assertRaisesRegex(ValueError, "Invalid case"):
            pilot.cohort([case, case], {}, [])
        with self.assertRaisesRegex(ValueError, "Invalid case"):
            pilot.cohort([dict(case, split="development")], {}, [])
        plan = dict(cells=["a"], tasks={"test": dict(prompt_sha256="digest")})
        receipt = dict(task="test", cell="a", prompt_sha256="digest", passed=True, status="pass")
        with self.assertRaisesRegex(ValueError, "duplicate December"):
            pilot.cohort([case], plan, [receipt, receipt])
        with self.assertRaisesRegex(ValueError, "Inconsistent receipt"):
            pilot.cohort([case], plan, [dict(receipt, prompt_sha256="other")])

    def test_public_prompt_and_multifile_roundtrip(self):
        rows, _ = pilot.inputs()
        row = rows["credit-notes-apply"]
        folder = pilot.prepare.DESK / row["task"]
        text = pilot.prompt_for(folder, row)
        original = json.loads((pilot.STUDY / "plan.json").read_text())["tasks"][row["task"]]
        self.assertEqual(pilot.prepare.sha(text.encode()), original["prompt_sha256"])
        names = row["outputs"]
        self.assertEqual(len(names), 2)
        data = pilot.reference_answer(folder, names)
        self.assertEqual(pilot.assess(folder, names, "stop", data)["status"], "pass")
        self.assertEqual(pilot.assess(folder, names, "stop", b"missing")["status"], "format")
        self.assertEqual(pilot.assess(folder, names, "length", data)["status"], "cutoff")

    def test_grader_fault_never_counts_as_a_failure(self):
        with patch.object(pilot, "grade", return_value={"grader_errors": ["bad check"]}):
            with self.assertRaisesRegex(ValueError, "Grader error"):
                pilot.check_fixture(Path("test"), Path("workspace"), False)

    def test_bad_columns_in_either_file_are_format_errors(self):
        rows, _ = pilot.inputs()
        task = "credit-notes-apply"
        folder = pilot.prepare.DESK / task
        names = rows[task]["outputs"]
        data = pilot.reference_answer(folder, names)
        for before, after in [(b"credit_amount", b"missing"), (b"invoice,customer,balance", b"invoice")]:
            with self.subTest(before=before):
                verdict = pilot.assess(folder, names, "stop", data.replace(before, after, 1))
                self.assertEqual(verdict["status"], "format")
                self.assertTrue(verdict["failed_checks"])
        folder = pilot.prepare.DESK / "chargeback-tracker"
        self.assertEqual(pilot.assess(folder, ["chargebacks.csv"], "stop", b"")["status"], "format")

    def test_offline_reply_contract(self):
        batch = [dict(prompt_sha256="a", repeat=i, system="one", finish="stop", answer="text")
                 for i in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "replies.jsonl"

            def read(rows):
                path.write_text("".join(json.dumps(r) + "\n" for r in rows))
                return pilot.read_replies(path, {"a": "prompt"})

            self.assertEqual(read(batch)[0], "one")
            for bad in (batch[:-1], batch + batch[:1], batch[:2] + [dict(batch[2], system="two")],
                        [dict(batch[0], prompt_sha256="unknown")], [dict(batch[0], repeat=True)]):
                with self.assertRaises(ValueError):
                    read(bad)

    def test_pair_reports_same_run_comparison(self):
        passed = dict(status="pass")
        missed = dict(status="cutoff")
        self.assertEqual(pilot.summarize([passed] * 3, [missed, passed, passed]),
                         dict(passes=2, passed_every_time=False, difference_in_passes=-1))
        with self.assertRaises(ValueError):
            pilot.summarize([passed] * 3, [passed])

    def test_score_compares_each_variant_to_fresh_baseline(self):
        task = "chargeback-tracker"
        rows, _ = pilot.inputs()
        row = rows[task]
        with tempfile.TemporaryDirectory() as td:
            temp = Path(td)
            prompts, locations, batch = {}, {}, []
            row["conditions"] = []
            for path, label, _, _ in pilot.fixtures(row, temp / task):
                prompt = pilot.prompt_for(path, row)
                key = pilot.prepare.sha(prompt.encode())
                prompts[key] = prompt
                locations[key] = path
                row["conditions"].append(dict(label=label, prompt_sha256=key))
                data = pilot.reference_answer(path, row["outputs"]).decode()
                for i in (1, 2, 3):
                    answer = "" if i == 2 and label != "baseline" else data
                    batch.append(dict(system="test", prompt_sha256=key, repeat=i,
                                      finish="stop", answer=answer))
            self.assertEqual(len(prompts), 4)
            self.assertEqual(row["negative_controls"], 5)
            replies = temp / "replies.jsonl"
            replies.write_text("".join(json.dumps(r) + "\n" for r in batch))
            report = pilot.score(replies, {task: row}, prompts, locations)
            self.assertEqual([r["difference_in_passes"] for r in report["results"]], [0, -1, -1, -1])
            self.assertTrue(report["results"][0]["passed_every_time"])
            self.assertEqual(report["results"][1]["outcomes"][1]["status"], "format")

    @patch.dict(os.environ, OPENPYXL_LXML="False")
    def test_credit_note_difficulty_can_preserve_or_change_the_answer(self):
        rows, _ = pilot.inputs()
        row = rows["credit-notes-apply"]
        with tempfile.TemporaryDirectory() as td:
            variants = {label: path for path, label, _, _ in pilot.fixtures(row, Path(td) / row["task"])}
            original = pilot.reference_answer(variants["baseline"], row["outputs"])
            for label, expected in [("cross_doc=1", True), ("scale=2", False)]:
                folder = variants[label]
                reference = pilot.reference_answer(folder, row["outputs"])
                self.assertIs(pilot.baseline_still_works(folder, row, original, reference), expected)
            with patch.object(pilot, "assess", return_value={"status": "pass"}):
                with self.assertRaisesRegex(ValueError, "Review original answer"):
                    pilot.baseline_still_works(variants["scale=2"], row, original, b"different")

    def test_custom_checks_in_a_hidden_checkout(self):
        task = "onboarding-welcome-email"
        rows, _ = pilot.inputs()
        with tempfile.TemporaryDirectory() as td:
            checkout = Path(td) / ".codex" / "tasks"
            shutil.copytree(pilot.prepare.DESK / task, checkout / "desk" / task)
            shutil.copytree(pilot.prepare.DESK.parent / "lib", checkout / "lib")
            with patch.object(pilot.prepare, "DESK", checkout / "desk"):
                conditions = list(pilot.fixtures(rows[task], Path(td) / "run"))
            self.assertEqual(len(conditions), 7)
            self.assertEqual(rows[task]["negative_controls"], 5)

    def test_existing_output_untouched(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "fresh output"):
                pilot.build(Path(td))


if __name__ == "__main__":
    unittest.main()
