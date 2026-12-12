"""Check the evaluation-only case index and the seven separate development ZIPs offline."""
import csv
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


def check_catalogue(dist: Path) -> list[str]:
    data = Path(__file__).resolve().parents[1] / "src/data/case-catalogue.json"
    errors = []

    def verify(ok, message):
        if not ok:
            errors.append("Case catalogue: " + message)

    try:
        bank = json.loads(data.read_text(encoding="utf-8"))
        templates, samples = bank["templates"], bank["samples"]
        verify(set(bank) == {"templates", "samples", "cases", "requests"} and bank["requests"] == 865,
               "unexpected catalogue metadata")
        verify(len({t["id"] for t in templates}) == len(templates) == 153 and
               all(set(t) == {"id", "domain", "title", "split", "count"} for t in templates),
               "unexpected workflow metadata")
        with (dist / "case-index.csv").open(encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream)
            verify(next(reader) == "case_id,domain,workflow,title,split,inputs,required_checks".split(","),
                   "unexpected index columns")
            rows = list(reader)
        # The full catalogue is the source of truth for both the public split and the examples.
        catalogue = []
        for cid, idx, files, checks in bank["cases"]:
            t = templates[idx]
            catalogue.append([cid, t["domain"], t["id"], t["title"], t["split"], str(files), str(checks)])
        lookup = {r[0]: r for r in catalogue}
        verify(len(lookup) == len(catalogue) == 10000 and all(re.fullmatch("bb-[0-9a-f]{16}", k) for k in lookup),
               "invalid or duplicate case IDs")
        verify(Counter(r[4] for r in catalogue) == {"evaluation": 7978, "development": 2022},
               "incorrect development or holdout counts")
        verify(Counter(r[2] for r in catalogue) == {t["id"]: t["count"] for t in templates},
               "incorrect workflow counts")
        verify(sum(int(r[5]) for r in catalogue) == 42135 and sum(int(r[6]) for r in catalogue) == 73530,
               "incorrect file or check totals")
        verify(rows == [r for r in catalogue if r[4] == "evaluation"],
               "CSV does not match the evaluation cases in the catalogue")
        verify(len(rows) == 7978 and len({r[2] for r in rows}) == 122
               and sum(int(r[5]) for r in rows) == 34633 and sum(int(r[6]) for r in rows) == 59330,
               "incorrect evaluation case, workflow, file or check totals")
        # Validate the development ZIPs against their original records, never against the CSV.
        folder = dist / "case-samples"
        verify({p.name for p in folder.iterdir()} == {s["id"] + ".zip" for s in samples},
               "unexpected or missing sample files")
        verify(len(samples) == 7 and {lookup[s["id"]][1] for s in samples} ==
               {"Accounting", "Finance", "HR", "Inventory", "Manufacturing", "Procurement", "Sales"},
               "expected a development ZIP per process")
        for sample in samples:
            cid = sample["id"]
            row = lookup[cid]
            verify(row[4] == "development" and row[2] == templates[sample["template"]]["id"]
                   and int(row[6]) == sample["checks"], "invalid development case " + cid)
            verify(set(sample) == {"id", "template", "request", "files", "checks"},
                   "unexpected sample metadata for " + cid)
            with ZipFile(folder / (cid + ".zip")) as package:
                names = package.namelist()
                allowed = {"request.md", *("workspace/" + file for file in sample["files"])}
                verify(len(names) == len(allowed) == int(row[5]) + 1 and set(names) == allowed
                       and all("\\" not in name and ".." not in PurePosixPath(name).parts for name in names),
                       "unexpected ZIP entries for " + cid)
                verify(package.testzip() is None and package.read("request.md").decode("utf-8").strip() == sample["request"],
                       "corrupt ZIP or request mismatch for " + cid)
    except (OSError, BadZipFile, ValueError, KeyError, IndexError, TypeError, RuntimeError, StopIteration, csv.Error) as exc:
        errors.append("Case catalogue validation failed: " + str(exc))
    return errors
