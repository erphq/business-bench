"""Replay only rehearsal receipts. Missing attempts, transport failures and grade errors never count as wrong answers."""

import argparse
import csv
import io
import json
import os
import shutil
import tempfile
from collections import Counter
from pathlib import Path

import audit_review
import open_check
import rehearsal_lm
import rehearse
import run
from audit_rules import RULES, review_output
from bank import digest, grade, pilot, require, tree, write_csv
from prepare_cases import PLAN

TEXT = tuple(rehearsal_lm.MODELS)


def read_message(r, name, path):
    p = json.loads(path.read_text())
    cfg = p["config"]
    require(p["case"] == r["case"] and p["prompt_sha256"] == r["prompt_sha256"], "Wrong prompt")
    require(cfg == rehearsal_lm.config(name), "Changed model or settings")
    meta = json.loads((path.parent / "model.meta").read_text())
    require(meta["key"] == rehearsal_lm.MODELS[name], "Wrong model")
    (window,) = [i["config"]["context_length"] for i in meta["loaded_instances"] if i["id"] == name]
    input_tokens = json.loads((path.parent / "inputs.tokens").read_text())[r["case"]]
    if input_tokens >= window:
        return p, "context", b""
    require(not p.get("context_exceeded"), "Input fits the context window")
    res = p["response"]
    require(res["model_instance_id"] == name, "Wrong LM Studio response")
    stats = res["stats"]
    require(
        0 <= stats["total_output_tokens"] <= cfg["max_output_tokens"]
        and stats.get("reasoning_output_tokens", 0) == 0,
        "Invalid token counts",
    )
    if stats["input_tokens"] < input_tokens or stats["input_tokens"] + stats["total_output_tokens"] > window:
        return p, "context", b""
    # LM Studio REST does not report finish_reason. Count exact cap hits conservatively.
    finish = "length" if stats["total_output_tokens"] == cfg["max_output_tokens"] else "stop"
    messages = res["output"]
    require(all(m["type"] == "message" for m in messages), "Unexpected tool or reasoning output")
    return p, finish, "".join(m["content"] for m in messages).encode("utf-8")


def ragged_csv(blob):
    """Zero-based column order is immaterial. A quoted comma stays inside its field."""
    rows = csv.reader(io.StringIO(blob.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    return bool(header) and any(row and len(row) != len(header) for row in rows)


def text_grade(case, names, finish, answer):
    if finish == "context":
        return dict(status="context", failed_checks=[])
    try:
        return pilot.assess(case, names, finish, answer)
    except ValueError as exc:
        # On a parser crash recheck the identical bytes independently. Never repair a submission.
        if not str(exc).startswith("Grader error in ") or len(names) != 1 or not names[0].endswith(".csv"):
            raise
        if Path(names[0]).name != names[0] or not ragged_csv(answer):
            raise
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            shutil.copytree(case / "workspace", ws)
            with (ws / names[0]).open("xb") as f:
                f.write(answer)
            raw = grade.grade(str(case), str(ws))
        errors = [c for c in raw["checks"] if c["name"] in raw["grader_errors"]]
        failed = [c["name"] for c in raw["checks"] if c["required"] and not c["passed"] and c not in errors]
        if (
            not errors
            or not failed
            or not all(c["detail"].startswith("grader error: ParserError:") for c in errors)
        ):
            raise
        return dict(
            status="format",
            failed_checks=["inconsistent CSV field count", *failed],
            grader_error=" | ".join(c["name"] + " / " + c["detail"] for c in errors),
        )


def grade_one(bank, receipts, row, name, runner):
    k = row["case"]
    w = row["workflow"]
    case = bank / "cases" / k
    if row["track"] == "text":
        path = receipts / name / (k + ".json")
        if not path.exists():
            return None
        p, finish, answer = read_message(row, name, path)
        names = PLAN["tasks"][w]["outputs"]
        verdict = text_grade(case, names, finish, answer)
        parts = pilot._split(names, answer) if finish == "stop" else None
        files = {} if not parts else dict(zip(names, parts, strict=True))
        model = name
        tokens = p.get("response", {}).get("stats", {}).get("total_output_tokens")
        start = p["start"]
    else:
        folder = receipts / "receipts" / (k + "__" + name + "__r1")
        path = folder / "result.json"
        if not path.exists():
            return None
        p = json.loads(path.read_text())
        require(
            (p["task"], p["workflow"], p["harness"], p["run"]) == (k, w, name, 1) and not p["grader_errors"],
            "Mismatched receipt",
        )
        require(
            p["fixture"] == tree(case) and (p["timed_out"] or p["exit_code"] == 0),
            "Invalid workspace attempt",
        )
        run.checked_files(folder / "ws")
        require(tree(folder / "ws") == p["artifacts"], "Changed artifacts")
        if p["timed_out"]:
            verdict = dict(status="timeout", failed_checks=[])
        else:
            run.checked_files(folder / "out")
            record = rehearse.validate(name, folder / "out")
            require(all(p.get(f) == v for f, v in record.items()), "Agent receipt mismatch")
            verdict = pilot.check_fixture(case, folder / "ws")
        files = (
            audit_review.submission(dict(case=k, system=name, rep=1, workflow=w), None, receipts / "receipts")
            if w in RULES
            else {}
        )
        model = ",".join(p.get("models", [])) or p["config"]["model"]
        tokens = (p.get("usage") or {}).get("output_tokens")
        start = p["started_utc"]
    audit = None
    if runner and w in RULES:
        audit = review_output(w, case / "workspace", files, runner)
    result = dict(
        track=row["track"],
        system=name,
        model=model,
        case=k,
        workflow=w,
        status=verdict["status"],
        failed_checks=" | ".join(verdict["failed_checks"]),
        original_grader_error=verdict.get("grader_error", ""),
        started=start,
        wall_s=p["wall_s"],
        output_tokens=tokens,
        audit=audit["status"] if audit else "outside scope" if w not in RULES else "not run",
        sha256=digest(path),
    )
    return result, audit


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("receipts", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--audit", action="store_true")
    ap.add_argument("--partial", action="store_true", help="Report progress without a completeness claim")
    args = ap.parse_args()
    os.umask(0o077)
    rows = rehearse.verify(args.root)
    runner = open_check.local_runner() if args.audit else None
    records = []
    audits = []
    errors = []
    for row in rows:
        for name in TEXT if row["track"] == "text" else rehearse.ADAPTERS:
            try:
                graded = grade_one(args.root, args.receipts, row, name, runner)
            except Exception as e:
                if not args.partial:
                    raise
                errors.append(dict(case=row["case"], system=name, error=str(e)))
                continue
            if not graded:
                continue
            result, review = graded
            records.append(result)
            if review is not None:
                audits.append(dict(result=result, review=review))
    require(args.partial or len(records) == len(rows) * 2, "Some attempts are missing")
    args.dest.mkdir(mode=0o700, parents=True)
    if records:
        write_csv(args.dest / "grades.csv", records)
    with (args.dest / "findings.jsonl").open("x") as out:
        for item in audits:
            out.write(json.dumps(item, allow_nan=False) + "\n")
    report = dict(
        graded=len(records),
        planned=len(rows) * 2,
        errors=errors,
        audit_commit=open_check.REVISION if args.audit else None,
        counts={
            n: Counter(r["status"] for r in records if r["system"] == n) for n in (*TEXT, *rehearse.ADAPTERS)
        },
    )
    (args.dest / "progress.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report)[:900])


if __name__ == "__main__":
    main()
