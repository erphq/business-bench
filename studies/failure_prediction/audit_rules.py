"""Independent, explicitly scoped checks of submitted files. Never read the task answer key."""

import csv
import io
import re
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal as D
from decimal import InvalidOperation
from itertools import combinations
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

import open_check
import recompute
from bank import pilot, require, table
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


class Unsupported(ValueError):
    """Missing source evidence or unrecognized answer structure."""


def number(v):
    if v is None or isinstance(v, bool):
        raise Unsupported("Missing number")
    text = str(v).strip().removeprefix("$").strip().removesuffix(" USD").removesuffix(" ea")
    if not re.fullmatch(r"-?(?:\d{1,16}|\d{1,3}(?:,\d{3}){1,5})(?:\.\d{1,8})?", text):
        raise Unsupported("Unsupported numeric cell")
    return D(text.replace(",", ""))


def day(v):
    if isinstance(v, datetime):
        return v.date()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%b %d %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except (ValueError, TypeError):
            pass
    raise Unsupported("Unexpected date")


def output_csv(outputs, name):
    raw = outputs[name]
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if not rows.fieldnames or len(rows.fieldnames) != len(set(rows.fieldnames)):
        raise Unsupported("Invalid columns")
    for r in rows:
        if None in r or None in r.values():
            raise Unsupported("Ragged row")
        yield {k: v.strip() for k, v in r.items()}


def sheet(outputs, name, title):
    stream = io.BytesIO(outputs[name])
    with ZipFile(stream) as z:
        if sum(x.file_size for x in z.infolist()) > 32 * 1024**2:
            raise Unsupported("Oversize workbook")
    wb = load_workbook(stream, read_only=True, data_only=False, keep_links=False)
    try:
        tab = wb[title]
        if not tab.max_column or not tab.max_row or tab.max_column * tab.max_row > 100000:
            raise Unsupported("Unsupported sheet dimensions")
        return list(tab.values)
    finally:
        wb.close()


def unique(items):
    result = {}
    for k, v in items:
        if not k or k in result:
            raise Unsupported("Duplicate or blank key")
        result[k] = v
    return result


class Review:
    def __init__(self, runner):
        self.runner = runner
        self.checked = 0
        self.findings = []
        self.packs = []
        self.scope = []
        self.source_flags = None
        self.unresolved = []

    def compare(self, field, expected, actual, unit=None):
        self.checked += 1
        if actual == expected:
            return
        finding = {"check": field, "expected": str(expected), "observed": str(actual)}
        if unit and isinstance(expected, D) and isinstance(actual, D):
            finding.update(unit=unit, difference=str(actual - expected))
        self.findings.append(finding)

    def keys(self, field, expected, observed):
        self.compare(field, sorted(expected), sorted(observed))

    def trace(self, field, values, path):
        self.scope.append(path.name + " / " + field)
        if not self.runner:
            return
        claims = sorted(set(values))
        if not claims or len(claims) > 1000 or not all(0 < len(k) <= 1000 for k in claims):
            self.unresolved.append("No supported extraction claims")
            return
        text = pilot.prepare.render_input(path)
        locations = defaultdict(list)
        if path.suffix == ".csv":
            # Separate fields so adjacent digits cannot look like thousands groups.
            cells = []
            for i, row in enumerate(csv.reader(io.StringIO(text)), 1):
                for j, v in enumerate(row, 1):
                    cells.append(v.strip())
                    if v.strip() in claims:
                        locations[v.strip()].append([i, j])
            text = "\n".join(cells)
        result = open_check.trace(self.runner, field, claims, text)
        result["csv_cells"] = dict(locations)
        result["source"] = path.name
        self.packs.append(result)
        for item in result["items"]:
            status = open_check.assertion(item, "value_located")["outcome"]
            if status not in ("holds", "fails"):
                self.unresolved.append("Unresolved value location")
            else:
                self.compare(field + " location " + result["claims"][item["item"]["id"]], "holds", status)

    def report(self, limit=None):
        # These deltas can overlap (or be only one side of a journal). Never sum as a loss.
        amounts = [abs(D(f["difference"])) for f in self.findings if f.get("unit") == "USD"]
        peak = max(amounts) if amounts else None
        if limit is not None:
            require(limit.is_finite() and limit > 0, "Need a positive threshold")
        return dict(
            status="exception"
            if self.findings
            else "unresolved"
            if self.unresolved or not self.checked
            else "checked",
            checks=self.checked,
            scope=self.scope,
            findings=self.findings,
            unresolved=self.unresolved,
            openauditor=self.packs,
            source_flags=self.source_flags,
            largest_difference_usd=str(peak) if peak is not None else None,
            threshold_usd=str(limit) if limit is not None else None,
            threshold_reached=peak >= limit if peak is not None and limit is not None else None,
        )


