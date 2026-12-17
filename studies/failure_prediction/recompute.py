"""Independent calculations for two synthetic tasks, based on the instructions in their input files."""

import collections
import csv
import datetime
import decimal
from decimal import Decimal as D

from openpyxl import load_workbook


def rows(p, n=0):
    with p.open(encoding="utf-8-sig", newline="") as f:
        for i in range(n):
            next(f)
        return list(csv.DictReader(f))


def book(p):
    wb = load_workbook(p, read_only=True, data_only=True)
    out = list(wb.active.values)[2:]
    wb.close()
    return out


def inventory(p):
    src = p / "workspace"
    rename = {k["old_sku"]: k["new_sku"] for k in rows(src / "sku_relabel_aug2026.csv")}
    export = rows(src / "stock_on_hand_export_2026-09-12.csv", 2)
    stock = collections.Counter()
    bins = {}
    for r in export:
        stock[r["SKU"]] += int(r["On Hand (EA)"])
        bins[r["SKU"]] = int(r["Case Qty"])
    counts = {}

    def record(loc, part, num, uom):
        part = rename.get(part, part)
        assert part in bins
        assert uom.casefold() in ("case", "cases", "cs", "each", "ea", "units", "pcs")
        quantity = int(num) * (bins[part] if uom.casefold() in ("cs", "case", "cases") else 1)
        assert loc not in counts or counts[loc] == (part, quantity)
        counts[loc] = (part, quantity)

    for r in rows(src / "count_devon_aisleB.csv"):
        record(r["bin"], r["item_code"], r["counted"], r["uom"])
    for loc, part, num, uom, notes in book(src / "count_sheet_maria_aisleA.xlsx"):
        record(loc, part, num, uom)
    n = collections.Counter()
    for part, num in counts.values():
        n[part] += num
    return {k: (v, n[k], n[k] - v) for k, v in stock.items() if n[k] != v}


def sales(p):
    src = p / "workspace"
    rates = rows(src / "dor_local_rates_2026.csv")
    cert = {
        r[0]: "9999-12-31" if r[4] == "none" else r[4].date().isoformat()
        for r in book(src / "exemption_certificates.xlsx")
        if r[4]
    }
    total = collections.defaultdict(lambda: [D(0), D(0), D(0), D(0)])
    for r in rows(src / "pos_sales_detail_2026-Q2.csv", 3):
        if r["Status"] == "VOID":
            continue
        date = datetime.datetime.strptime(r["Date"], "%m/%d/%Y").date().isoformat()

        def matches(j):
            if r["Fulfillment"] == "Delivery":
                return r["Ship-to ZIP"] in j["ZIP codes"].split()
            return j["Jurisdiction"] == "City of " + r["Fulfillment"].removeprefix("Pickup - ").removesuffix(
                " yard"
            )

        (j,) = [
            j
            for j in rates
            if matches(j) and j["Effective from"] <= date <= (j["Effective to"] or "9999-12-31")
        ]
        vals = total[j["Jurisdiction code"]]
        amount = D(r["Net sales"].replace(",", "").strip("$"))
        vals[0] += amount
        if cert.get(r["Customer ID"], "") >= date:
            vals[1] += amount
        else:
            vals[2] += amount
            vals[3] += amount * D(j["Combined rate"].rstrip("%")) / 100
    return {
        k: (a, b, c, d.quantize(D(".01"), rounding=decimal.ROUND_HALF_UP))
        for k, (a, b, c, d) in total.items()
    }


def compare(p, w):
    if w == "inventory-count-reconcile":
        independent = inventory(p)
        data = rows(p / "reference_solution/variances.csv")
        ref = {r["sku"]: tuple(int(r[k]) for k in ["system_qty", "counted_qty", "variance"]) for r in data}
    else:
        independent = sales(p)
        data = rows(p / "reference_solution/tax_liability.csv")
        ref = {
            r["jurisdiction_code"]: tuple(
                D(r[k]) for k in ["gross_sales", "exempt_sales", "taxable_sales", "tax_due"]
            )
            for r in data
        }
    assert len(data) == len(ref)
    return len(ref), {
        k: (str(independent.get(k)), str(ref.get(k)))
        for k in set(independent) | set(ref)
        if independent.get(k) != ref.get(k)
    }
