"""Pre-execution risk measurements. The only inputs are the request and visible workspace."""

import csv
import re
from bisect import bisect_left, bisect_right
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal

from openpyxl import load_workbook

# Bounded rates, not amounts, answer content, grader metadata or model judgments.
RISK = (
    "shared_prefix",
    "ambiguous_value",
    "conflicting_value",
    "stale_order",
    "period_crossing",
    "threshold_edge",
    "source_overlap",
    "unmatched_value",
    "key_reuse",
    "value_concentration",
    "reversal_share",
    "month_edge",
    "prefix_variation",
    "remittance_conflict",
    "bin_overlap",
    "incomplete_price",
    "blank_fields",
    "duplicate_rows",
)
ID = re.compile(r"(?<![\w-])[A-Z]{2,12}[-_]?\d+(?:[-_][A-Z0-9]+)*(?![\w-])")
DATE = re.compile(r"\b(?:\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{2,4})\b")
MONEY = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d{1,14})(?:\.\d{1,2})?")
KEY_FIELDS = {
    "invoice_id",
    "invoice_number",
    "reference",
    "order_id",
    "transaction_id",
    "txn_id",
    "line_id",
    "ref_no",
    "contract",
    "po_no",
    "invoice",
    "bill_id",
    "sku",
    "bin",
    "item_id",
    "employee_id",
}
VALUE_FIELDS = {
    "amount",
    "total",
    "net_sales",
    "debit",
    "credit",
    "balance",
    "price",
    "cost",
    "unit_cost",
    "unit_price",
    "payment",
    "estimate",
    "gross_earnings",
    "contract_value",
    "net_pay",
    "amount_paid",
    "premium_price",
    "total_amount",
    "invoice_amount",
    "retail_price",
    "principal",
    "to_interest",
}


def rows(path):
    """Read data rows and displayed cell values without executing formulas."""
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield list(csv.reader(f))
    elif path.suffix.lower() == ".xlsx":
        wb = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        try:
            for sheet in wb.worksheets:
                if sheet.sheet_state == "visible":
                    yield list(sheet.values)
        finally:
            wb.close()


def normalized(v):
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat()
    return str(v).strip()


def heading(v):
    return re.sub(r"[^a-z0-9]+", "_", normalized(v).lower().replace("#", " no")).strip("_")


def calendar_day(s):
    try:
        if "-" in s:
            return date.fromisoformat(s)
        month, day, year = map(int, s.split("/"))
        return date(year + 2000 if year < 100 else year, month, day)
    except ValueError:
        return None


def value(s):
    s = s.strip().strip("()").lstrip("-$ ").strip().removesuffix(" USD").removesuffix(" ea")
    if MONEY.fullmatch(s):
        return int(Decimal(s.replace(",", "")) * 100)
    return None


def ratio(a, b):
    return a / b if b else 0.0


