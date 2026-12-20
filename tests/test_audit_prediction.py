"""Offline regression checks for the BusinessBench audit study."""

import json
import os
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/failure_prediction"))
import audit_review
import audit_rules as rules
import bank
import forecast
import open_check
import pilot_forecast
import prepare_cases
import risk_inputs as risk


class Inputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.ws = self.d / "workspace"
        self.ws.mkdir()

    def test_full_keys_and_conflict(self):
        a, b = "INV-2026-0100", "INV-2026-0101"
        self.assertEqual(risk.ID.findall(f"{a} {b}"), [a, b])
        (self.ws / "a.csv").write_text(f"invoice_id,amount\n{a},12.34\n{b},12.34\n")
        (self.ws / "b.csv").write_text(f"invoice_id,amount\n{a},12.35\n{b},12.34\n")
        x, n = risk.measure("", self.ws)
        self.assertEqual(n["conflicting_value"], 2)
        self.assertEqual(x["conflicting_value"], 0.5)
        self.assertEqual(x["shared_prefix"], 0.5)
        self.assertEqual(x["ambiguous_value"], 1.0)
        self.assertEqual(x["source_overlap"], 1.0)
        (self.d / "reference_solution").mkdir()
        (self.d / "reference_solution/a.csv").write_text("poison")
        (self.d / "task.yaml").write_text("trigger: absent")
        self.assertEqual((x, n), risk.measure("", self.ws))

    def test_controls_change_only_relevant_evidence(self):
        (self.ws / "a.csv").write_text("Start date,End,amount\n2026-03-15,2026-04-04,1.00\n")
        (self.ws / "b.csv").write_text("Amount\n10.00\n")
        log = self.ws / "calls.txt"
        log.write_text("2026-08-01 new\n2026-07-31 old\n")
        x, n = risk.measure("Starts by the 15th", self.ws)
        for k in ["unmatched_value", "period_crossing", "threshold_edge", "stale_order"]:
            self.assertEqual(x[k], 1.0)
        log.write_text("2026-07-31 old\n2026-08-01 new\n")
        self.assertEqual(risk.measure("Starts by the 15th", self.ws)[0], dict(x, stale_order=0))
        self.assertEqual(n["conflicting_value"], 0)
        self.assertEqual(risk.value("1,005.32 USD"), 100532)

    def test_currency_separation_and_symlink(self):
        for i, c in enumerate(["EUR", "USD"]):
            (self.ws / f"{i}.csv").write_text(f"invoice_id,currency,amount\nABC-1234,{c},10.50\n")
        _, n = risk.measure("", self.ws)
        self.assertEqual(n["ambiguous_value"], 0)
        self.assertEqual(n["conflicting_value"], 0)
        (self.ws / "linked.csv").symlink_to(self.ws / "1.csv")
        with self.assertRaises(ValueError):
            risk.measure("", self.ws)

    def test_boundaries_and_multiplicity(self):
        def bill(i, num, d, v="V"):
            return dict(ref=i, number=num, vendor=v, date=date(2026, 1, d), amount=D("20"))

        original = bill("B1", "X", 1)
        for num, d, flag in [("X", 17, True), ("Y", 11, True), ("X1", 12, False)]:
            self.assertEqual(bool(rules.policy_pairs([original, bill("B2", num, d)], 10)), flag)
        self.assertFalse(rules.policy_pairs([original, bill("B2", "X", 2, "other")], 10))
        self.assertEqual(rules.policy_pairs([bill("B2", "Y", 1), original], 10), {("B1", "B2")})

    def test_receipt_framing_and_private_outputs(self):
        row = dict(
            case="c", rep=1, workflow="payments-match-v2", system="s", job="c--r1", prompt_sha256="pin"
        )
        d = ROOT / "tasks/desk" / row["workflow"]
        names = prepare_cases.PLAN["tasks"][row["workflow"]]["outputs"]
        data = bank.pilot.reference_answer(d, names)
        client = SimpleNamespace(
            read_attempt=lambda *args: ({"finish": "stop", "prompt_sha256": "pin"}, data)
        )
        self.assertEqual(
            audit_review.submission(row, client, self.d),
            {k: (d / "reference_solution" / k).read_bytes() for k in names},
        )
        client.read_attempt = lambda *args: ({"finish": "length", "prompt_sha256": "pin"}, data)
        self.assertEqual(audit_review.submission(row, client, self.d), {})
        output = self.d / "c__s__r1/ws"
        output.mkdir(parents=True)
        (output / "matches.csv").write_bytes(b"example")
        (output / "bank_export.csv").write_bytes(b"untrusted")
        self.assertEqual(audit_review.submission(row, None, self.d), {"matches.csv": b"example"})
        (output / "link").symlink_to(self.d)
        with self.assertRaises(ValueError):
            audit_review.submission(row, None, self.d)

    def test_current_sources_and_policy_formats(self):
        d = ROOT / "tasks/desk/duplicate-invoice-finder/workspace"
        _, rows = rules.bills(d)
        self.assertTrue(all(r["number"].isdigit() for r in rows.values()))
        self.assertEqual(len(rules.policy_pairs(rows.values(), 10)), 10)
        d = ROOT / "tasks/desk/payments-match-v2/workspace"
        ids = [r["invoice_id"] for r in bank.table(d / "open_invoices.csv")]
        self.assertEqual({v for r in ids for v in risk.ID.findall(r)}, set(ids))
        self.assertGreater(len(set(ids)), 1)

    def test_balanced_but_wrong_account(self):
        d = ROOT / "tasks/desk/payroll-journal-entry"
        name = "payroll_je.csv"
        from audit_controls import corrupt

        changed = corrupt(d.name, {name: (d / "reference_solution" / name).read_bytes()})
        report = rules.review_output(d.name, d / "workspace", changed, None, D("100"))
        self.assertEqual(report["status"], "exception")
        self.assertEqual({r["check"] for r in report["findings"]}, {"account 2110", "account 2120"})
        self.assertTrue(report["threshold_reached"])
        self.assertEqual(D(report["largest_difference_usd"]), 100)
        self.assertIsNone(rules.review_output(d.name, d / "workspace", changed, None)["threshold_reached"])

    def test_empty_missing_and_unsupported(self):
        for t in ["other", *rules.RULES]:
            self.assertEqual(rules.review_output(t, self.ws, {}, None)["status"], "unresolved")
        with self.assertRaises(ValueError):
            rules.Review(None).report(D("NaN"))
        with self.assertRaises(rules.Unsupported):
            rules.number("1,23")
        with self.assertRaises(ValueError):
            audit_review.review({"workflow": "unknown"}, self.ws, {}, None, {}, {"attempt_sha256": "X"})

    def test_ledger_preserved_on_review_and_failed_replay(self):
        matrix = {"entries": [dict(case="c", rep=1, system="s", workflow="unknown")]}
        row = dict(matrix["entries"][0], status="fail", failure=1)
        path = self.d / "outcomes.jsonl"
        path.write_text(json.dumps(row) + "\n")
        before = bank.digest(path)
        args = SimpleNamespace(study=self.d, stage="pilot", thresholds=None, traces=None)

        def run(item):
            with (
                patch.object(audit_review, "replay", return_value=[item]),
                patch.object(open_check, "local_runner", return_value=object()),
            ):
                audit_review.run_audit(args, matrix, {"c": (self.d,)}, None, None)

        with self.assertRaises(ValueError):
            run(dict(row, status="pass", failure=0))
        self.assertFalse((self.d / "audit").exists())
        run(row)
        self.assertEqual(bank.digest(path), before)
        report = json.loads((self.d / "audit/findings.jsonl").read_text())
        self.assertEqual(report["attempt"], row)
        self.assertEqual(report["review"]["status"], "unresolved")

    def test_review_weighted_misses_and_referrals(self):
        findings = []
        labels = []
        sample = []
        for i, (w, s) in enumerate([(3, "exception"), (1, "checked"), (2, "unresolved")]):
            row = dict(case=str(i), system="a", rep=1, workflow="payments-match")
            sample.append(dict(row, weight=w, review_id=str(i)))
            labels.append(dict(review_id=str(i), human_verdict="fail"))
            findings.append(dict(attempt=row, review={"status": s}))
        r = audit_review.reviewer_rates(findings, sample, labels)
        self.assertEqual(r["miss_if_unresolved_escalated"], 1 / 6)
        self.assertEqual(r["unresolved_given_error"], 2 / 6)
        self.assertIsNone(r["flag_on_correct"])

    @unittest.skipUnless(os.getenv("BB_TEST_OPENAUDITOR"), "Private checkout optional")
    def test_pinned_local_core(self):
        runner = open_check.local_runner()
        report = rules.review_output(
            "duplicate-invoice-finder",
            ROOT / "tasks/desk/duplicate-invoice-finder/workspace",
            {
                "possible_duplicates.csv": (
                    ROOT / "tasks/desk/duplicate-invoice-finder/reference_solution/possible_duplicates.csv"
                ).read_bytes()
            },
            runner,
        )
        self.assertEqual(report["status"], "checked")
        self.assertEqual({r["pack"] for r in report["openauditor"]}, {open_check.OUTPUT, open_check.FINANCE})
        from openauditor.packs.agent_actions import EXAMPLE

        result = open_check.actions(runner, dict(items=[EXAMPLE["item"]], context=EXAMPLE["context"]))
        self.assertTrue(result["items"][0]["assertions"])


