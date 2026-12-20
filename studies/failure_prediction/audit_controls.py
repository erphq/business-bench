"""Offline positive, planted-error and missing-answer controls. No provider or agent execution."""

import argparse
import csv
import io
import json
import os
from collections import Counter
from decimal import Decimal
from pathlib import Path

import open_check
from audit_rules import RULES, review_output
from bank import require, table, tree, write_csv
from openpyxl import load_workbook

# One independently specified change per case. Only modify a private in-memory copy.
SHEETS = {
    "loan-schedule-check": ("Loan check", "D2"),
    "deferred-revenue-schedule": ("Contracts", "C2"),
    "prepaid-amortization": ("Schedule", "E2"),
    "bank-reconciliation": ("Reconciliation", "B3"),
    "inventory-valuation": ("Items", "D2"),
}
COLUMNS = {
    "sales-tax-liability": "tax_due",
    "payments-match": "amount_applied",
    "payments-match-v2": "amount_applied",
    "inventory-count-reconcile": "variance",
    "duplicate-invoice-finder": "amount",
    "month-end-accruals": "amount",
}


def corrupt(workflow, outputs):
    result = outputs.copy()
    if workflow in SHEETS:
        (name,) = result
        book = load_workbook(io.BytesIO(result[name]))
        title, coordinate = SHEETS[workflow]
        cell = book[title][coordinate]
        cell.value = cell.value + 100
        buf = io.BytesIO()
        book.save(buf)
        book.close()
        result[name] = buf.getvalue()
        return result
    name = "matches.csv" if workflow.startswith("payments-match") else next(iter(result))
    rows = list(csv.DictReader(io.StringIO(result[name].decode("utf-8-sig"))))
    if workflow == "payroll-journal-entry":
        for r in rows:
            if r["account_number"] in ("2110", "2120"):
                r["credit"] = str(Decimal(r["credit"]) + (100 if r["account_number"] == "2110" else -100))
    else:
        col = COLUMNS[workflow]
        rows[0][col] = "1.00" if workflow == "month-end-accruals" else str(Decimal(rows[0][col]) + 100)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    result[name] = buf.getvalue().encode()
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bank", type=Path)
    ap.add_argument("output", type=Path)
    a = ap.parse_args()
    os.umask(0o077)
    a.output.mkdir(parents=True)
    runner = open_check.local_runner()
    rows = []
    pairs = Counter()
    for r in table(a.bank / "bank.csv"):
        w = r["workflow"]
        if w not in RULES:
            continue
        d = a.bank / "cases" / r["case"]
        require(tree(d) == r["fixture_sha256"], "Changed fixture")
        outputs = {p.name: p.read_bytes() for p in (d / "reference_solution").iterdir()}
        clean, changed, missing = [
            review_output(w, d / "workspace", files, runner) for files in (outputs, corrupt(w, outputs), {})
        ]
        if flags := clean["source_flags"]:
            pairs.update(
                expected=flags["expected"],
                matched=flags["matched"],
                extra=len(flags["extra"]),
                missed=len(flags["missed"]),
            )
        rows.append(
            dict(
                workflow=w,
                case=r["case"],
                clean=clean["status"],
                changed=changed["status"],
                missing=missing["status"],
                checks=clean["checks"],
                packs=len(clean["openauditor"]),
            )
        )
    require(set(r["workflow"] for r in rows) == RULES.keys(), "Missing priority workflow")
    write_csv(a.output / "controls.csv", rows)
    summary = dict(
        open_auditor=open_check.REVISION,
        workflows=Counter(r["workflow"] for r in rows),
        cases=len(rows),
        pairs=dict(pairs),
        **{k: Counter(r[k] for r in rows) for k in ("clean", "changed", "missing")},
    )
    (a.output / "summary.json").write_text(json.dumps(summary, indent=2))
    print(summary)
    require(
        all(
            r["clean"] == "checked"
            and r["changed"] == "exception"
            and r["missing"] == "unresolved"
            and r["packs"]
            and r["checks"]
            for r in rows
        ),
        "Inspect unresolved or misclassified controls",
    )


if __name__ == "__main__":
    main()