def measure(request, workspace):
    """Return rates plus support counts. Zero support is excluded from model centering."""
    ids = Counter()
    evidence = defaultdict(lambda: defaultdict(set))
    money = defaultdict(list)
    sources = defaultdict(set)
    note = [request]
    ordered = []
    invoices = {}
    credits = []
    bill_formats = []
    bins = defaultdict(set)
    stock = set()
    priced = set()
    blanks = cells = row_count = repeats = 0
    month_edges = crossings = dated = dates = starts = near = negatives = 0
    for path in sorted(workspace.rglob("*")):
        if path.is_symlink():
            raise ValueError("Linked workspace input")
        if path.suffix.lower() in (".txt", ".md", ".ics"):
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            note.append(text)
            timeline = [calendar_day(d) for d in re.findall(r"(?m)^(\d{4}-\d\d-\d\d)\b", text)]
            ordered.extend(x > y for x, y in zip(timeline, timeline[1:]) if x and y)
        for sheet in rows(path):
            if not sheet:
                continue
            # Preambles often precede headers. Select by known field names.
            headers = [[heading(v) for v in row] for row in sheet[:10]]
            idx = max(
                range(len(headers)),
                key=lambda i: sum(
                    x
                    in KEY_FIELDS
                    | VALUE_FIELDS
                    | {"start_date", "invoice_no", "invoice_date", "posting_period", "unit_cost"}
                    for x in headers[i]
                ),
            )
            header = headers[idx]
            seen = set()
            for vals in sheet[idx + 1 :]:
                row = [normalized(v) for v in vals]
                if not any(row):
                    continue
                cells += len(row)
                blanks += row.count("")
                row_count += 1
                repeats += tuple(row) in seen
                seen.add(tuple(row))
                record = dict(zip(header, row))
                # Declared coverage dates and the dates embedded in a ledger memo
                # refer to the same contract but can disagree. Keep both as evidence.
                policy = record.get("policy_or_contract_no")
                if policy and record.get("effective") and record.get("expires"):
                    start, end = (calendar_day(record[k]) for k in ("effective", "expires"))
                    if start and end:
                        evidence[("coverage", policy)][path].add((start, end))
                memo = record.get("memo_description", "")
                if memo:
                    refs = ID.findall(memo)
                    span = [calendar_day(d) for d in DATE.findall(memo)]
                    if len(refs) == 1 and len(span) == 2 and all(span):
                        evidence[("coverage", refs[0])][path].add(tuple(span))
                if record.get("po_no"):
                    for field in ("amount", "estimate"):
                        if record.get(field) and (amount := value(record[field])) is not None:
                            evidence[("purchase", record["po_no"], record.get("currency", ""))][path].add(
                                amount
                            )
                if record.get("invoice_id") and "invoice_date" in record and "amount" in record:
                    invoices[record["invoice_id"]] = value(record["amount"])
                if record.get("type") == "CREDIT" and record.get("description"):
                    credits.append((record["description"], value(record.get("amount", ""))))
                if record.get("type") == "Bill" and record.get("invoice_no"):
                    bill_formats.append(not record["invoice_no"].isdigit())
                if record.get("bin") and ("counted" in record or "qty" in record):
                    bins[record["bin"]].add(path)
                if record.get("sku"):
                    if "on_hand" in record:
                        stock.add(record["sku"].upper())
                    if "unit_cost" in record and value(record["unit_cost"]) is not None:
                        priced.add(record["sku"].upper())
                line = " ".join(row)
                keys = set(ID.findall(line))
                ids.update(keys)
                for k in keys:
                    sources[k].add(path)
                days = [d for token in DATE.findall(line) if (d := calendar_day(token))]
                if days:
                    dates += len(days)
                    month_edges += sum(
                        d.day <= 2 or d.day >= monthrange(d.year, d.month)[1] - 1 for d in days
                    )
                    months = {(d.year, d.month) for d in days}
                    posting = record.get("posting_period", "")
                    if re.fullmatch(r"[A-Za-z]{3} \d{4}", posting):
                        try:
                            d = datetime.strptime(posting, "%b %Y")
                            months.add((d.year, d.month))
                        except ValueError:
                            pass
                    if len(days) > 1 or posting:
                        dated += 1
                        crossings += len(months) > 1
                    if start := calendar_day(record.get("start_date", "")):
                        starts += 1
                        near += start.day in (15, 16)
                # Use the complete typed value for joins, even without a recognizable prefix.
                key = next(((h, v) for h, v in record.items() if h in KEY_FIELDS and v), None)
                if key:
                    sources[key].add(path)
                for field, v in record.items():
                    if field not in VALUE_FIELDS or not v:
                        continue
                    cents = value(v)
                    if cents:
                        currency = record.get("currency", "").upper()
                        money[(path, currency)].append(cents)
                        negatives += v.startswith(("-", "("))
                        if key:
                            evidence[(key, field, currency)][path].add((v.startswith(("-", "(")), cents))
    # The legacy tokeniser collapsed INV-2026-1234 into INV-2026. Use a collision as
    # a diagnostic of shared prefixes, never as an identity match.
    prefixes = Counter(k.rsplit("-", 1)[0] for k in ids if k.count("-") >= 2)
    multi = sum(k.count("-") >= 2 for k in ids)
    ambiguous = eligible = unmatched = 0
    for (p, currency), group in money.items():
        other = sorted(v for (q, c), values in money.items() if c == currency and q != p for v in values)
        if not other:
            continue
        eligible += len(group)
        for amount in group:
            radius = max(1, amount // 100)
            count = bisect_right(other, amount + radius) - bisect_left(other, amount - radius)
            ambiguous += count > 1
            unmatched += count == 0
    comparable = [g for g in evidence.values() if len(g) > 1 and all(len(v) == 1 for v in g.values())]
    conflicts = sum(len(set.union(*g.values())) > 1 for g in comparable)
    by_currency = defaultdict(list)
    for (_, c), values in money.items():
        by_currency[c].extend(values)
    total = sum(map(len, by_currency.values()))
    concentration = sum(len(v) * max(v) / sum(v) for v in by_currency.values())
    boundary = bool(re.search(r"\b15th\b", "\n".join(note)))
    claims = []
    for desc, amount in credits:
        for year, number in re.findall(r"\b(?:INV[ #_-]*)?(\d{4})[- ]?(\d{4})\b", desc, re.I):
            k = f"INV-{year}-{number}"
            if k in invoices and amount and invoices[k]:
                claims.append(invoices[k] != amount and amount in invoices.values())
    pairs = [
        (multi - len(prefixes), multi),
        (ambiguous, eligible),
        (conflicts, len(comparable)),
        (sum(ordered), len(ordered)),
        (crossings, dated),
        (near, starts if boundary else 0),
        (sum(len(v) > 1 for v in sources.values()), len(sources)),
        (unmatched, eligible),
        (sum(ids.values()) - len(ids), sum(ids.values())),
        (concentration, total),
        (negatives, total),
        (month_edges, dates),
        (sum(bill_formats), len(bill_formats)),
        (sum(claims), len(claims)),
        (sum(len(v) > 1 for v in bins.values()), len(bins)),
        (len(stock - priced), len(stock) if priced else 0),
        (blanks, cells),
        (repeats, row_count),
    ]
    return (
        {k: ratio(a, b) for k, (a, b) in zip(RISK, pairs, strict=True)},
        {k: b for k, (_, b) in zip(RISK, pairs, strict=True)},
    )
