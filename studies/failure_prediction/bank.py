"""Build the independent development bank. No model calls or edits to published tasks."""

import argparse
import csv
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "studies/reliability22"), str(ROOT / "bench")]
import difficulty as difficulty
import renew as renew
import grade
import pilot
import recompute


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def files(folder):
    paths = sorted(folder.rglob("*"))
    require(not any(x.is_symlink() for x in paths), f"Link in {folder}")
    return [x for x in paths if x.is_file() and "__pycache__" not in x.parts]


def tree(folder):
    data = {p.relative_to(folder).as_posix(): digest(p) for p in files(folder)}
    require(data, f"Empty {folder}")
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def load(p):
    return yaml.load(p.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def save(p, spec):
    p.write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False, width=110))


def verify_source(source):
    for line in (HERE / "source.sha256").read_text().splitlines():
        expected, name = line.split()
        require(digest(source / name) == expected, f"Source hash mismatch for {name}")


def repair(d):
    path = d / "task.yaml"
    spec = load(path)
    t = spec["id"]
    if t == "expense-categorize":
        src = table(d / "workspace/transactions.csv")
        ref = table(d / "reference/categorized.csv")
        by_id = {r["txn_id"]: r for r in src}
        require(
            len(ref) == len(by_id) == len(src) == 120
            and all(by_id[r["txn_id"]] == {k: v for k, v in r.items() if k != "category"} for r in ref),
            "Reference changes source transactions",
        )
        check = next(c for c in spec["checks"] if c.get("columns") == ["category"])
        fixed = [x for x in check["must_match_keys"] if x in by_id]
        merchants = [
            r["txn_id"]
            for r in src
            if r["description"].startswith(("IKEA ", "CB2 STORE ", "THE HOME DEPOT "))
        ]
        keys = list(dict.fromkeys(fixed + merchants))
        require(len(keys) == 14 and len(merchants) == 3, "Ambiguous expense overrides")
        check["must_match_keys"] = keys
        if not any(c["name"] == "original transaction details" for c in spec["checks"]):
            spec["checks"].extend(
                [
                    dict(
                        type="csv_values_match",
                        name="original transaction details",
                        path="categorized.csv",
                        ref="categorized.csv",
                        key="txn_id",
                        columns=["txn_id", "date", "time", "description", "card_last4"],
                        normalize=[],
                    ),
                    dict(
                        type="csv_values_match",
                        name="original amount",
                        path="categorized.csv",
                        ref="categorized.csv",
                        key="txn_id",
                        columns=["amount"],
                        numeric=True,
                        tolerance=0,
                    ),
                ]
            )
            policy = d / "workspace/expense_policy.md"
            policy.write_text(
                policy.read_text().rstrip()
                + "\n- Treat IKEA, CB2 and Home Depot purchases as Office supplies or furniture.\n"
            )
        save(path, spec)
    if t == "mrr-report":
        (name,) = [c["name"] for c in spec["checks"] if c["name"].startswith("churned MRR in ")]
        spec["traps"] = [s.replace("worst month churned MRR", name) for s in spec["traps"]]
        save(path, spec)
    if t == "pay-stubs-extraction":
        notes = json.loads((d / "reference/notes.json").read_text())
        pdfs = list((d / "workspace").rglob("*.pdf"))
        require(
            len(pdfs) == len(notes["files"]) == len(set(notes["files"].values())) == 8
            and set(notes["files"].values()) == {x.name for x in pdfs}
            and len({digest(p) for p in pdfs}) == 8,
            "Missing or overwritten pay stub",
        )
        from pypdf import PdfReader

        for p in pdfs:
            require(len(PdfReader(p).pages) == 1, "Invalid stub page count")
        rows = table(d / "reference/pay_stubs.csv")
        require(len(rows) == len({r["stub_no"] for r in rows}) == 7, "Expected seven August stubs")
        for r in rows:
            deductions = sum(
                Decimal(r[k])
                for k in (
                    "federal_income_tax",
                    "social_security",
                    "medicare",
                    "state_income_tax",
                    "pretax_401k",
                    "pretax_health",
                    "roth_401k",
                )
            )
            require(
                r["pay_date"].startswith("2026-08-")
                and Decimal(r["gross_pay"]) - deductions == Decimal(r["net_pay"]),
                "Invalid net pay",
            )
    return spec


def mandatory(d, spec):
    for c in spec["checks"]:
        if c["type"] != "csv_values_match" or not c.get("must_match_keys"):
            continue
        ref = grade.read_table(str(d / "reference" / c["ref"]))
        keys = c["key"] if isinstance(c["key"], list) else [c["key"]]

        def norm(vals):
            return "|".join(str(v).strip().lower() for v in vals)

        existing = {norm(row) for row in zip(*(grade.col(ref, k) for k in keys))}
        wanted = {norm(k if isinstance(k, list) else str(k).split("|")) for k in c["must_match_keys"]}
        require(wanted <= existing, f"Missing mandatory reference keys {wanted - existing}")