def vendor_key(name):
    return re.sub("[^a-z0-9]", "", name.lower().replace("&", "and"))


def bills(src):
    vendors = {}
    for code, name, *_ in recompute.book(src / "vendor_list.xlsx"):
        if not code:
            continue
        for suffix in ("", " inc", " llc", " co"):
            key = vendor_key(name + suffix)
            if vendors.setdefault(key, code) != code:
                raise Unsupported("Ambiguous vendor")
    records = []
    path = src / "ap_bills_register_2026-07-01_to_2026-09-10.csv"
    for r in table(path):
        if r["Type"] == "Vendor Credit" or (not r["Ref No."] and r["Vendor"] == "TOTAL"):
            continue
        if r["Type"] != "Bill":
            raise Unsupported("Unknown AP row")
        number_key = re.sub(r"^(?:inv\s*[-#]?|no\.?|#)\s*", "", r["Invoice No."].strip(), flags=re.I)
        if not number_key:
            raise Unsupported("Empty invoice number")
        records.append(
            dict(
                ref=r["Ref No."],
                number=number_key,
                vendor=vendors[vendor_key(r["Vendor"])],
                amount=number(r["Amount"]),
                date=day(r["Invoice Date"]),
            )
        )
    if not records:
        raise Unsupported("No bills")
    return path, unique((r["ref"], r) for r in records)


def policy_pairs(records, days):
    return {
        (a["ref"], b["ref"])
        for a, b in combinations(sorted(records, key=lambda r: (r["date"], r["ref"])), 2)
        if a["vendor"] == b["vendor"]
        and (
            a["number"] == b["number"]
            or (a["amount"] == b["amount"] and (b["date"] - a["date"]).days <= days)
        )
    }


def duplicate_check(src, outputs, review):
    note = src / "note_from_marcus.txt"
    window = re.search(r"within (\d+) days", note.read_text())
    if not window:
        raise Unsupported("Missing duplicate window")
    path, records = bills(src)
    review.scope.extend([path.name, note.name, "vendor_list.xlsx", "Ordered duplicate pairs and amounts"])
    pairs = policy_pairs(records.values(), int(window[1]))
    if review.runner:
        raw, flags = open_check.duplicates(review.runner, list(records.values()))
        raw["source"] = path.name
        review.packs.append(raw)
        expected = {tuple(sorted(p)) for p in pairs}
        review.source_flags = dict(
            expected=len(expected),
            matched=len(expected & flags),
            missed=sorted(expected - flags),
            extra=sorted(flags - expected),
        )
    submitted = list(output_csv(outputs, "possible_duplicates.csv"))
    observed = Counter((r["duplicate_of"], r["ref_no"]) for r in submitted)
    review.keys("ordered pairs", pairs, observed.elements())
    for r in submitted:
        k = r["ref_no"]
        if k in records:
            review.compare("bill " + k, records[k]["amount"], number(r["amount"]), "USD")
    review.trace("bill", [r["ref_no"] for r in submitted], path)


