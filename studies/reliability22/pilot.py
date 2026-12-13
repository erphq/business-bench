"""Offline, public-template controls for the 22-workflow overlap. No provider calls."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from pandas.errors import EmptyDataError, ParserError
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STUDY = ROOT / "studies/text104"
INDEX = ROOT / "site/public/case-index.csv"
LEDGER = ROOT / "site/src/data/study104.json"
sys.path[:0] = [str(STUDY), str(ROOT / "bench")]
import prepare
from grade import c_csv_columns, grade
from grade_study import _split
import validate_knobs
import validate_traps

# Specify a study snapshot. Adding a new leaderboard must not quietly change this cohort.
PINS = {
    INDEX: "ec4749b3e26f4b944e2ed7e7115584540b82ebf10df125bae681590697f0688b",
    STUDY / "plan.json": "d0efabfdf8ada9cf03e570b1fb5c5ee3a24b8898a9b999a7c72dadc386fd907c",
    STUDY / "names.json": "3c703731d8ef4c877e2969b88058a0c7fad3ff9962ad0a5fd022cb63478d5ec0",
    LEDGER: "026015d1db3bd7dcd35195d2eb099c128d1e21113c334d7f10e146bac38d5bc4",
}
REPEATS = 3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cohort(cases, plan, receipts):
    """Join by workflow ID only. An index row is never a runnable input."""
    grouped = defaultdict(list)
    ids = set()
    for row in cases:
        key = row["case_id"]
        require(row["split"] == "evaluation" and key and key not in ids, f"Invalid case {key}")
        ids.add(key)
        grouped[row["workflow"]].append(row)
    attempts = defaultdict(dict)
    for r in receipts:
        task, cell = r["task"], r["cell"]
        require(task in plan["tasks"] and cell in plan["cells"] and cell not in attempts[task],
                f"Unknown or duplicate December receipt: {task}/{cell}")
        require(r["prompt_sha256"] == plan["tasks"][task]["prompt_sha256"] and
                r["passed"] is (r["status"] == "pass"), f"Inconsistent receipt: {task}/{cell}")
        attempts[task][cell] = r["status"]
    require(len(ids) == 7978 and len(grouped) == 122, "Unexpected case library")
    selected = {}
    for task, spec in plan["tasks"].items():
        require(set(attempts[task]) == set(plan["cells"]), f"Incomplete December study: {task}")
        if task not in grouped:
            continue
        folder = str(prepare.DESK / task)
        traps = validate_traps.declares_traps(folder)
        knobs = validate_knobs.declares_knobs(folder)
        if not (traps or knobs):
            continue
        require(traps != knobs, f"Ambiguous controls for {task}")
        rows = grouped[task]
        require(len({r["domain"] for r in rows}) == 1, f"Conflicting domain: {task}")
        selected[task] = dict(task=task, domain=rows[0]["domain"], title=rows[0]["title"],
                              kind="pitfall" if traps else "difficulty", indexed_cases=len(rows),
                              december=attempts[task], outputs=spec["outputs"])
    require(len(selected) == 22 and sum(x["indexed_cases"] for x in selected.values()) == 1182,
            "The selected workflow set changed")
    return selected


def inputs():
    for path, expected in PINS.items():
        require(prepare.sha(path.read_bytes()) == expected, f"Study input changed: {path.name}")
    with INDEX.open(encoding="utf-8", newline="") as f:
        cases = list(csv.DictReader(f))
    plan = json.loads((STUDY / "plan.json").read_text(encoding="utf-8"))
    receipts = json.loads(LEDGER.read_text(encoding="utf-8"))
    selected = cohort(cases, plan, receipts)
    return selected, [r for r in cases if r["workflow"] in selected]


def fixtures(row, folder):
    """Reuse September validators and retain their generated fixtures only for this run."""
    task = row["task"]
    # Give each generator its own scratch copy. Some original checkers ignore
    # any absolute path containing /.codex, including a whole linked checkout.
    source = folder.resolve() / "source"
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(prepare.DESK.parent / "lib", source / "lib", ignore=ignore)
    task_path = shutil.copytree(prepare.DESK / task, source / "desk" / task, ignore=ignore)
    if row["kind"] == "pitfall":
        v = validate_traps.validate(str(task_path), keep=str(folder))
        require(v.get("ok"), f"{task}: {v['problems']}")
        base = folder / "canonical"
        for m in v["mutants"]:
            # A checker crash is not evidence of catching the intended error.
            check_fixture(base, folder / ("mutant-" + m["trap"]), False)
        row["negative_controls"] = len(v["mutants"])
        yield base, "baseline", {}, "Original input"
        switches = v["declared"]["switchable"]
        for variant in v["variants"]:
            off = variant["off"]
            single = len(off) == 1
            name = off[0] if single else "ALL"
            text = switches[name] if single else "Remove all switchable pitfalls together."
            yield folder / ("variant-" + name), "off:" + name, {"off": variant["effective_off"]}, text
    else:
        v = validate_knobs.validate(str(task_path), [None], naive=False, keep=str(folder))
        require(v["ok"], f"{task}: {v['problems']}")
        row["negative_controls"] = 0
        yield folder / "default__base", "baseline", {}, "Original input"
        changes = {k["name"]: k["changes"] for k in v["declared"]["knobs"]}
        for s in v["settings"]:
            require(s["reference"] == "VERIFIED", f"Unverified setting for {task}")
            label = s["setting"]
            path = "default__" + label.replace("=", "-").replace(".", "_")
            text = changes.get(label.split("=")[0], "Combine the highest setting of every control.")
            yield folder / path, label, s["knobs"], text


def check_fixture(folder, workspace, expected=None):
    result = grade(str(folder), str(workspace))
    require(not result["grader_errors"], f"Grader error in {folder.name}: {result['grader_errors']}")
    required = [c for c in result["checks"] if c["required"]]
    require(required and (expected is None or result["passed"] is expected),
            f"Unexpected verdict: {folder} / {workspace.name}")
    return dict(status="pass" if result["passed"] else "fail",
                failed_checks=[c["name"] for c in required if not c["passed"]])


def prompt_for(folder, row):
    workspace = folder / "workspace"
    task = yaml.safe_load((folder / "task.yaml").read_text(encoding="utf-8"))
    require(task["id"] == row["task"] and not task.get("followup"), "Wrong generated task")
    files = sorted(p for p in workspace.rglob("*") if p.is_file())
    require(files and all(not p.is_symlink() and p.resolve().is_relative_to(workspace.resolve())
                          for p in files), "Invalid generated workspace")
    inputs = [{"filename": p.relative_to(workspace).as_posix(), "contents": prepare.render_input(p)}
              for p in files]
    return prepare.request_text(task["ask"], row["outputs"], inputs)


def invalid_headers(folder, workspace):
    """Handle bad CSV replies before a dependent lookup can raise a grader error."""
    checks = yaml.safe_load((folder / "task.yaml").read_text(encoding="utf-8"))["checks"]
    required = [c for c in checks if c.get("required", True)]
    headers = [c for c in required if c["type"] == "csv_columns"]
    declared = {c["path"] for c in headers}
    # The second credit-note file has required lookups without a csv_columns check.
    for c in required:
        if c.get("path") in declared:
            continue
        if c["type"] == "csv_set_equal":
            headers.append(dict(c, columns=[c["column"]]))
        elif c["type"] == "csv_values_match":
            keys = c["key"] if isinstance(c["key"], list) else [c["key"]]
            headers.append(dict(c, columns=keys + c["columns"]))
    failed = []
    for spec in headers:
        try:
            valid, _ = c_csv_columns(str(workspace), None, spec)
        except (EmptyDataError, ParserError):
            valid = False
        if not valid:
            failed.append(spec["name"])
    return failed


def assess(folder, names, finish, answer):
    """Use December file framing, but the generated fixture's own reference and checks."""
    require(finish in ("stop", "length"), "Unexpected finish reason")
    if finish == "length":
        return dict(status="cutoff", failed_checks=[])
    parts = _split(names, answer)
    if parts is None:
        return dict(status="format", failed_checks=[])
    with tempfile.TemporaryDirectory(prefix="bb22-answer-") as tmp:
        workspace = Path(tmp) / "workspace"
        shutil.copytree(folder / "workspace", workspace)
        for name, content in zip(names, parts, strict=True):
            require(Path(name).name == name, "Only approved output basenames are supported")
            with (workspace / name).open("xb") as f:
                f.write(content)
        if any(name.endswith(".csv") for name in names):
            failed = invalid_headers(folder, workspace)
            if failed:
                return dict(status="format", failed_checks=failed)
        return check_fixture(folder, workspace)


