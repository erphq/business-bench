"""Plan, collect or replay a single protocol. Planning is always offline."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
from decimal import Decimal
from pathlib import Path

from bank import ROOT, digest, pilot, require, table, tree, write_csv
from prepare_cases import PLAN, prompt


def sha(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read_records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def routes(systems):
    # Make an isolated copy so panel selection cannot mutate the website study.
    spec = importlib.util.spec_from_file_location(
        "_forecast_transport", ROOT / "studies/text104/study_calls.py"
    )
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    require(
        systems and len(set(systems)) == len(systems) and set(systems) <= set(client.CELLS),
        "Invalid model selection",
    )
    client.CELLS = tuple(systems)
    return client


def check_cases(bank, stage, track):
    meta = {r["case"]: r for r in table(bank / "bank.csv")}
    rows = table(bank / "ready" / f"{stage}.csv")
    require(len(rows) == len(set(x["case"] for x in rows)), "Duplicate cases")
    canonical = {r["case"]: r for r in table(bank / "ready/cases.csv") if r["stage"] == stage}
    require(canonical and {r["case"]: r for r in rows} == canonical, "Stage manifest changed")
    selected = {}
    for r in rows:
        if track != "all-workspaces" and r["track"] != track:
            continue
        key = r["case"]
        require(
            re.fullmatch(r"[a-z0-9-]+", key) and key in meta and r["workflow"] == meta[key]["workflow"],
            "Invalid case",
        )
        d = bank / "cases" / key
        require(tree(d) == meta[key]["fixture_sha256"], "Changed case " + key)
        selected[key] = (d, r, meta[key])
    return selected


def jobs(bank, stage, track, systems, reps, development=None):
    require(
        reps >= 1
        and systems
        and len(set(systems)) == len(systems)
        and all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", s) for s in systems),
        "Invalid run settings",
    )
    if stage == "stress":
        require(development is not None, "Supply the development bank for paired controls")
        parents = check_cases(development, "pilot", "all-workspaces")
        variants = check_cases(bank, stage, "all-workspaces")
        eligible = {k: v for k, v in variants.items() if v[2]["pair"] != "different draw"}
        require(all(v[1]["parent"] in parents for v in eligible.values()), "Missing stress parent")
        # Keep all variants for each workflow on one protocol, including long inputs.
        workspace = {
            r["workflow"] for _, r, _ in (*parents.values(), *eligible.values()) if r["track"] == "workspace"
        }
        selected = {
            k: v
            for k, v in eligible.items()
            if track == "all-workspaces" or (v[1]["workflow"] in workspace) == (track == "workspace")
        }
        selected.update({v[1]["parent"]: parents[v[1]["parent"]] for v in list(selected.values())})
    else:
        selected = check_cases(bank, stage, track)
    require(selected, "No cases on this track")
    info = []
    prompts = {}
    for key, (d, r, m) in sorted(selected.items()):
        if track == "text":
            msg = prompt(d, r["workflow"])
            require(hashlib.sha256(msg.encode()).hexdigest() == r["prompt_sha256"], "Prompt drift " + key)
        for rep in range(1, reps + 1):
            job = f"{key}--r{rep}"
            if track == "text":
                prompts[job] = msg
            for system in systems:
                info.append(
                    dict(
                        case=key,
                        workflow=r["workflow"],
                        parent=r["parent"],
                        system=system,
                        rep=rep,
                        track=track,
                        stage=stage,
                        job=job,
                        fixture_sha256=m["fixture_sha256"],
                        prompt_sha256=r["prompt_sha256"] if track == "text" else "",
                    )
                )
    # Permute submission order independently of expected outcome or cost.
    order = lambda name: sha(["bb-forecast-order-v1", name])
    info.sort(key=lambda x: order([x["job"], x["system"]]))
    prompts = dict(sorted(prompts.items(), key=lambda kv: order(kv[0])))
    return info, selected, prompts


def grade_workspace(path, row, folder):
    name = f"{row['case']}__{row['system']}__r{row['rep']}"
    work = path / name
    receipt = json.loads((work / "result.json").read_text())
    require(
        (receipt["task"], receipt["harness"], receipt["run"]) == (row["case"], row["system"], row["rep"]),
        "Workspace receipt mismatch",
    )
    require(
        not receipt["grader_errors"] and (receipt["timed_out"] or receipt["exit_code"] == 0),
        "Infrastructure error, do not count as an agent failure",
    )
    import run

    run.checked_files(work / "ws")
    result = pilot.check_fixture(folder, work / "ws")
    return (
        ("timeout" if receipt["timed_out"] else result["status"]),
        receipt["started_utc"],
        receipt.get("cost_usd"),
    )


def replay(info, selected, client, receipts):
    for row in info:
        d, r, _ = selected[row["case"]]
        if client:
            receipt, answer = client.read_attempt(receipts, row["system"], row["job"])
            require(receipt["prompt_sha256"] == row["prompt_sha256"], "Wrong prompt receipt")
            status = pilot.assess(d, PLAN["tasks"][r["workflow"]]["outputs"], receipt["finish"], answer)[
                "status"
            ]
            started = receipt["started"]
            cost = receipt["reported_usd"]
        else:
            status, started, cost = grade_workspace(receipts, row, d)
        yield dict(**row, started=started, status=status, failure=int(status != "pass"), reported_usd=cost)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bank", type=Path)
    ap.add_argument("study", type=Path)
    ap.add_argument("stage", choices=("pilot", "expansion", "stress", "confirmation"))
    ap.add_argument("--track", choices=("text", "workspace", "all-workspaces"), required=True)
    ap.add_argument("--systems", required=True, help="Comma-separated route or harness identifiers")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--development", type=Path)
    ap.add_argument("--action", choices=("plan", "collect", "grade", "audit"), default="plan")
    ap.add_argument("--thresholds", type=Path, help="Optional workflow to USD review threshold JSON")
    ap.add_argument("--traces", type=Path, help="Optional trusted action log directory")
    ap.add_argument("--max-usd", type=Decimal)
    ap.add_argument("--execute", type=int)
    ap.add_argument("--registration", type=Path)
    ap.add_argument("--receipts", type=Path, help="Existing workspace runner results directory")
    a = ap.parse_args()
    require(__debug__, "Run without -O")
    os.umask(0o077)
    require(a.action == "audit" or not (a.thresholds or a.traces), "Audit options require --action audit")
    systems = a.systems.split(",")
    info, selected, prompts = jobs(a.bank, a.stage, a.track, systems, a.reps, a.development)
    client = routes(systems) if a.track == "text" else None
    config = (
        client._pinned_arms() if client else {s: digest(ROOT / "harnesses" / (s + ".sh")) for s in systems}
    )
    record = dict(
        version=1,
        track=a.track,
        stage=a.stage,
        systems=config,
        reps=a.reps,
        entries=info,
        grader=digest(ROOT / "bench/grade.py"),
        parser=digest(ROOT / "studies/reliability22/pilot.py"),
        bank=digest(a.bank / "bank.csv"),
        features=digest(a.bank / "ready/cases.csv"),
    )
    print(a.stage, a.track, len(selected), "cases", len(info), "attempts", "plan", sha(record))
    if a.action == "plan":
        a.study.mkdir(parents=True, exist_ok=False)
        (a.study / "matrix.json").write_text(json.dumps(record, indent=1) + "\n")
        write_csv(a.study / "jobs.csv", info)
        return
    require(record == json.loads((a.study / "matrix.json").read_text()), "Changed run plan")
    if a.stage == "confirmation":
        from forecast import verify

        require(a.registration is not None, "Register forecasts before confirmation")
        verify(a.registration, record)
    receipts = a.study / "private" if client else a.receipts
    if a.action == "audit":
        from audit_review import run_audit

        require(receipts is not None, "Supply the original workspace receipts")
        run_audit(a, record, selected, client, receipts)
    elif a.action == "collect":
        require(client is not None, "Use the isolated desk runner for workspace jobs")
        require(
            a.execute == len(info) and a.max_usd and a.max_usd.is_finite() and a.max_usd > 0,
            "Supply the exact run count and a positive USD ceiling",
        )
        require(os.environ.get("OPENROUTER_API_KEY"), "Missing OpenRouter key")
        client.run_study(prompts, receipts, a.max_usd, workers=6)
    else:
        require(receipts is not None, "Specify the workspace results directory")
        outcomes = list(replay(info, selected, client, receipts))
        with (a.study / "outcomes.jsonl").open("x") as f:
            for row in outcomes:
                f.write(json.dumps(row) + "\n")
        print(sum(x["failure"] for x in outcomes), "failures in", len(outcomes), "attempts")


if __name__ == "__main__":
    main()
