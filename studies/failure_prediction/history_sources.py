"""Offline joins for the historical backtest. Keep archived grades out of feature extraction."""

import json
import tempfile
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np
from bank import (
    HERE,
    ROOT,
    difficulty,
    digest,
    files,
    load,
    pilot,
    require,
    table,
    tree,
)
from prepare_cases import features

DESK = ROOT / "tasks/desk"
FROZEN = ROOT / "scoring/frozen-v7/tasks/desk"
# Digest of sorted workspace and request hashes. Identical in 1680d45, 82ac114 and 88907bc.
INPUTS = "786042aab2fbcd3cbac86a70e6e1c599bfddf865d5c31841fd0968022ebbd2de"
DESK_RUNS = {
    "sep16": ("latest", "559ba499d014e1bbf7a17afa132b504cdb2fd2740e6a7f319fec29b40560a242", 2),
    "sep28": (
        "desk/complete-desk-comparison-2026-09-28",
        "76b6ecc00c541d0100f945899d9d768ff3c31a9b98eedb546f9d83ba1d0a7ebd",
        3,
    ),
}


def family(t):
    # Shared open_invoices.csv in the first pair, identical requests in the second.
    return {"payments-match-v2": "payments-match", "monthly-report-v9": "monthly-report"}.get(t, t)