def reference_answer(folder, names):
    require(set(names) == {p.name for p in (folder / "reference_solution").iterdir()},
            f"Unexpected reference output in {folder}")
    return b"\n".join((prepare.marker(n).encode() + b"\n" if len(names) > 1 else b"") +
                       (folder / "reference_solution" / n).read_bytes() for n in names)


def baseline_still_works(folder, row, baseline, reference):
    """Check whether a system could reuse the exact original answer for this condition."""
    same = reference == baseline
    require(row["kind"] != "pitfall" or same, f"Pitfall changed the answer: {folder}")
    if not same:
        # The reference for this condition has already passed. A stale answer
        # must fail a business check, independently of file framing.
        verdict = assess(folder, row["outputs"], "stop", baseline)
        require(verdict["status"] == "fail" and verdict["failed_checks"],
                f"Review original answer on changed inputs: {folder}")
    return same


def prepare_run(rows, temp):
    originals, _ = prepare.prepared()
    prompts, locations = {}, {}
    for task, row in rows.items():
        print(f"Checking {task}", flush=True)
        row["conditions"] = []
        baseline = None
        for folder, label, change, detail in fixtures(row, temp / task):
            text = prompt_for(folder, row)
            key = prepare.sha(text.encode())
            if label == "baseline":
                require(text == originals[task], f"December prompt changed: {task}")
            require(key not in prompts, f"Repeated prompt after text conversion: {task}/{label}")
            check_fixture(folder, folder / "workspace", False)
            ref = reference_answer(folder, row["outputs"])
            verdict = assess(folder, row["outputs"], "stop", ref)
            require(verdict["status"] == "pass", f"Reference failed: {task}/{label} {verdict}")
            if label == "baseline":
                baseline = ref
            require(baseline is not None, f"Missing original answer: {task}")
            same = baseline_still_works(folder, row, baseline, ref)
            prompts[key] = text
            locations[key] = folder
            # A knob can move the answer. Bind each prompt to its own truth and checker.
            files = {k: v for k, v in validate_knobs.tree_digest(str(folder)).items()
                     if k.startswith("reference/") or k == "task.yaml" or k.endswith(".py")}
            truth = prepare.sha(json.dumps(files, sort_keys=True).encode())
            row["conditions"].append(dict(label=label, change=change, detail=detail,
                                          original_answer_passes=same,
                                          prompt_sha256=key, checks_sha256=truth))
    require(len(prompts) == 150, "Unexpected number of unique conditions")
    return prompts, locations


