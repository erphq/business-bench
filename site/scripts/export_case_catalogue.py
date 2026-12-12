"""Build the evaluation-only public index, full internal catalogue and seven development examples.

Run with python3 site/scripts/export_case_catalogue.py [bank_directory].
The only archive members opened are the seven listed development packages.
"""
import csv
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

SITE = Path(__file__).resolve().parents[1]
PUBLIC = SITE / "public"
FIELDS = ("case_id", "domain", "workflow", "title", "split", "inputs", "required_checks")
EXAMPLES = {
    "Accounting": ("bb-430568f795f60c99", "ar-aging-report"),
    "Procurement": ("bb-04c0a96802d36cc9", "catering-quotes-table"),
    "Inventory": ("bb-6f2981ace0352fa0", "sku-crosswalk-migration"),
    "Manufacturing": ("bb-f1b15423ad995da7", "equipment-service-window"),
    "Sales": ("bb-1207284a34729341", "returns-analysis"),
    "HR": ("bb-53dd6a7a97c3430c", "shift-coverage-gaps"),
    "Finance": ("bb-672032b88daf5552", "project-margin"),
}


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sample_zip(archive, case_id, expected):
    prefix = "cases/" + case_id + "/"
    names = sorted(k[len(prefix):] for k in archive.namelist() if k.startswith(prefix))
    check(len(names) == len(set(names)) == expected + 1 and "request.md" in names,
          "Unexpected participant files for " + case_id)
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w") as output:
        for name in names:
            path = PurePosixPath(name)
            check(name == "request.md" or (
                re.fullmatch(r"workspace/[\w ./-]+", name) and path.as_posix() == name
                and all(not part.startswith(".") for part in path.parts)
                and path.suffix.lower() in {".csv", ".txt", ".pdf", ".xlsx", ".md"}
            ), "Invalid participant file path")
            raw = archive.read(prefix + name)
            if name == "request.md":
                request = raw.decode("utf-8").strip()
            if path.suffix == ".xlsx":
                with zipfile.ZipFile(io.BytesIO(raw)) as book:
                    check(not any("vbaProject" in k or "externalLinks" in k for k in book.namelist()),
                          "Unexpected workbook content")
            if path.suffix == ".pdf":
                check(not re.search(rb"/(JavaScript|JS|Launch|OpenAction|EmbeddedFiles)\b", raw),
                      "Unexpected document action")
            output.writestr(zipfile.ZipInfo(name), raw, compress_type=zipfile.ZIP_DEFLATED)
    return result.getvalue(), request, [n[len("workspace/"):] for n in names if n != "request.md"]


def export(root):
    source = root / "process10k"
    totals = json.loads((source / "summary.json").read_text(encoding="utf-8"))
    report = (source / "REPORT.md").read_text(encoding="utf-8")
    check("865 distinct request texts" in report, "Unexpected request count")
    workflows = read_csv(source / "workflows.csv")
    by_id = {row["workflow"]: i for i, row in enumerate(workflows)}
    check(len(by_id) == len(workflows) == totals["workflows"] == 153, "Unexpected template count")
    templates = [dict(id=r["workflow"], title=r["example"], domain=r["domain"],
                      split=r["split"], count=int(r["cases"])) for r in workflows]
    cases = []
    ids = set()
    by_template = Counter()
    checks = Counter()
    for record in read_csv(root / "business-bench-10000-index.csv"):
        cid = record["case_id"]
        check(re.fullmatch(r"bb-[0-9a-f]{16}", cid) and cid not in ids, "Invalid case ID")
        ids.add(cid)
        number = by_id[record["workflow"]]
        template = templates[number]
        check(all(record[k] == template[k] for k in ("title", "domain", "split"))
              and template["domain"] in EXAMPLES and template["split"] in {"development", "evaluation"},
              "Inconsistent template for " + cid)
        check(re.fullmatch("[a-z0-9-]+", template["id"]) and re.match(r"^[A-Za-z0-9]", template["title"])
              and not re.search(r"[\r\n]|[a-f0-9]{64}", template["title"]), "Unexpected title")
        inputs, required = int(record["inputs"]), int(record["required_checks"])
        check(inputs > 0 and required > 0, "Invalid case counts")
        cases.append((cid, number, inputs, required))
        by_template[number] += 1
        checks[number] += required
    for i, template in enumerate(templates):
        check(by_template[i] == template["count"] and checks[i] == int(workflows[i]["required_checks"]),
              "Inconsistent counts for " + template["id"])
    check(len(cases) == totals["cases"] == 10000 and sum(row[2] for row in cases) == totals["inputs"] == 42135
          and sum(checks.values()) == totals["required_checks"] == 73530, "Unexpected bank totals")
    split = Counter(templates[i]["split"] for _, i, _, _ in cases)
    check(split == totals["by_split"] == {"development": 2022, "evaluation": 7978}
          and Counter(t["split"] for t in templates) == totals["template_splits"], "Unexpected split")
    # Preserve original IDs, template numbers and source order in the internal catalogue.
    evaluation = [r for r in cases if templates[r[1]]["split"] == "evaluation"]
    check(len({r[1] for r in evaluation}) == 122 and sum(r[2] for r in evaluation) == 34633
          and sum(r[3] for r in evaluation) == 59330, "Unexpected evaluation totals")
    index = io.StringIO(newline="")
    writer = csv.writer(index, lineterminator="\n")
    writer.writerow(FIELDS)
    for cid, number, inputs, required in evaluation:
        template = templates[number]
        writer.writerow((cid, template["domain"], template["id"], template["title"],
                         template["split"], inputs, required))
    development = {r["case_id"]: (r["domain"], r["workflow"]) for r in read_csv(source / "development-order.csv")}
    lookup = {row[0]: row for row in cases}
    samples, packages = [], {}
    with zipfile.ZipFile(root / "business-bench-10000-inputs.zip") as archive:
        for domain, (cid, workflow) in EXAMPLES.items():
            _, i, inputs, required = lookup[cid]
            template = templates[i]
            check(development.get(cid) == (domain, workflow) and template["domain"] == domain
                  and template["id"] == workflow and template["split"] == "development",
                  "Refusing to export non-development case")
            packages[cid], request, filenames = sample_zip(archive, cid, inputs)
            samples.append(dict(id=cid, template=i, request=request, files=filenames, checks=required))
    catalogue = dict(cases=cases, templates=templates, samples=samples, requests=865)
    (PUBLIC / "case-samples").mkdir(exist_ok=True)
    for cid, data in packages.items():
        (PUBLIC / "case-samples" / (cid + ".zip")).write_bytes(data)
    (PUBLIC / "case-index.csv").write_bytes(index.getvalue().encode("utf-8"))
    (SITE / "src/data/case-catalogue.json").write_text(
        json.dumps(catalogue, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(evaluation), "evaluation cases in the CSV,", len(cases), "cases in the catalogue,",
          len(samples), "development ZIPs")


if __name__ == "__main__":
    export(Path(sys.argv[1]) if len(sys.argv) > 1 else SITE.parents[1])