def original_inputs():
    hashes, sources, visible, september = {}, {}, {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for path in sorted(DESK.glob("*/task.yaml")):
            t = path.parent.name
            ws = path.parent / "workspace"
            req = load(path)["ask"].strip()
            frozen = FROZEN / t / "task.yaml"
            require(req == load(frozen)["ask"].strip(), "Frozen request changed")
            hashes[t] = {"request": sha256(req.encode()).hexdigest(), "workspace": tree(ws)}
            sources[t] = {p.relative_to(ws).as_posix(): digest(p) for p in files(ws)}
            visible[t] = features(req, ws)
            # The original explanatory model also uses rubric and category metadata.
            d = Path(tmp) / t
            d.mkdir()
            (d / "workspace").symlink_to(ws, target_is_directory=True)
            (d / "task.yaml").symlink_to(frozen)
            september[t] = difficulty.task_features(str(d))
    require(
        sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest() == INPUTS, "Original inputs changed"
    )
    seen = {}
    for t, doc in hashes.items():
        for h in [doc["request"], *sources[t].values()]:
            require(seen.setdefault(h, family(t)) == family(t), "Related inputs cross families")
    return hashes, sources, visible, september


def validate_panel(rows, tasks, systems, reps):
    expected = {(t, s, k) for t in tasks for s in systems for k in range(1, reps + 1)}
    got = {(r["task"], r["system"], r["rep"]) for r in rows}
    require(got == expected and len(got) == len(rows), "Missing, unexpected or duplicate attempt")


def desk_row(r, sources):
    require(
        r["task"] in sources and all(r["artifact_hashes"].get(k) == h for k, h in sources[r["task"]].items()),
        "Workspace input mismatch",
    )
    require(
        r["grader_error_count"] == 0
        and r["scorer_manifest_sha256"] == pilot.prepare.SCORER_HASH
        and type(r["passed"]) is bool
        and (r["exit_code"] == 0 or r["timed_out"]),
        "Invalid desk grade",
    )
    return {
        "task": r["task"],
        "system": r["harness"],
        "rep": r["run"],
        "failure": int(not r["passed"]),
        "status": "pass" if r["passed"] else "fail",
        "timed_out": r["timed_out"],
    }


def desk(name, sources):
    folder, pin, n = DESK_RUNS[name]
    base = ROOT / "results" / folder
    ledger = base / "attempts.jsonl"
    meta = json.loads((base / "provenance.json").read_text())
    require(
        digest(ledger) == meta["ledger_sha256"] == pin and len(meta["included_arms"]) == n,
        "Desk campaign changed",
    )
    rows = [desk_row(json.loads(line), sources) for line in ledger.read_text().splitlines()]
    validate_panel(rows, sources, meta["included_arms"], 3)
    return rows


def text_rows(sources):
    require(digest(pilot.LEDGER) == pilot.PINS[pilot.LEDGER], "Website grades changed")
    require(digest(pilot.STUDY / "plan.json") == pilot.PINS[pilot.STUDY / "plan.json"], "Text plan changed")
    prompts, plan = pilot.prepare.prepared()
    rows = []
    for r in json.loads(pilot.LEDGER.read_text()):
        t = r["task"]
        require(
            sources[t] == plan["tasks"][t]["sources"]
            and r["prompt_sha256"] == sha256(prompts[t].encode()).hexdigest(),
            "Prompt mismatch",
        )
        require(
            r["status"] in ("fail", "pass", "format", "cutoff") and r["passed"] is (r["status"] == "pass"),
            "Invalid text grade",
        )
        rows.append(
            {"task": t, "system": r["cell"], "rep": 1, "failure": int(not r["passed"]), "status": r["status"]}
        )
    validate_panel(rows, prompts, plan["cells"], 1)
    return rows, plan["tasks"]


def fresh_overlap(package, hashes, prompts):
    # No grade is ever joined to a fresh case by task name.
    expected = {
        name: h for h, name in (line.split() for line in (HERE / "release.sha256").read_text().splitlines())
    }
    for name in ("verified-bank.csv", "features.csv"):
        require(digest(package / name) == expected[name], "Unverified development manifest")
    rows = table(package / "verified-bank.csv")
    texts = table(package / "features.csv")
    tasks = {r["workflow"] for r in rows}
    require(len(rows) == 5821 and len(tasks) == 99 and tasks <= hashes.keys(), "Wrong development bank")
    old_ws = {x["workspace"] for x in hashes.values()}
    old_text = {x["prompt_sha256"] for x in prompts.values()}
    return tasks, {
        "cases": len(rows),
        "desk_tasks": len(tasks),
        "text_tasks": len(tasks & prompts.keys()),
        "same_workspace": sum(r["input_sha256"] in old_ws for r in rows),
        "same_prompt": sum(r["prompt_sha256"] in old_text for r in texts),
    }


def prior_predictions():
    """Score the registered September probabilities from counts, without recreating missing variant bytes."""
    import envelope

    root = ROOT / "forecasts"
    folder = root / "2026-09-28-trap-envelope"
    registry = [json.loads(line) for line in (root / "registry.jsonl").read_text().splitlines()]
    out = []
    for path in sorted((folder / "scores").glob("*.json")):
        doc = json.loads((folder / path.name).read_text())
        score = json.loads(path.read_text())
        e = score["registry_entry"]
        require(
            e in registry
            and not score["synthetic"]
            and e["manifest_sha256"] == doc["manifest_sha256"]
            and e["predictions_sha256"]
            == envelope.content_sha(doc)
            == doc["sha256"]
            == score["predictions_sha256"]
            and envelope.parse_utc(e["created_utc"]) < envelope.parse_utc(score["first_attempt_utc"]),
            "Unverified forecast",
        )
        cells = {(c["system"], c["variant"]): c for c in doc["cells"]}
        start = len(out)
        for r in score["cells"]:
            s, v = r["system"], r["variant"]
            p = cells.pop((s, v))["p_mean"]
            require(p == r["p_pred"] and 0 <= r["passed"] <= r["n"] == 3, "Bad variant result")
            out.append(
                {
                    "task": doc["task"],
                    "variant": v,
                    "off": r["off"],
                    "attempts": r["n"],
                    "passed": r["passed"],
                    "predicted_pass": p,
                    "baseline_pass": doc["baseline_p"][s],
                }
            )
        require(not cells, "Missing variant")
        for name, key in [("predicted_pass", "brier"), ("baseline_pass", "brier_baseline")]:
            require(
                np.isclose(rate_error(out[start:], name), score[key], atol=1e-12, rtol=0), "Score changed"
            )
    require(len(out) == 33, "Changed registration")
    return out


def rate_error(cells, key):
    return sum(
        c["passed"] * (1 - c[key]) ** 2 + (c["attempts"] - c["passed"]) * c[key] ** 2 for c in cells
    ) / sum(c["attempts"] for c in cells)


def ancillary():
    """Verify eight-prompt panels separately. They do not add new tasks to the main study."""
    import export_direct_pilot as cli
    import export_direct_routes as api

    data = ROOT / "site/src/data"
    pilot_run = json.loads((data / "direct-pilot.json").read_text())
    cli.verify(pilot_run)
    totals = {"direct_pilot": len(pilot_run["attempts"])}
    for name, limit, expected in [("frontier", 8192, 23), ("extended", 32768, 7)]:
        files = sorted((data / name).glob("*.json"))
        require(len(files) == expected, "Missing route ledger")
        with patch.object(api.routes, "MAX_TOKENS", limit):
            for path in files:
                doc = json.loads(path.read_text())
                require(doc["cells"] == [path.stem], "Unexpected route")
                api.verify(doc)
        totals[name] = len(files) * len(api.pilot.TASKS)
    return totals