def read_replies(path, prompts):
    records = {}
    system = None
    with path.open(encoding="utf-8") as f:
        for line, raw in enumerate(f, 1):
            r = json.loads(raw)
            key, rep = r["prompt_sha256"], r["repeat"]
            require(key in prompts and type(rep) is int and 1 <= rep <= REPEATS
                    and (key, rep) not in records, f"Unknown or duplicate observation at line {line}")
            require(isinstance(r["system"], str) and r["system"].strip() and
                    (system is None or r["system"] == system), f"Invalid or mixed system at line {line}")
            require(r["finish"] in ("stop", "length") and isinstance(r["answer"], str),
                    f"Invalid reply at line {line}")
            system = r["system"]
            records[key, rep] = r
    require(len(records) == len(prompts) * REPEATS, "Incomplete response matrix")
    return system, records


def summarize(original, changed):
    """One fixed input per condition. Repeat counts do not measure generalization."""
    a = [r["status"] == "pass" for r in original]
    b = [r["status"] == "pass" for r in changed]
    require(len(a) == len(b) == REPEATS, "Repeat count mismatch")
    return dict(passes=sum(b), passed_every_time=all(b), difference_in_passes=sum(b)-sum(a))


def score(path, rows, prompts, locations):
    system, replies = read_replies(path, prompts)
    cells = []
    for task, row in rows.items():
        require(row["conditions"][0]["label"] == "baseline", f"No baseline: {task}")
        for condition in row["conditions"]:
            key = condition["prompt_sha256"]
            outcomes = []
            for rep in range(1, REPEATS + 1):
                reply = replies[key, rep]
                data = reply["answer"].encode()
                result = assess(locations[key], row["outputs"], reply["finish"], data)
                outcomes.append(dict(repeat=rep, response_sha256=prepare.sha(data), **result))
            if condition["label"] == "baseline":
                baseline = outcomes
            cells.append(dict(task=task, condition=condition["label"], prompt_sha256=key,
                              outcomes=outcomes, **summarize(baseline, outcomes)))
    return dict(system=system, repeats=REPEATS, results=cells)