class Prediction(unittest.TestCase):
    def test_inactive_contrasts_and_train_only_scale(self):
        data = [[0, None, 0], [0, None, 1], [1, 0, 0.5], [1, 1, 0.5], [1, 0, 0.25]]
        result = forecast.deviations(data, np.array([0, 0, 1, 1, 0]), 4)
        self.assertEqual(result[-1, 1], 0)
        self.assertTrue(np.all(result[:, 0] == 0))
        self.assertLess(result[-1, 2], 0)

    def test_signal_and_no_outcome_leakage(self):
        rows = [
            dict(
                dict.fromkeys(prepare_cases.FEATURES, 0),
                **dict.fromkeys(risk.RISK, None),
                case=f"{t}{i}",
                family=t,
                workflow=t,
                parent=f"{t}{i}",
                rep=1,
                system="s",
                failure=i % 2,
                prompt_bytes=5,
                split="training" if i < 10 else "validation",
            )
            for t in "abcdef"
            for i in range(14)
        ]
        for row in rows:
            row["key_reuse"] = row["failure"]
        train = [r for r in rows if r["split"] == "training"]
        test = [r for r in rows if r["split"] == "validation"]
        output = forecast.fit(train, test, True)
        self.assertEqual(
            output,
            forecast.fit(train, [dict(r, failure=0, verdict="pass", open_auditor=1) for r in test], True),
        )
        old = forecast.fit(train, test)
        self.assertEqual(old, [{k: p[k] for k in forecast.METHODS} for p in output])
        best, score = forecast.choose(rows, True)
        self.assertNotEqual(best, "audit")
        self.assertLess(score["audit"], score["model"])
        report = forecast.summary(test, output, best, dict(forecast.RULE, draws=100), enhanced=True)
        self.assertTrue(report["meets_target"])

    def test_pilot_blind_and_repeatable(self):
        archive = [dict(task=str(i), failure=i % 2, system="s") for i in range(12)]
        visible = {r["task"]: dict.fromkeys(prepare_cases.FEATURES, 0) for r in archive}
        measures = {t: (dict.fromkeys(risk.RISK, 0.0), dict.fromkeys(risk.RISK, 1)) for t in visible}
        targets = [
            dict(visible["1"], **dict.fromkeys(risk.RISK, None), system="s", rep=r, workflow="1")
            for r in (1, 2)
        ]
        p = pilot_forecast.predict(archive, visible, measures, None, targets)
        self.assertEqual(p[0], p[1])
        self.assertEqual(
            p, pilot_forecast.predict(archive, visible, measures, None, [dict(t, failure=1) for t in targets])
        )
        self.assertGreater(p[0]["history"], p[0]["system"])
        self.assertEqual(set(p[0]), set(pilot_forecast.METHODS))
