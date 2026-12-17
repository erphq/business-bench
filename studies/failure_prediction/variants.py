"""Reproduce excluded draws, generate matched stress tests and draw future independent cases."""

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bank import (
    HERE,
    ROOT,
    controls,
    digest,
    pilot,
    renew,
    repair,
    require,
    table,
    tree,
    verify_source,
    write_csv,
)

# Change only scratch copies. Preserve all originally accepted default draws.
CHANGES = {
    "inventory-count-reconcile": [
        (
            "    for it, q in zip(neg, (-4, -18)):",
            """    for j,it in enumerate(neg):
        if 'A14' in it['bins']:
            neg[j] = next(i for i in items if len(i['bins']) == 1 and 'A14' not in i['bins'] and i not in neg)
    for it, q in zip(neg, (-4, -18)):""",
        )
    ],
    "pay-stubs-extraction": [("PayCrest_{e['name'][1]}_", "PayCrest_{e['id']}_{e['name'][1]}_")],
    "lockbox-apply": [
        (
            "n = inv_nums[k]; k += 1",
            """if k == len(inv_nums):
                spare = sorted(set(range(48100,48990)) - set(inv_nums))
                inv_nums.extend(r.sample(spare, len(CUSTOMERS)*5 - k))
            n = inv_nums[k]; k += 1""",
        )
    ],
    "commission-clawbacks": [
        ('if not knobs.canonical and len({rf["tag"]', 'if len({rf["tag"]'),
        ("range(400 if knobs.canonical else 20000)", "range(20000)"),
        # The old 1000-wide seed windows overlapped on long rejection searches.
        (
            "a.seed * 1000 + attempt",
            "(a.seed * 1000 + attempt if attempt < 1000 else 10**12 + a.seed * 20000 + attempt)",
        ),
    ],
}


def generator(t, tmp):
    tasks = ROOT / "tasks/desk"
    if t in CHANGES:
        temp = Path(tmp) / "src/tasks"
        dest = temp / "desk" / t
        shutil.copytree(tasks / t, dest)
        (temp / "lib").symlink_to(ROOT / "tasks/lib", target_is_directory=True)
        source = dest / "gen.py"
        code = source.read_text()
        for old, new in CHANGES[t]:
            require(
                code.count(old) == (3 if old == "a.seed * 1000 + attempt" else 1),
                f"Generator changed for {t}",
            )
            code = code.replace(old, new)
        source.write_text(code)
        tasks = temp / "desk"
    return renew.Generator(t, tasks_dir=str(tasks), scratch=tmp)


def settings(g):
    if g.decl:
        switches = sorted(g.decl["switchable"])
        seen = set()
        for group in [[x] for x in switches] + [switches]:
            effective = tuple(sorted(renew.env.closure(group, g.decl.get("requires", {}))))
            if effective not in seen:
                seen.add(effective)
                yield {"off": group}
    elif g.knob_decl:
        for knobs in g.knob_grid("single+max")[1:]:
            yield {"knobs": knobs}


def pilot_rank(row):
    import hashlib

    return hashlib.sha256(("bb-forecast-pilot-1/" + row["case"]).encode()).digest()


def same_values(a, b):
    """A seeded 'mistake' can yield the same output. Never count that as a detection."""
    from openpyxl import load_workbook

    def values(path):
        book = load_workbook(path, data_only=True)
        cells = {
            (sheet.title, c.coordinate): c.value
            for sheet in book
            for row in sheet
            for c in row
            if c.value is not None
        }
        book.close()
        return cells

    def paths(folder):
        return {f.relative_to(folder) for f in folder.rglob("*") if f.is_file()}

    return paths(a) == paths(b) and all(
        digest(a / p) == digest(b / p) or p.suffix == ".xlsx" and values(a / p) == values(b / p)
        for p in paths(a)
    )


def mutations(g, base, seed, tmp):
    for trap in g.decl.get("mutants", []):
        dest = Path(tmp) / ("wrong-" + trap)
        g._run(g.gen, ["--seed", str(seed), "--mutant", trap, "--out", str(dest)], g.dir)
        verdict = pilot.check_fixture(base, dest)
        status = "rejected"
        if verdict["status"] == "pass":
            status = (
                "unchanged values"
                if same_values(base / "reference_solution", dest)
                else "accepted difference"
            )
        yield dict(trap=trap, status=status, failed_checks=verdict["failed_checks"])