def write_csv(dest, rows):
    with dest.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build(out, replies=None):
    require(not out.exists(), "Use a fresh output directory")
    if out.resolve().is_relative_to(ROOT):
        require(out.resolve().is_relative_to(ROOT / "tmp"), "Write under tmp/ or outside the repository")
    rows, matched = inputs()
    with tempfile.TemporaryDirectory(prefix="bb22-") as tmp:
        prompts, locations = prepare_run(rows, Path(tmp))
        report = dict(study="reliability22-v1", source="88907bc", repeats=REPEATS,
                      model_names=json.loads((STUDY / "names.json").read_text(encoding="utf-8")),
                      grader_sha256=prepare.sha((ROOT / "bench/grade.py").read_bytes()),
                      workflows=list(rows.values()))
        payload = json.dumps(report, ensure_ascii=False, sort_keys=True)
        plan_hash = prepare.sha((payload + "\n").encode())
        require((HERE / "plan.sha256").read_text().strip() == plan_hash,
                f"Review the changed study plan before running: {plan_hash}")
        results = score(replies, rows, prompts, locations) if replies else None
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as staging:
        root = Path(staging)
        (root / "plan.json").write_text(payload + "\n", encoding="utf-8")
        write_csv(root / "case-links.csv", matched)
        with (root / "prompts.jsonl").open("x", encoding="utf-8") as stream:
            for key, text in sorted(prompts.items()):
                stream.write(json.dumps(dict(prompt_sha256=key, prompt=text), ensure_ascii=False) + "\n")
        if results:
            results["plan_sha256"] = plan_hash
            (root / "scores.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        template = (HERE / "report.html").read_text(encoding="utf-8")
        (root / "index.html").write_text(template.replace("%%PLAN%%", payload.replace("<", r"\u003c")),
                                        encoding="utf-8")
        root.rename(out)
    print(f"{len(rows)} workflows, {len(matched)} linked IDs, {len(prompts)} prompts. Saved to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New directory for offline artifacts")
    parser.add_argument("--replies", type=Path, help="Optional complete JSONL from one system")
    args = parser.parse_args()
    os.environ["OPENPYXL_LXML"] = "False"  # Match the September generator's workbook serializer.
    build(args.out, args.replies)