def payments(src, outputs, review):
    # Credits may fund multiple invoices. A repeated export row is not new money.
    invoices = src / "open_invoices.csv"
    expected = unique((r["invoice_id"], number(r["amount"])) for r in table(invoices))
    credits = {}
    for r in table(src / "bank_export.csv"):
        if r["type"] == "CREDIT" and credits.setdefault(r["line_id"], r) != r:
            raise Unsupported("Conflicting bank line")
    cash = {k: number(r["amount"]) for k, r in credits.items()}
    applied = defaultdict(D)
    used = defaultdict(D)
    allocations = set()
    review.scope.extend(["bank_export.csv", "Credit line identity and per-invoice conservation"])
    for r in output_csv(outputs, "matches.csv"):
        applied[r["invoice_id"]] += number(r["amount_applied"])
        pair = r["invoice_id"], r["line_id"]
        review.compare("repeated allocation " + str(pair), False, pair in allocations)
        allocations.add(pair)
        used[r["line_id"]] += number(r["amount_applied"])
    balances = unique(
        (r["invoice_id"], number(r["amount_outstanding"])) for r in output_csv(outputs, "unpaid.csv")
    )
    for k, v in balances.items():
        applied[k] += v
    if "unapplied.csv" in outputs:
        for r in output_csv(outputs, "unapplied.csv"):
            review.compare("already allocated " + r["line_id"], False, r["line_id"] in used)
            used[r["line_id"]] += number(r["amount"])
            if r["line_id"] in cash:
                review.compare(r["line_id"], cash[r["line_id"]], number(r["amount"]), "USD")
        review.keys("credit coverage", cash, used)
    for key in sorted(used.keys() & cash.keys()):
        memo = credits[key]["description"]
        if "unapplied.csv" in outputs and memo.startswith("STRIPE "):
            net = used[key] - (used[key] * D("0.029") + D("0.30")).quantize(D(".01"))
            review.compare("net card credit " + key, True, abs(cash[key] - net) <= D(".01"))
        elif "unapplied.csv" in outputs and memo.startswith("INTL WIRE "):
            review.compare("wire charge range " + key, True, used[key] * D(".98") <= cash[key] <= used[key])
        else:
            review.compare("credit " + key, cash[key], used[key], "USD")
    review.compare("unknown credits", [], sorted(set(used) - cash.keys()))
    review.keys("invoice coverage", expected, applied)
    for k, v in expected.items():
        review.compare(k, v, applied.get(k, D(0)), "USD")
    review.trace("invoice_id", applied, invoices)


def payroll(src, outputs, review):
    register = src / "payroll_register_2026-09-04.xlsx"
    rows = recompute.book(register)
    totals = next(r for r in rows if r[0] == "Company totals")
    # Compare with individual employees as well as the printed totals.
    staff = rows[: rows.index(totals)]
    chart = src / "chart_of_accounts.csv"
    accounts = {r["Account"] for r in table(chart)}
    review.scope.extend([register.name, "Journal balance, net pay, withholding, garnishments and accounts"])
    data = unique(
        (r["account_number"], number(r["credit"] or 0) - number(r["debit"] or 0))
        for r in output_csv(outputs, "payroll_je.csv")
    )
    review.compare("debits equal credits", D(0), sum(data.values(), D(0)), "USD")
    review.compare("unknown accounts", [], sorted(data.keys() - accounts))
    for k, i in [("2110", 10), ("2120", 13), ("2150", 16), ("1010", 18)]:
        employee_sum = sum((number(r[i] or 0) for r in staff), D(0))
        if employee_sum != number(totals[i] or 0):
            raise Unsupported("Register disagrees with totals")
        review.compare("account " + k, employee_sum, data.get(k, D(0)), "USD")
    review.trace("account", data, chart)


def inventory(src, outputs, review):
    expected = recompute.inventory(src.parent)
    data = unique((r["sku"], r) for r in output_csv(outputs, "variances.csv"))
    review.scope.extend(
        [
            "Independent count, unit conversion and SKU variance",
            "count_devon_aisleB.csv",
            "count_sheet_maria_aisleA.xlsx",
            "sku_relabel_aug2026.csv",
        ]
    )
    review.keys("sku coverage", expected, data)
    for key in sorted(data.keys() & expected.keys()):
        for k, n in zip(["system_qty", "counted_qty", "variance"], expected[key], strict=True):
            review.compare(key + " " + k, D(n), number(data[key][k]), "units")
    review.trace("sku", data, src / "stock_on_hand_export_2026-09-12.csv")


