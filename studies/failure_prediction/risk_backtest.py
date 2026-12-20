"""Historical diagnostic on unseen families. Each historical task has only one input draw."""

import argparse
import json
from pathlib import Path

import numpy as np
from bank import load, require
from historical import compare, fold_ids, logistic
from history_sources import DESK, desk, original_inputs, text_rows
from prepare_cases import FEATURES, SIMPLE
from risk_inputs import RISK, measure


def score(rows, visible, measures, prompts=None, folds=5):
    tasks = [r["task"] for r in rows]
    assign = fold_ids(tasks, folds)
    fold = np.array([assign[t] for t in tasks])
    systems = np.array([r["system"] for r in rows])
    S = (systems[:, None] == np.unique(systems)).astype(float)
    y = np.array([r["failure"] for r in rows])
    raw = np.log1p([[visible[t][k] for k in FEATURES] for t in tasks])
    context = raw[:, : len(SIMPLE)]
    if prompts:
        context = np.column_stack((context, np.log1p([prompts[t]["prompt_bytes"] for t in tasks])))
    values = np.array([[measures[t][0][k] if measures[t][1][k] else np.nan for k in RISK] for t in tasks])
    pred = [dict(r) for r in rows]
    for f in sorted(set(fold)):
        train = fold != f
        require(train.any() and (S[train].sum(0) > 0).all(), "Empty fold")
        # A separate cross-family analogue. A one-draw history has no within-task contrasts.
        train_rates = values[train]
        mu = np.nansum(train_rates, 0) / np.maximum(1, np.isfinite(train_rates).sum(0))
        audit = np.where(np.isfinite(values), values, mu)
        forecasts = {
            "base": S[~train] @ ((S[train].T @ y[train]) / S[train].sum(0)),
            "inputs": logistic(S, raw, y, train, penalty=8),
            "context": logistic(S, context, y, train, penalty=8),
            "audit": logistic(S, np.column_stack((context, audit)), y, train, penalty=32),
            "context32": logistic(S, context, y, train, penalty=32),
        }
        for name, ps in forecasts.items():
            for i, p in zip(np.where(~train)[0], ps, strict=True):
                pred[i][name] = float(p)
    return compare(pred, ["base", "context", "context32", "audit"], "inputs")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("report", type=Path)
    a = ap.parse_args()
    hashes, sources, visible, _ = original_inputs()
    measures = {t: measure(load(DESK / t / "task.yaml")["ask"], DESK / t / "workspace") for t in hashes}
    text, prompts = text_rows(sources)
    late = desk("sep28", sources)
    results = {
        k: score(data, visible, measures, prompt)
        for k, data, prompt in [("desk", late, None), ("text", text, prompts)]
    }
    with a.report.open("x") as f:
        json.dump(results, f, indent=2, allow_nan=False)
    print(json.dumps(results))


if __name__ == "__main__":
    main()
