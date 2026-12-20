"""Extract private, input-only risk tables without touching the frozen pilot manifests."""

import argparse
import hashlib
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from bank import HERE, digest, require, table, tree, write_csv
from risk_inputs import RISK, measure


def pins(bank):
    return dict(
        bank=digest(bank / "bank.csv"),
        cases=digest(bank / "ready/cases.csv"),
        extractor=digest(HERE / "risk_inputs.py"),
        builder=digest(HERE / "risk_bank.py"),
    )


def build(job):
    bank, name, source, request = job
    folder = bank / "cases" / name
    text = (folder / "request.md").read_bytes()
    require(
        tree(folder / "workspace") == source
        and request in {hashlib.sha256(s).hexdigest() for s in (text, text.strip())},
        "Input drift " + name,
    )
    rates, support = measure(text.decode(), folder / "workspace")
    return dict(case=name, **rates, **{"n_" + k: v for k, v in support.items()})


def manifest(bank):
    entries = table(bank / "bank.csv")
    ready = table(bank / "ready/cases.csv")
    names = {r["case"]: r["workflow"] for r in entries}
    require(
        len(entries) == len(names) == len(ready)
        and names == {r["case"]: r["workflow"] for r in ready}
        and all(re.fullmatch("[a-z0-9-]+", s) for s in names),
        "Invalid bank",
    )
    return entries, ready


def load(bank, dest):
    info = json.loads((dest / "manifest.json").read_text())
    require(info == dict(**pins(bank), data=digest(dest / "risk.csv")), "Risk table, code or inputs changed")
    features = table(dest / "risk.csv")
    expected, _ = manifest(bank)
    require([r["case"] for r in features] == [r["case"] for r in expected], "Risk table misaligned")
    for r in features:
        for k in RISK:
            x, n = float(r[k]), int(r["n_" + k])
            require(0 <= x <= 1 and n >= 0 and (n or x == 0), "Invalid risk or support")
    return {r["case"]: r for r in features}


def coverage(ready, features):
    result = {}
    for stage in sorted({r["stage"] for r in ready} | {"all"}):
        groups = {}
        for row in ready:
            if stage in ("all", row["stage"]):
                groups.setdefault(row["workflow"], []).append(features[row["case"]])
        changed = {}
        for t, rows in groups.items():
            changed[t] = [k for k in RISK if len({float(r[k]) for r in rows if int(r["n_" + k])}) > 1]
        result[stage] = dict(
            cases=sum(map(len, groups.values())),
            workflows=len(groups),
            varying=sum(bool(v) for v in changed.values()),
            varying_workflows={k: sum(k in v for v in changed.values()) for k in RISK},
            supported_cases={
                k: sum(int(r["n_" + k]) > 0 for rows in groups.values() for r in rows) for k in RISK
            },
        )
    return result


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bank", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    entries, ready = manifest(a.bank)
    snapshot = pins(a.bank)
    jobs = ((a.bank, r["case"], r["input_sha256"], r["request_sha256"]) for r in entries)
    with ProcessPoolExecutor(a.workers) as pool:
        results = list(pool.map(build, jobs, chunksize=12))
    require(snapshot == pins(a.bank), "Bank changed while extracting")
    a.output.mkdir(mode=0o700, parents=True)
    write_csv(a.output / "risk.csv", results)
    (a.output / "manifest.json").write_text(
        json.dumps(dict(**snapshot, data=digest(a.output / "risk.csv")), indent=2)
    )
    summary = coverage(ready, load(a.bank, a.output))
    (a.output / "coverage.json").write_text(json.dumps(summary, indent=2))
    print(summary["all"])


if __name__ == "__main__":
    main()
