"""Offline, exploratory forecasts for the development pilot. Never train on pilot receipts."""

import argparse
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import forecast
import historical
import history_sources as history
import numpy as np
import risk_bank
from bank import HERE, ROOT, digest, load, require
from campaign import jobs, routes, sha
from prepare_cases import FEATURES, SIMPLE
from risk_inputs import RISK, measure

# A fixed history prior. Each archive observation counts once, not once per new trial.
STRENGTH = 6
METHODS = ("system", "history", "original23", "context", "audit", "context_history", "audit_history")


def predict(archive, visible, measured, prompts, targets):
    """Cross-family transfer. Blend same-task history only after fitting the feature slopes."""
    tasks = [r["task"] for r in archive]
    systems = np.array([r["system"] for r in archive + targets])
    require(set(systems) <= set(systems[: len(tasks)]), "Unknown system")
    S = (systems[:, None] == np.unique(systems)).astype(float)
    y = np.array([r["failure"] for r in archive] + [0] * len(targets), float)
    new = [r["workflow"] for r in targets]
    folds = historical.fold_ids(tasks)
    require(set(new) <= set(tasks), "Workflow missing from archive")
    fold = np.array([folds[t] for t in tasks + new])
    rows = [visible[t] for t in tasks] + targets
    original = np.log1p([[float(r[k]) for k in FEATURES] for r in rows])
    context = original[:, : len(SIMPLE)]
    if prompts:
        lengths = [prompts[t]["prompt_bytes"] for t in tasks] + [int(r["prompt_bytes"]) for r in targets]
        context = np.column_stack([context, np.log1p(lengths)])
    risks = np.array(
        [[measured[t][0][k] if measured[t][1][k] else np.nan for k in RISK] for t in tasks]
        + [[r[k] for k in RISK] for r in targets],
        dtype=float,
    )
    by = defaultdict(list)
    for r in archive:
        by[r["task"], r["system"]].append(r["failure"])
    n = len(tasks)
    pred = [{} for _ in targets]
    for f in sorted(set(fold[n:])):
        tr = np.where(fold[:n] != f)[0]
        test = np.where(fold[n:] == f)[0] + n
        indices = np.r_[tr, test]
        train = indices < n
        systems_train = S[tr]
        require((systems_train.sum(0) > 0).all(), "Missing training system")
        baseline = S[test] @ ((systems_train.T @ y[tr]) / systems_train.sum(0))
        mean = np.nansum(risks[tr], axis=0) / np.maximum(1, np.isfinite(risks[tr]).sum(axis=0))
        audit = np.column_stack([context, np.where(np.isnan(risks), mean, risks)])

        # Drop unavailable rates. Restrict extrapolation to five training SDs.
        def fit(data, l2):
            data = data[indices].copy()
            mu, sd = data[train].mean(0), data[train].std(0)
            data[~train] = np.clip(data[~train], mu - 5 * sd, mu + 5 * sd)
            return historical.logistic(S[indices], data, y[indices], train, penalty=l2)

        estimates = dict(
            system=baseline, original23=fit(original, 8), context=fit(context, 32), audit=fit(audit, 32)
        )
        for i, j in enumerate(test):
            r = targets[j - n]
            observed = by[r["workflow"], r["system"]]
            require(observed, "Missing same-system history")
            p = {k: float(a[i]) for k, a in estimates.items()}
            for name, prior in [
                ("history", "system"),
                ("context_history", "context"),
                ("audit_history", "audit"),
            ]:
                p[name] = (STRENGTH * p[prior] + sum(observed)) / (STRENGTH + len(observed))
            require(all(np.isfinite(v) and 0 <= v <= 1 for v in p.values()), "Invalid forecast")
            pred[j - n] = p
    return pred


def fingerprint():
    return dict(
        **forecast.fingerprint(),
        **{
            name: digest(HERE / name) for name in ("pilot_forecast.py", "historical.py", "history_sources.py")
        },
    )