def one(args):
    mode, root, dev, t, seed, parent = args
    records = []
    with tempfile.TemporaryDirectory(prefix="bb-study-") as tmp:
        g = generator(t, tmp)
        if mode == "stress":
            base = dev / "cases" / parent
            # Use the already audited development example, not another attempt at it.
            if g.decl:
                caught = list(mutations(g, base, seed, tmp))
                (root / "mutations" / parent).write_text(json.dumps(caught))
            variants = list(settings(g))
            base_draw = None
            if g.knob_decl:
                describe = subprocess.check_output(
                    [sys.executable, g.gen, "--seed", str(seed), "--describe"], cwd=g.dir
                )
                base_draw = json.loads(describe)["draw"]
        else:
            variants = [{}]
        for i, setting in enumerate(variants, 1):
            key = f"{mode}-{t}-{seed}-{i}"
            folder = root / "cases" / key
            g.generate(str(folder), seed=seed, **setting)
            spec = repair(folder)
            require(spec["id"] == t, "Wrong workflow")
            controls(folder, spec)
            (folder / "request.md").write_text(spec["ask"])
            kind = mode
            pair = ""
            answer = ""
            if mode == "stress":
                require(tree(folder / "workspace") != tree(base / "workspace"), "No input change in " + key)
                answer = pilot.check_fixture(folder, base / "reference_solution")["status"]
                if g.decl:
                    kind = "pitfall"
                    require(
                        tree(folder / "reference_solution") == tree(base / "reference_solution")
                        and answer == "pass",
                        "Pitfall moved the answer in " + key,
                    )
                    pair = "same solution"
                else:
                    kind = "difficulty"
                    pair = "same draw" if spec["variant"]["draw"] == base_draw else "different draw"
            records.append(
                dict(
                    case=key,
                    workflow=t,
                    seed=seed,
                    parent=parent,
                    kind=kind,
                    setting=json.dumps(setting, sort_keys=True),
                    pair=pair,
                    original_answer=answer,
                    input_sha256=tree(folder / "workspace"),
                    request_sha256=digest(folder / "request.md"),
                    solution_sha256=tree(folder / "reference_solution"),
                    fixture_sha256=tree(folder),
                )
            )
    return records


def work(job):
    try:
        return one(job)
    except (Exception, SystemExit) as e:
        return [dict(workflow=job[3], seed=job[4], error=str(e))]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=("repair", "stress", "fresh"))
    ap.add_argument("source", type=Path)
    ap.add_argument("dev", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--per-workflow", type=int, default=2)
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    require(__debug__ and a.per_workflow > 0, "Invalid generation settings")
    restored = a.mode == "fresh" and (a.source / "verified-bank.csv").is_file()
    if restored:
        pins = {
            n: h for h, n in (line.split() for line in (HERE / "release.sha256").read_text().splitlines())
        }
        require(
            digest(a.dev / "bank.csv") == pins["verified-bank.csv"]
            and digest(a.source / "workflow-coverage.csv") == pins["workflow-coverage.csv"],
            "Wrong development release",
        )
    else:
        verify_source(a.source)
    os.environ.update(OPENPYXL_LXML="False", PYTHONDONTWRITEBYTECODE="1")
    dest = a.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "cases").mkdir()
    (dest / "mutations").mkdir()
    originals = table(a.dev / "bank.csv") if restored else table(a.source / "fresh-manifest.csv")
    jobs = []
    if a.mode == "repair":
        for r in table(a.source / "rejected-draws.csv"):
            jobs.append((r["workflow"], int(r["seed"]), ""))
    else:
        if a.mode == "fresh":
            require(a.seed is not None, "Supply the independent sampling seed")
            rng = random.Random(a.seed)
        catalog = (
            [dict(id=r["workflow"], new_cases=r["cases"]) for r in table(a.source / "workflow-coverage.csv")]
            if restored
            else table(a.source / "workflows.csv")
        )
        for r in catalog:
            if not int(r["new_cases"] or 0):
                continue
            t = r["id"]
            if a.mode == "fresh":
                jobs.extend((t, s, "") for s in rng.sample(range(500000, 3700000), a.per_workflow))
            elif r["route"].startswith(("knobs", "switches")):
                candidates = sorted((row for row in originals if row["workflow"] == t), key=pilot_rank)
                jobs.extend((t, int(c["seed"]), c["case"]) for c in candidates[: a.per_workflow])
    out = []
    failures = []
    with ProcessPoolExecutor(a.workers) as pool, (dest / "audit.jsonl").open("x") as f:
        futures = [pool.submit(work, (a.mode, dest, a.dev.resolve(), *j)) for j in jobs]
        for future in futures:
            for row in future.result():
                f.write(json.dumps(row) + "\n")
                f.flush()
                if "error" in row:
                    failures.append(row)
                    print(row, flush=True)
                else:
                    out.append(row)
    require(not failures, f"{len(failures)} failed generations, see audit.jsonl")
    previous = table(a.dev / "bank.csv") if (a.dev / "bank.csv").exists() else originals
    original = {x["input_sha256"] for x in previous}
    new = {x["input_sha256"] for x in out}
    require(len(new) == len(out) and not (new & original), "Duplicate generated input")
    if a.mode == "fresh":
        require(
            not new.intersection((HERE / "rehearsal-inputs.sha256").read_text().splitlines()),
            "Keep the rehearsal inputs out of confirmation",
        )
    write_csv(dest / "bank.csv", out)
    print(len(out), "passed")


if __name__ == "__main__":
    main()