def expense_controls(d, ws, spec):
    rows = table(d / "reference_solution/categorized.csv")

    def check(data, ok):
        write_csv(ws / "categorized.csv", data)
        pilot.check_fixture(d, ws, ok)

    check(rows[::-1], True)
    check([dict(r, amount="0.00") for r in rows], False)
    for k in ("txn_id", "time", "date", "description", "card_last4", "amount"):
        check([{**rows[0], k: "0"}, *rows[1:]], False)
    check([rows[0], rows[0], *rows[2:]], False)
    must = next(c["must_match_keys"] for c in spec["checks"] if c.get("must_match_keys"))
    for key in must:
        check([dict(r, category="INVALID") if r["txn_id"] == key else r for r in rows], False)
    return len(must) + 8


def controls(d, spec, other=None):
    mandatory(d, spec)
    pilot.check_fixture(d, d / "reference_solution", True)
    pilot.check_fixture(d, d / "workspace", False)
    if other:
        pilot.check_fixture(d, other / "reference_solution", False)
    mutants = 0
    with tempfile.TemporaryDirectory(prefix="bb-invalid-") as tmp:
        ws = Path(tmp)
        pilot.check_fixture(d, ws, False)
        if spec["id"] == "expense-categorize":
            mutants = expense_controls(d, ws, spec)
    return mutants


def inventory_collision(d):
    data = json.loads((d / "reference/notes.json").read_text())
    return data["a14_item"] in data["negative_stock"]


def rebuild_collision(d, seed):
    from variants import generator

    with tempfile.TemporaryDirectory(prefix="bb-inventory-") as tmp:
        other = Path(tmp) / "replacement"
        generator("inventory-count-reconcile", tmp).generate(str(other), seed=int(seed))
        require(not inventory_collision(other), "Inventory collision remains")
        for name in ("reference", "reference_solution", "workspace"):
            shutil.rmtree(d / name)
            shutil.copytree(other / name, d / name)
        shutil.copyfile(other / "task.yaml", d / "task.yaml")


def audit(args):
    base, r = args
    d = base / r["case"]
    t = r["workflow"]
    try:
        require(
            tree(d / "workspace") == r["input_sha256"]
            and tree(d / "reference_solution") == r["solution_sha256"],
            "Input or solution drift",
        )
        spec = repair(d)
        req = sha256(spec["ask"].strip().encode()).hexdigest()
        require(
            spec["id"] == t
            and req == r["request_sha256"] == sha256((d / "request.md").read_bytes().strip()).hexdigest(),
            "Request drift",
        )
        other = base / ("fresh-" + t + "-" + r["swapped_from"])
        require(other != d and other.is_dir(), "Missing swap control")
        mutants = controls(d, spec, other)
        n = 0
        if t in ("inventory-count-reconcile", "sales-tax-liability"):
            n, diff = recompute.compare(d, t)
            require(not diff, "Independent recomputation disagrees")
        return dict(
            case=r["case"],
            workflow=t,
            domain=r["domain"],
            seed=r["seed"],
            input_sha256=tree(d / "workspace"),
            request_sha256=req,
            solution_sha256=tree(d / "reference_solution"),
            fixture_sha256=tree(d),
            checks=sum(c.get("required", True) for c in spec["checks"]),
            mutations=mutants,
            independent_rows=n,
        )
    except Exception as e:
        return dict(case=r["case"], error=f"{type(e).__name__} {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    require(__debug__, "Run without -O")
    os.environ.update(OPENPYXL_LXML="False", PYTHONDONTWRITEBYTECODE="1")
    verify_source(a.source)
    rows = table(a.source / "fresh-manifest.csv")
    dest = a.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    base = dest / "cases"
    for name in ["Inputs.zip", "Answer-keys.zip"]:
        with ZipFile(a.source / name) as z:
            z.extractall(base)
    # Finish replacements before grading. A paired worker may read the adjacent seed's solution.
    for r in rows:
        d = base / r["case"]
        if r["workflow"] == "inventory-count-reconcile" and inventory_collision(d):
            require(
                tree(d / "workspace") == r["input_sha256"]
                and tree(d / "reference_solution") == r["solution_sha256"],
                "Source drift",
            )
            rebuild_collision(d, r["seed"])
            r["input_sha256"] = tree(d / "workspace")
            r["solution_sha256"] = tree(d / "reference_solution")
    rows.sort(
        key=lambda r: (
            r["workflow"] != "inventory-count-reconcile",
            r["workflow"] not in ["expense-categorize", "mrr-report", "pay-stubs-extraction"],
            r["seed"],
            r["workflow"],
        )
    )
    ok = []
    errors = []
    with ProcessPoolExecutor(a.workers) as pool, (dest / "audit.jsonl").open("x") as f:
        for row in pool.map(audit, ((base, r) for r in rows), chunksize=4):
            f.write(json.dumps(row) + "\n")
            f.flush()
            if "error" in row:
                errors.append(row)
                print(row, flush=True)
            else:
                ok.append(row)
    require(not errors, f"{len(errors)} controls failed, see audit.jsonl")
    for k in ("case", "input_sha256", "solution_sha256"):
        require(len({x[k] for x in ok}) == len(rows) == 5821, "Duplicate or incomplete " + k)
    write_csv(dest / "bank.csv", sorted(ok, key=lambda r: r["case"]))
    print("Verified", len(ok), "cases", sum(x["checks"] for x in ok), "required checks")


if __name__ == "__main__":
    main()
