"""Offline review of the original receipts. Write separately from the benchmark's authoritative grades."""

import hashlib
import json
import tempfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

import open_check
from audit_rules import RULES, review_output
from bank import HERE, digest, pilot, require
from campaign import read_records, replay, sha
from forecast import key, outcomes
from prepare_cases import PLAN


def submission(row, client, receipts):
    """Read only the declared text outputs or files of the corresponding workspace attempt."""
    if client:
        receipt, answer = client.read_attempt(receipts, row["system"], row["job"])
        require(receipt["prompt_sha256"] == row["prompt_sha256"], "Receipt changed")
        names = PLAN["tasks"][row["workflow"]]["outputs"]
        if receipt["finish"] != "stop":
            return {}
        parts = pilot._split(names, answer)
        return dict(zip(names, parts, strict=True)) if parts is not None else {}
    import run

    ws = receipts / f"{row['case']}__{row['system']}__r{row['rep']}" / "ws"
    declared = PLAN["tasks"].get(row["workflow"], {}).get("outputs", [])
    return {
        p.name: p.read_bytes()
        for p in run.checked_files(ws)
        if p.parent == ws and (p.name in declared or p.suffix == ".xlsx") and p.stat().st_size <= 16 * 1024**2
    }


def review(row, workspace, files, runner, limits, trace=None):
    report = review_output(row["workflow"], workspace, files, runner, limits.get(row["workflow"]))
    report["action_audit"] = None
    if trace is not None:
        require(trace["attempt_sha256"] == sha(row), "Wrong trace binding")
        report["action_audit"] = open_check.actions(runner, trace)
    return dict(
        attempt=row,
        output_hashes={name: hashlib.sha256(body).hexdigest() for name, body in files.items()},
        review=report,
    )


def run_audit(a, matrix, selected, client, receipts):
    require(a.stage != "stress", "Changed policies require separate stress rules")
    runner = open_check.local_runner()
    require(not a.traces or a.traces.is_dir(), "Missing action trace directory")
    limits = {}
    if a.thresholds:
        limits = {k: Decimal(str(v)) for k, v in json.loads(a.thresholds.read_text()).items()}
        require(
            all(k in RULES and v.is_finite() and v > 0 for k, v in limits.items()), "Invalid USD threshold"
        )
    results = outcomes(a.study, matrix)
    frozen = {key(r): r for r in results}
    directory = a.study / "audit"
    require(not directory.exists(), "An independent review already exists")
    with tempfile.TemporaryDirectory(dir=a.study) as tmp:
        staging = Path(tmp) / "audit"
        staging.mkdir(mode=0o700)
        write_review(a, matrix, selected, client, receipts, runner, limits, frozen, staging)
        staging.rename(directory)


def write_review(a, matrix, selected, client, receipts, runner, limits, frozen, directory):
    counts = Counter()
    cells = Counter()
    with (directory / "findings.jsonl").open("x") as f:
        for row in replay(matrix["entries"], selected, client, receipts):
            require(frozen[key(row)] == row, "Replay does not match original outcome")
            d = selected[row["case"]][0]
            files = submission(row, client, receipts) if row["workflow"] in RULES else {}
            trace = None
            if a.traces:
                path = a.traces / (sha(row) + ".json")
                if path.exists():
                    trace = json.loads(path.read_text())
            result = review(row, d / "workspace", files, runner, limits, trace)
            status = result["review"]["status"]
            counts[status] += 1
            cells[row["status"] + "/" + status] += 1
            f.write(json.dumps(result, sort_keys=True, allow_nan=False) + "\n")
    report = dict(
        open_auditor=open_check.REVISION,
        matrix=sha(matrix),
        receipts=digest(a.study / "outcomes.jsonl"),
        findings=digest(directory / "findings.jsonl"),
        code={
            name: digest(HERE / name)
            for name in ("audit_rules.py", "audit_review.py", "open_check.py", "recompute.py")
        },
        review=counts,
        grade_by_review=cells,
    )
    (directory / "summary.json").write_text(json.dumps(report, indent=2))
    print("Independent review", dict(counts))


def adjudicate(study, matrix, sample, labels):
    """Weighted miss and false alarm rates on independently labeled attempts in supported workflows."""
    folder = study / "audit"
    report = json.loads((folder / "summary.json").read_text())
    require(
        report["matrix"] == sha(matrix)
        and report["receipts"] == digest(study / "outcomes.jsonl")
        and report["findings"] == digest(folder / "findings.jsonl"),
        "Changed review",
    )
    findings = read_records(folder / "findings.jsonl")
    return reviewer_rates(findings, sample, labels)


def reviewer_rates(findings, sample, labels):
    indexed = {key(r["attempt"]): r for r in findings}
    truth = {r["review_id"]: r["human_verdict"] for r in labels}
    require(
        len(indexed) == len(findings)
        and len(truth) == len(labels) == len(sample)
        and set(truth) == {r["review_id"] for r in sample},
        "Incomplete review",
    )
    counts = Counter()
    for row in sample:
        record = indexed[row["case"], row["system"], int(row["rep"])]
        require(row["workflow"] == record["attempt"]["workflow"], "Workflow mismatch")
        if row["workflow"] not in RULES:
            continue
        status = record["review"]["status"]
        label = truth[row["review_id"]]
        require(
            label in ("pass", "fail", "ambiguous") and status in ("checked", "exception", "unresolved"),
            "Unknown review outcome",
        )
        counts[label, status] += float(row["weight"])

    def rate(label, status):
        total = sum(counts[label, s] for s in ("checked", "exception", "unresolved"))
        return counts[label, status] / total if total else None

    return dict(
        miss_if_unresolved_escalated=rate("fail", "checked"),
        flag_on_correct=rate("pass", "exception"),
        unresolved_given_error=rate("fail", "unresolved"),
        unresolved_given_correct=rate("pass", "unresolved"),
        weights={k + "/" + v: w for (k, v), w in counts.items()},
    )
