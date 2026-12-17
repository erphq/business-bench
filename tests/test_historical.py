"""Checks on the offline historical diagnostics, independent of any private package."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/failure_prediction"))

import historical as h
import history_sources as src


class Historical(unittest.TestCase):
    def test_identity(self):
        row = {"task": "a", "system": "s", "rep": 1}
        src.validate_panel([row], ["a"], ["s"], 1)
        for rows in [[], [row, row], [dict(row, system="x")]]:
            with self.assertRaisesRegex(ValueError, "attempt"):
                src.validate_panel(rows, ["a"], ["s"], 1)

    def test_workspace_match_and_timeout(self):
        # The frozen grader can accept completed work even if the process timed out.
        path = ROOT / "results/desk/complete-desk-comparison-2026-09-28/attempts.jsonl"
        row = next(
            r for r in map(json.loads, path.read_text().splitlines()) if r["timed_out"] and r["passed"]
        )
        task = row["task"]
        folder = src.DESK / task / "workspace"
        files = {p.relative_to(folder).as_posix(): src.digest(p) for p in src.files(folder)}
        self.assertEqual(0, src.desk_row(row, {task: files})["failure"])
        files[next(iter(files))] = "modified"
        with self.assertRaisesRegex(ValueError, "mismatch"):
            src.desk_row(row, {task: files})

    def test_earlier_rates(self):
        early = [{"task": t, "failure": int(t == "a")} for t in "ab" for _ in range(6)]
        pred = h.forward(early, ["a", "b"])
        self.assertEqual(pred["a"]["base"], 0.5)
        self.assertEqual(pred["a"]["history"], 0.75)
        self.assertEqual(pred["b"]["history"], 0.25)
        with self.assertRaises(ValueError):
            h.forward(early[1:], ["a", "b"])

    def test_no_held_label_leakage(self):
        tasks = ["payments-match", "payments-match-v2", "monthly-report", "monthly-report-v9"] + list(
            "abcdefghij"
        )
        rows = [
            {"task": t, "system": s, "rep": i, "failure": int((tasks.index(t) + i) % 3 == 0)}
            for t in tasks
            for s in "uv"
            for i in (1, 2, 3)
        ]
        visible = {t: dict.fromkeys(h.FEATURES, i) for i, t in enumerate(tasks)}
        sept = {t: {"category": t, "files": i} for i, t in enumerate(tasks)}
        prompt = {t: {"prompt_bytes": i + 1} for i, t in enumerate(tasks)}
        prior = {t: i / 15 for i, t in enumerate(tasks)}
        for count in [5, None]:

            def predict(r, folds=count):
                return h.held_out(r, visible, sept, prompt, prior, folds)

            before = predict(rows)
            folds = {r["task"]: r["fold"] for r in before}
            self.assertEqual(folds[tasks[0]], folds[tasks[1]])
            self.assertEqual(folds[tasks[2]], folds[tasks[3]])
            fold = folds[tasks[0]]
            flipped = [dict(r, failure=1 - r["failure"]) if r["fold"] == fold else r for r in before]
            new = predict([{k: r[k] for k in rows[0]} for r in flipped])
            for a, b in zip(before, new, strict=True):
                if a["fold"] == fold:
                    self.assertEqual(dict(a, failure=b["failure"]), b)

    def test_estimates(self):
        rows = [{"task": str(i), "failure": i % 2, "base": 0.5, "p": i % 2} for i in range(12)]
        r = h.compare(rows, ["p"])
        self.assertEqual(r["brier"], 0.25)
        self.assertEqual(r["results"]["p"]["interval"], [1.0, 1.0])
        self.assertEqual(h.transfer_check(rows, [dict(r, failure=0) for r in rows]), 1)
        with self.assertRaisesRegex(ValueError, "Invalid"):
            h.compare([dict(rows[0], p=-0.1)], ["p"])

    def test_registered_counts(self):
        data = src.prior_predictions()
        self.assertEqual(sum(c["attempts"] for c in data), 99)
        self.assertAlmostEqual(src.rate_error(data, "baseline_pass"), 0.2517361111111111)
        self.assertAlmostEqual(src.rate_error(data, "predicted_pass"), 0.25699904034734344)