def register(bank, risks, study, path):
    matrix = forecast.read_matrix(study)
    require(matrix["stage"] == "pilot" and matrix["track"] in ("text", "workspace"), "Not a pilot plan")
    require(not any((study / p).exists() for p in ("private", "outcomes.jsonl")), "Pilot already started")
    entries, _, _ = jobs(bank, "pilot", matrix["track"], list(matrix["systems"]), matrix["reps"])
    require(entries == matrix["entries"], "Pilot panel changed")
    require(matrix["version"] == 1 and matrix["reps"] >= 1, "Invalid pilot plan")
    systems = list(matrix["systems"])
    config = (
        routes(systems)._pinned_arms()
        if matrix["track"] == "text"
        else {s: digest(ROOT / "harnesses" / (s + ".sh")) for s in systems}
    )
    require(
        matrix["systems"] == config
        and matrix["grader"] == digest(ROOT / "bench/grade.py")
        and matrix["parser"] == digest(ROOT / "studies/reliability22/pilot.py"),
        "Configuration changed",
    )
    targets = forecast.annotated(matrix, bank, sorted(entries, key=forecast.key), risk_bank.load(bank, risks))
    hashes, sources, visible, _ = history.original_inputs()
    measured = {
        t: measure(load(history.DESK / t / "task.yaml")["ask"], history.DESK / t / "workspace")
        for t in hashes
    }
    if matrix["track"] == "text":
        archive, prompts = history.text_rows(sources)
        require(
            not {r["prompt_sha256"] for r in targets} & {v["prompt_sha256"] for v in prompts.values()},
            "Reused prompt",
        )
    else:
        archive = history.desk("sep28", sources)
        prompts = None
    meta, _ = risk_bank.manifest(bank)
    require(
        not {r["input_sha256"] for r in meta} & {r["workspace"] for r in hashes.values()},
        "Reused historical inputs",
    )
    predictions = predict(archive, visible, measured, prompts, targets)
    paired = {}
    for row, p in zip(targets, predictions, strict=True):
        require(paired.setdefault((row["case"], row["system"]), p) == p, "Forecast changed between repeats")
    data = dict(
        matrix=sha(matrix),
        code=fingerprint(),
        risk=digest(risks / "manifest.json"),
        archival_rows=len(archive),
        history_strength=STRENGTH,
        track=matrix["track"],
        predictions=predictions,
        methods=list(METHODS),
        rule=forecast.RULE,
        registered=datetime.now(timezone.utc).isoformat(),
    )
    with path.open("x") as f:
        json.dump(dict(record=data, sha256=sha(data)), f, allow_nan=False)
    print(data["track"], len(entries), "planned attempts. Pilot commitment", sha(data))


def score(study, bank, path, commitment):
    matrix = forecast.read_matrix(study)
    packet = json.loads(path.read_text())
    data = packet["record"]
    require(
        sha(data) == packet["sha256"] == commitment
        and data["matrix"] == sha(matrix)
        and data["code"] == fingerprint()
        and matrix["stage"] == "pilot"
        and data["rule"] == forecast.RULE,
        "Pilot commitment mismatch",
    )
    obs = forecast.annotated(matrix, bank, forecast.outcomes(study, matrix, data["registered"]))
    require(len(data["predictions"]) == len(obs), "Incomplete predictions")
    report = {"exploratory": True, "commitment": commitment}
    for candidate, baseline in [("context_history", "history"), ("audit_history", "context_history")]:
        methods = tuple(k for k in METHODS if k != candidate) + (candidate,)
        result = forecast.summary(obs, data["predictions"], baseline, methods=methods)
        result.pop("meets_target")
        report[candidate] = result
    with (study / "pilot-comparison.json").open("x") as f:
        json.dump(report, f, indent=2, allow_nan=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("register", "score"))
    for k in ("bank", "study", "registration"):
        parser.add_argument(k, type=Path)
    parser.add_argument("--risks", type=Path)
    parser.add_argument("--commitment")
    a = parser.parse_args()
    os.umask(0o077)
    if a.action == "register":
        require(a.risks, "Supply risk table")
        register(a.bank, a.risks, a.study, a.registration)
    else:
        require(a.commitment, "Supply the pre-run digest")
        score(a.study, a.bank, a.registration, a.commitment)


if __name__ == "__main__":
    main()
