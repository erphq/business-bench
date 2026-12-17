"""Build the blind request set and pre-attempt feature matrix, without provider access."""

import argparse
import csv
import io
import json
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from pypdf import PdfReader

from bank import ROOT, digest, files, pilot, require, table, tree, write_csv
from variants import pilot_rank

PLAN = json.loads((ROOT / "studies/text104/plan.json").read_text())
LIMIT = 110000
FEATURES = (
    "bytes",
    "files",
    "pdf",
    "xlsx",
    "rows",
    "formulas",
    "exceptions",
    "dates",
    "negatives",
    "cross_file_ids",
    "rule_words",
    "percentages",
    "repeated_amounts",
    "ambiguous_amounts",
    "nearby_amounts",
    "repeated_ids",
    "single_file_ids",
    "long_decimals",
    "distinct_words",
    "shared_words",
    "numeric_tokens",
    "scan_pages",
    "ink_pixels",
)
SIMPLE = FEATURES[:4]


def features(ask, workspace):
    """Use visible structure and counts, never a raw ID, path, seed, label or check."""
    x = Counter()
    identifiers = Counter()
    terms = Counter()
    money = []

    def count(text):
        x["exceptions"] += len(
            re.findall(
                r"\b(?:refund|disputed|reversal|override|duplicate|void|except|cancelled|waived|partial)\b",
                text,
                re.I,
            )
        )
        x["rule_words"] += len(
            re.findall(
                r"\b(?:before|after|unless|until|only|effective|exclude|threshold|minimum|above|below)\b",
                text,
                re.I,
            )
        )
        x["dates"] += len(re.findall(r"\b(?:\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{2,4})\b", text))
        x["negatives"] += len(re.findall(r"(?<!\w)-\$?\d+(?:\.\d+)?\b", text))
        x["percentages"] += len(re.findall(r"\d(?:\.\d+)?%", text))

    count(ask)
    for p in files(workspace):
        x["files"] += 1
        x["bytes"] += p.stat().st_size
        ext = p.suffix.lower()
        if ext == ".xlsx":
            x["xlsx"] += 1
            with ZipFile(p) as z:
                sheets = [z.read(n) for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+.xml", n)]
                x["rows"] += sum(s.count(b"<row ") for s in sheets)
                x["formulas"] += sum(len(re.findall(rb"<f(?:\s|>)", s)) for s in sheets)
                if "xl/sharedStrings.xml" in z.namelist():
                    sheets.append(z.read("xl/sharedStrings.xml"))
                text = " ".join(re.sub(r"<[^>]+>", " ", s.decode("utf-8")) for s in sheets)
        elif ext == ".pdf":
            x["pdf"] += 1
            pages = []
            for page in PdfReader(p).pages:
                body = page.extract_text()
                pages.append(body)
                if not body.strip():
                    x["scan_pages"] += 1
                    # Coarse scan density only. No OCR or external document service.
                    for image in page.images:
                        sample = image.image.convert("L").resize((256, 256))
                        x["ink_pixels"] += sum(sample.histogram()[:220])
            text = "\n".join(pages)
        elif ext in (".csv", ".txt", ".md", ".ics", ".html"):
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            x["rows"] += len(text.splitlines())
        else:
            continue
        count(text)
        terms.update(set(re.findall(r"[^\W\d_]{3,}", text.casefold())))
        x["long_decimals"] += len(re.findall(r"\b\d+\.\d{3,}\b", text))
        x["numeric_tokens"] += len(re.findall(r"(?<!\w)\d+(?:\.\d+)?(?!\w)", text))
        ids = Counter(re.findall(r"\b[A-Z]{2,8}[-_]?\d{3,12}\b", text))
        identifiers.update(ids.keys())
        x["repeated_ids"] += sum(v - 1 for v in ids.values())
        if ext == ".csv":
            values = []
            for row in csv.reader(io.StringIO(text)):
                for field in row:
                    v = field.replace(",", "").strip().lstrip("$")
                    if re.fullmatch(r"-?\d{1,10}\.\d{2}", v):
                        cents = abs(int(v.replace(".", "")))
                        if cents:
                            values.append(cents)
        else:
            values = [
                int(v.replace(",", "").replace(".", ""))
                for v in re.findall(r"\$\s?(\d[\d,]*\.\d{2})(?!\d)", text)
            ]
        x["repeated_amounts"] += len(values) - len(set(values))
        if values:
            money.append(sorted(values))
    # Within 1% is a candidate-density feature, never a business-rule tolerance.
    for i, values in enumerate(money):
        other = sorted(v for j, group in enumerate(money) if j != i for v in group)
        for v in values:
            # Similar amounts across price lists or ledgers can produce competing matches.
            close = v // 10
            x["nearby_amounts"] += bisect_right(other, v + close) - bisect_left(other, v - close)
            radius = max(1, v // 100)
            if bisect_right(other, v + radius) - bisect_left(other, v - radius) > 1:
                x["ambiguous_amounts"] += 1
    x["distinct_words"] = len(terms)
    x["shared_words"] = sum(n > 1 for n in terms.values())
    x["single_file_ids"] = sum(v == 1 for v in identifiers.values())
    x["cross_file_ids"] = sum(v > 1 for v in identifiers.values())
    return {k: x[k] for k in FEATURES}


def prompt(d, workflow):
    names = PLAN["tasks"][workflow]["outputs"]
    ask = (d / "request.md").read_text()
    workspace = d / "workspace"
    inputs = [
        dict(filename=p.relative_to(workspace).as_posix(), contents=pilot.prepare.render_input(p))
        for p in files(workspace)
    ]
    return pilot.prepare.request_text(ask, names, inputs)


def build(args):
    directory, row, dest = args
    key = row["case"]
    workflow = row["workflow"]
    d = directory / "cases" / key
    require(d.parent == directory / "cases" and tree(d) == row["fixture_sha256"], "Changed fixture " + key)
    data = features((d / "request.md").read_text(), d / "workspace")
    text = ""
    reason = "workbook, scanned input or dynamic output name"
    if workflow in PLAN["tasks"]:
        try:
            text = prompt(d, workflow)
        except ValueError as exc:
            reason = str(exc)
        if len(text.encode()) > LIMIT:
            reason = "over 110000 bytes"
            text = ""
    sha = ""
    if text:
        names = PLAN["tasks"][workflow]["outputs"]
        ref = pilot.reference_answer(d, names)
        require(pilot.assess(d, names, "stop", ref)["status"] == "pass", "Text round-trip failed for " + key)
        file = dest / "prompts" / (key + ".txt")
        file.write_bytes(text.encode())
        sha = digest(file)
    return dict(
        case=key,
        workflow=workflow,
        parent=row.get("parent") or key,
        track="text" if text else "workspace",
        reason="" if text else reason,
        prompt_sha256=sha,
        prompt_bytes=len(text.encode()),
        **data,
    )


def assign(rows, mode):
    """Separate development cases by workflow, grouped with every repetition and treatment."""
    groups = defaultdict(list)
    for r in rows:
        groups[r["workflow"]].append(r)
    for t, group in groups.items():
        for i, r in enumerate(sorted(group, key=pilot_rank)):
            r["family"] = "payments-match" if t == "payments-match-v2" else t
            r["stage"] = ("pilot" if i < 4 else "expansion") if mode == "development" else mode
            r["split"] = (
                ("validation" if i >= 4 and (i - 4) % 5 == 0 else "training")
                if mode == "development"
                else mode
            )
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    ap.add_argument("mode", choices=("development", "stress", "confirmation"))
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    d = a.directory.resolve()
    rows = table(d / "bank.csv")
    require(len(rows) == len({r["case"] for r in rows}), "Duplicate cases")
    out = d / "ready"
    (out / "prompts").mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(a.workers) as pool:
        cases = list(pool.map(build, ((d, r, out) for r in rows), chunksize=8))
    assign(cases, a.mode)
    if a.mode == "development":
        require(len(cases) == 5821 and len(set(x["workflow"] for x in cases)) == 99, "Incomplete bank")
    write_csv(out / "cases.csv", cases)
    for stage in sorted(set(r["stage"] for r in cases)):
        sample = [r for r in cases if r["stage"] == stage]
        write_csv(out / (stage + ".csv"), sample)
        print(stage, len(sample), Counter(x["track"] for x in sample), flush=True)
    print("Features and reference round trips complete")


if __name__ == "__main__":
    main()