def tax(src, outputs, review):
    expected = recompute.sales(src.parent)
    data = unique((r["jurisdiction_code"], r) for r in output_csv(outputs, "tax_liability.csv"))
    review.scope.extend(
        [
            "Jurisdiction and certificate recalculation",
            "exemption_certificates.xlsx",
            "pos_sales_detail_2026-Q2.csv",
        ]
    )
    review.keys("jurisdictions", expected, data)
    for key in sorted(data.keys() & expected.keys()):
        for k, n in zip(
            ["gross_sales", "exempt_sales", "taxable_sales", "tax_due"], expected[key], strict=True
        ):
            review.compare(key + " " + k, n, number(data[key][k]), "USD")
    review.trace("jurisdiction", data, src / "dor_local_rates_2026.csv")


def accruals(src, outputs, review):
    path = src / "ap_bill_register_entered_2026-08-01_to_2026-09-12.csv"
    bills = recompute.rows(path, 2)
    review.scope.extend(
        [path.name, "August AP exclusion and individual accrual threshold", "email_from_renata.txt"]
    )
    if "under $250" not in (src / "email_from_renata.txt").read_text():
        raise Unsupported("Changed threshold")
    posted = {r["Invoice #"] for r in bills if r["Posting Period"] == "Aug 2026"}
    entries = unique((r["reference"], number(r["amount"])) for r in output_csv(outputs, "accruals.csv"))
    if not entries:
        raise Unsupported("No accruals")
    review.compare("already posted invoices", [], sorted(posted & entries.keys()))
    for k, v in entries.items():
        review.compare(k + " threshold", True, v >= 250)
    review.trace("reference", [k for k in entries if not k.startswith("PO-")], path)


def valuation(src, outputs, review):
    source = src / "stock_on_hand_2026-09-30.csv"
    purchase = src / "purchasing_receipts_2026.xlsx"
    review.scope.extend([purchase.name, "Quantities and last receipt cost, before formula evaluation"])
    stock = unique((r["SKU"].strip(), number(r["On Hand"])) for r in recompute.rows(source, 2) if r["SKU"])
    costs = {}
    for _, part, _, _, cost, _ in recompute.book(purchase)[1:]:
        if part:
            costs[part.strip().upper()] = None if cost in (None, "TBD", "", "n/a") else number(cost)
    actual = unique((str(r[0]).strip(), r) for r in sheet(outputs, "valuation.xlsx", "Items")[1:] if r[0])
    review.keys("stock coverage", stock, actual)
    for k in sorted(stock.keys() & actual.keys()):
        row = actual[k]
        review.compare(k + " on hand", stock[k], number(row[3]), "units")
        review.compare(
            k + " latest cost", costs.get(k), number(row[5]) if row[5] is not None else None, "USD/unit"
        )
    review.trace("sku", actual, source)


def bank_balance(src, outputs, review):
    path = src / "harbor_trust_checking_2026-08.csv"
    rows = recompute.rows(path, 5)
    review.scope.extend([path.name, "Ending balance, bank service charge and interest before adjustments"])
    schedule = sheet(outputs, "reconciliation.xlsx", "Reconciliation")
    for term, field, description in [
        ("Ending balance", "Balance", "balance per bank statement"),
        ("MONTHLY MAINTENANCE FEE", "Debit", "service charge"),
        ("INTEREST PAID", "Credit", "interest"),
    ]:
        (actual,) = [number(r[1]) for r in schedule if description in str(r[0]).lower()]
        (expected,) = [number(r[field]) for r in rows if r["Description"] == term]
        review.compare(description, expected, actual, "USD")
    matched = sheet(outputs, "reconciliation.xlsx", "Matched")
    review.trace("bank description", [str(r[6]) for r in matched[1:] if r[6]], path)


