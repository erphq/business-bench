"""Exploratory transfer to new configurations. Does not collect answers or change existing pilot commitments."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import statistics

import history_sources as hs
import pilot_forecast as pf
from bank import HERE, ROOT, require, table, digest, load
from campaign import sha
from rehearse import verify, ADAPTERS
from rehearsal_lm import MODELS
from risk_inputs import RISK, measure

ARMS = {"text": tuple(MODELS), "workspace": tuple(ADAPTERS)}


def transfer(root, rows):
    """Estimate each method for the archive panel, then average within a track."""
    records = []
    for r in rows:
        d = root / "cases" / r["case"]
        vals, support = measure((d / "request.md").read_text(), d / "workspace")
        records.append(dict(r, **{k: vals[k] if support[k] else None for k in RISK}))
    hashes, sources, visible, _ = hs.original_inputs()
    measured = {t: measure(load(hs.DESK / t / "task.yaml")["ask"], hs.DESK / t / "workspace") for t in hashes}
    grouped = []
    for track in ARMS:
        archive, prompts = hs.text_rows(sources) if track == "text" else (hs.desk("sep28", sources), None)
        systems = sorted(set(r["system"] for r in archive))
        targets = [dict(r, system=s) for r in records if r["track"] == track for s in systems]
        all_probs = pf.predict(archive, visible, measured, prompts, targets)
        n = len(systems)
        for i in range(0, len(targets), n):
            r = targets[i]
            estimates = {k: statistics.mean(p[k] for p in all_probs[i : i + n]) for k in pf.METHODS}
            grouped.append(dict(track=track, case=r["case"], workflow=r["workflow"], **estimates))
    require(len(grouped) == len(rows), "Unknown track")
    return grouped


def four_system(rows, grades, rehearsal):
    """Center each archival forecast on its rehearsal mean, then use an intercept per new system."""
    expected = {(r["track"], r["case"], r["workflow"], s) for r in rehearsal for s in ARMS[r["track"]]}
    require(
        len(expected) == len(grades) == 198
        and expected == {(g["track"], g["case"], g["workflow"], g["system"]) for g in grades},
        "Incomplete rehearsal",
    )
    require(
        all(r["status"] in ("pass", "fail", "format", "cutoff", "context", "timeout") for r in grades),
        "Unresolved infrastructure",
    )
    require(
        len({r["case"] for r in rows}) == len(rows) == 396
        and Counter((r["track"], r["workflow"]) for r in rows)
        == Counter({(r["track"], r["workflow"]): 4 for r in rehearsal}),
        "Expected four new inputs per workflow",
    )
    require({r["case"] for r in rows}.isdisjoint({r["case"] for r in rehearsal}), "Reused case")
    attempts = []
    for track, systems in ARMS.items():
        reference = [r for r in rehearsal if r["track"] == track]
        means = {k: statistics.mean(r[k] for r in reference) for k in pf.METHODS}
        for system in systems:
            outcomes = [r for r in grades if r["system"] == system]
            models = set(r["model"] for r in outcomes)
            require(len(models) == 1, "A model changed within a run")
            rate = (sum(r["status"] != "pass" for r in outcomes) + 1) / (len(outcomes) + 2)
            for r in rows:
                if r["track"] != track:
                    continue
                forecasts = dict(rehearsal_rate=rate)
                for k in pf.METHODS:
                    forecasts[k] = min(0.999, max(0.001, rate + r[k] - means[k]))
                for rep in (1, 2):
                    attempts.append(
                        dict(
                            track=track,
                            system=system,
                            model=next(iter(models)),
                            case=r["case"],
                            workflow=r["workflow"],
                            rep=rep,
                            probabilities=forecasts,
                        )
                    )
    return attempts


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rehearsal", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--grades", type=Path)
    ap.add_argument("--bank", type=Path)
    a = ap.parse_args()
    os.umask(0o077)
    require(
        bool(a.bank) == bool(a.grades),
        "Supply both development bank and completed rehearsal grades, or neither",
    )
    rehearsal = transfer(a.rehearsal, verify(a.rehearsal))
    code = pf.fingerprint()
    for f in ("rehearse.py", "rehearsal_scores.py", "rehearsal_lm.py", "rehearsal_transfer.py"):
        code[f] = digest(HERE / f)
    for name in ADAPTERS:
        code[name] = digest(ROOT / "harnesses" / (name + ".sh"))
    record = dict(
        code=code,
        stage="rehearsal transfer",
        rehearsal=digest(a.rehearsal / "ready/cases.csv"),
        predictions=rehearsal,
    )
    if a.bank:
        features = a.bank / "ready/pilot.csv"
        rows = table(features)
        meta = {r["case"]: r["input_sha256"] for r in table(a.bank / "bank.csv")}
        require(
            set((HERE / "rehearsal-inputs.sha256").read_text().splitlines()).isdisjoint(
                {meta[r["case"]] for r in rows}
            ),
            "Reused rehearsal input",
        )
        attempts = four_system(transfer(a.bank, rows), table(a.grades), rehearsal)
        record.update(
            stage="separate four-system forecast",
            bank=digest(a.bank / "bank.csv"),
            features=digest(features),
            grades=digest(a.grades),
            predictions=attempts,
        )
    record["created"] = datetime.now(timezone.utc).isoformat()
    with a.output.open("x") as dest:
        json.dump(dict(sha256=sha(record), record=record), dest, allow_nan=False)
    print(record["stage"], len(record["predictions"]), sha(record))


if __name__ == "__main__":
    main()
