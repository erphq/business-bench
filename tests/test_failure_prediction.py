"""Offline controls. All outcomes in these unit tests are intentionally synthetic."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/failure_prediction"))
import bank
import diagnostics
import campaign
import forecast
import prepare_cases
import variants


class OfflineStudy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def test_repairs_isolated(self):
        # The canonical example also needs the source-integrity checks.
        src = ROOT / "tasks/desk/expense-categorize"
        old = bank.tree(src)
        d = self.base / "expense"
        shutil.copytree(src, d)
        spec = bank.repair(d)
        bank.mandatory(d, spec)
        self.assertEqual(22, bank.controls(d, spec))
        self.assertEqual(old, bank.tree(src))
        self.assertEqual(spec, bank.repair(d))
        for c in spec["checks"]:
            if c.get("must_match_keys"):
                c["must_match_keys"].append("no-such-transaction")
        with self.assertRaisesRegex(ValueError, "Missing mandatory"):
            bank.mandatory(d, spec)

    def test_collision_seed(self):
        tmp = self.base / "s"
        g = variants.generator("inventory-count-reconcile", tmp)
        d = self.base / "inventory"
        g.generate(str(d), seed=73011)
        self.assertFalse(bank.inventory_collision(d))
        bank.mandatory(d, bank.repair(d))
        self.assertFalse(bank.recompute.compare(d, "inventory-count-reconcile")[1])

    def test_blind_inputs(self):
        ws = self.base / "workspace"
        ws.mkdir()
        (ws / "source.csv").write_text("id,value\nABC-0001,30.00\nABC-0001,30.00\n")
        (ws / "other.csv").write_text("record,value\nABC-0001,30.01\n")
        a = prepare_cases.features("pay only on request", ws)
        self.assertEqual(a["cross_file_ids"], 1)
        self.assertGreater(a["ambiguous_amounts"], 0)
        (self.base / "task.yaml").write_text("checks: [secret]")
        (self.base / "reference").write_text("wrong")
        (ws / "source.csv").rename(ws / "another.csv")
        self.assertEqual(a, prepare_cases.features("pay only on request", ws))
        (ws / "leak").symlink_to(self.base / "reference")
        with self.assertRaises(ValueError):
            prepare_cases.features("", ws)

    def test_protocol_partition(self):
        data = [dict(workflow="payments-match-v2", case=str(i)) for i in range(30)]
        prepare_cases.assign(data, "development")
        self.assertEqual(sum(r["stage"] == "pilot" for r in data), 4)
        self.assertEqual(sum(r["split"] == "validation" for r in data), 6)
        self.assertTrue(all(r["family"] == "payments-match" for r in data))
        self.assertEqual(list(reversed(data)), prepare_cases.assign(list(reversed(data)), "development"))

    def test_plan_makes_no_provider_call(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network request")):
            selected = campaign.routes(["deepseek-flash", "sonnet", "astra"])
            self.assertEqual(set(selected._pinned_arms()), {"deepseek-flash", "sonnet", "astra"})
            self.assertEqual(selected._plan({"example": "hi"})["attempts"], 3)
            self.assertEqual(len(campaign.routes(["kimi"])._pinned_arms()), 1)
        with self.assertRaises(ValueError):
            campaign.routes(["kimi", "kimi"])

    def test_attempt_integrity(self):
        entry = dict(case="one", system="s", rep=1, track="text")
        m = dict(entries=[entry])
        valid = dict(entry, status="pass", failure=0, started="2026-10-03T03:01:06+00:00")
        forecast.check_outcomes(m, [valid], after="2026-10-01T00:00:00+00:00")
        for bad in [
            [],
            [valid, valid],
            [dict(valid, track="workspace")],
            [dict(valid, status="infra")],
            [dict(valid, failure=1)],
            [dict(valid, rep=3)],
        ]:
            with self.assertRaises(ValueError):
                forecast.check_outcomes(m, bad)
        with self.assertRaises(ValueError):
            forecast.check_outcomes(m, [valid], after=valid["started"])
        reg = self.base / "registration.json"
        record = dict(
            matrix=campaign.sha(m), code=forecast.fingerprint(), rule=forecast.RULE, predictions=[{}]
        )
        reg.write_text(json.dumps(dict(record=record, sha256=campaign.sha(record))))
        self.assertEqual(forecast.verify(reg, m), record)
        with self.assertRaises(ValueError):
            forecast.verify(reg, dict(entries=[]))
        reg.write_text(reg.read_text().replace('"predictions": [{}]', '"predictions": []'))
        with self.assertRaises(ValueError):
            forecast.verify(reg, m)

    def observations(self):
        return [
            dict(
                {k: 0 for k in prepare_cases.FEATURES},
                system=s,
                workflow=t,
                family=t,
                case=t + str(i),
                parent=t + str(i),
                rep=rep,
                split="training" if i < 8 else "validation",
                failure=i % 2,
                exceptions=20 * (i % 2),
            )
            for s in ["x", "y"]
            for t in ["a", "b", "c", "d", "e"]
            for i in range(12)
            for rep in [1, 2]
        ]

    def test_prediction_controls(self):
        rows = self.observations()
        train = [r for r in rows if r["split"] == "training"]
        test = [r for r in rows if r["split"] == "validation"]
        ps = forecast.fit(train, test)
        self.assertEqual(ps, forecast.fit(train, [dict(x, failure=1 - x["failure"]) for x in test]))
        best, loss = forecast.choose(rows)
        self.assertLess(loss["model"], loss[best])
        rule = dict(forecast.RULE, draws=500)
        report = forecast.summary(test, ps, best, rule)
        self.assertTrue(report["meets_target"])
        flat = [dict.fromkeys(forecast.METHODS, 0.5) for _ in ps]
        null = forecast.summary(test, flat, best, rule)
        self.assertFalse(null["meets_target"])
        self.assertEqual(null["permutation_p"], 1.0)
        self.assertEqual(null["skill"], 0.0)
        self.assertEqual(diagnostics.power(rows, draws=10)["families"], 5)
        rows[-1]["parent"] = rows[0]["parent"]
        with self.assertRaises(ValueError):
            forecast.choose(rows)

    def test_blind_review_and_stress_pairs(self):
        sample = diagnostics.select_review(self.observations(), 1)
        labels = [
            dict(review_id=r["review_id"], human_verdict="fail" if r["verdict"] else "pass") for r in sample
        ]
        self.assertEqual(diagnostics.adjudicated(sample, labels)["false_accept_rate"], 0)
        base = dict(case="c1", parent="c1", system="s", workflow="t", rep=1, failure=0)
        variant = dict(base, case="v1", failure=1)
        meta = {"v1": dict(parent="c1", kind="difficulty", setting="{}", pair="same draw")}
        self.assertEqual(diagnostics.paired([base, variant], meta)[0]["change"], 1)
        with self.assertRaises(ValueError):
            diagnostics.paired([variant], meta)
        meta["v1"]["pair"] = "different draw"
        with self.assertRaises(ValueError):
            diagnostics.paired([base, variant], meta)