def deferred(src, outputs, review):
    path = src / "billing_contracts_export.xlsx"
    review.scope.extend([path.name, "Submitted contract identity and annual fee"])
    contracts = {r[0]: number(r[6]) for r in recompute.book(path)[1:] if r[3] == "Annual"}
    records = sheet(outputs, "deferred_revenue.xlsx", "Contracts")
    submitted = unique((r[0], number(r[2])) for r in records[1:] if r[0] and r[0] != "Total")
    if not submitted:
        raise Unsupported("No contracts")
    for k, v in submitted.items():
        review.compare(k, contracts.get(k), v, "USD")
    review.trace("contract", submitted, path)


def prepaids(src, outputs, review):
    path = src / "insurance_and_contracts_register.xlsx"
    review.scope.extend([path.name, "Coverage start and premium by vendor and contract"])
    contracts = unique(((r[0], r[1]), (day(r[3]), number(r[5]))) for r in recompute.book(path)[1:] if r[0])
    records = sheet(outputs, "prepaids.xlsx", "Schedule")
    submitted = unique(((r[0], r[1]), r) for r in records[1:] if r[0] and r[0] != "Total")
    if not submitted:
        raise Unsupported("No prepaid items")
    for k, r in submitted.items():
        if k not in contracts:
            raise Unsupported("Unknown coverage label")
        start, premium = contracts[k]
        review.compare(str(k) + " effective", start, day(r[2]))
        review.compare(str(k) + " premium", premium, number(r[4]), "USD")
    review.trace("vendor", [k[0] for k in submitted], path)


def loan(src, outputs, review):
    path = src / "cascade_cu_loan_history_2025-09-01_to_2026-09-10.csv"
    review.scope.extend([path.name, "Lender split and payment tie-out by posted date"])
    payments = {
        day(r["Date"]): r
        for r in recompute.rows(path, 3)
        if r["Transaction Type"] in ("Payment", "Principal only")
    }
    rows = sheet(outputs, "loan_check.xlsx", "Loan check")[1:]
    actual = unique((day(r[1]), r) for r in rows if r[1] and r[2])
    if not actual:
        raise Unsupported("No loan payments")
    for k, r in actual.items():
        if k not in payments:
            raise Unsupported("Unknown posting date")
        for field, i in [("Amount", 3), ("To Interest", 9), ("To Principal", 10)]:
            review.compare(f"{k} {field}", number(payments[k][field]), number(r[i]), "USD")
    review.trace("posting date", [k.strftime("%m/%d/%Y") for k in actual], path)


RULES = {
    "duplicate-invoice-finder": duplicate_check,
    "payments-match": payments,
    "payments-match-v2": payments,
    "payroll-journal-entry": payroll,
    "inventory-count-reconcile": inventory,
    "sales-tax-liability": tax,
    "month-end-accruals": accruals,
    "inventory-valuation": valuation,
    "bank-reconciliation": bank_balance,
    "deferred-revenue-schedule": deferred,
    "prepaid-amortization": prepaids,
    "loan-schedule-check": loan,
}


def review_output(workflow, workspace, outputs, runner, limit=None):
    require(__debug__, "Enable independent check assertions")
    review = Review(runner)
    if runner is None:
        review.unresolved.append("OpenAuditor unavailable")
    if workflow == "payments-match-v2" and "unapplied.csv" not in outputs:
        review.unresolved.append("Missing unapplied.csv")
    if workflow not in RULES:
        review.unresolved.append("No workflow rule")
    elif not outputs:
        review.unresolved.append("No parseable submission")
    else:
        try:
            RULES[workflow](workspace, outputs, review)
        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            StopIteration,
            InvalidOperation,
            csv.Error,
            BadZipFile,
            InvalidFileException,
            ParseError,
        ) as exc:
            review.unresolved.append(
                str(exc)
                if isinstance(exc, Unsupported)
                else "Unrecognized evidence or output: " + type(exc).__name__
            )
    return review.report(limit)
