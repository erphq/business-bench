"""Retrospective diagnostics only. Never import published grades into the prospective study."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import forecast
import numpy as np
from bank import difficulty, require, write_csv
from history_sources import (
    ancillary,
    desk,
    family,
    fresh_overlap,
    original_inputs,
    prior_predictions,
    rate_error,
    text_rows,
)
from prepare_cases import FEATURES, SIMPLE

SEED = 221214
DRAWS = 10000


def frequency(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["task"]].append(r["failure"])
    return {t: float(np.mean(v)) for t, v in by.items()}


def forward(early, tasks):
    """New systems in the second campaign. No late system rates or outcomes available."""
    rates = frequency(early)
    require(
        set(tasks) == rates.keys() and set(Counter(r["task"] for r in early).values()) == {6},
        "Require six early observations per original task",
    )
    base = float(np.mean(list(rates.values())))
    # Same shrinkage as the earlier repeat-run rehearsal: six global pseudo-observations.
    return {t: {"base": base, "history": (base + rates[t]) / 2, "unsmoothed": rates[t]} for t in tasks}


def fold_ids(tasks, count=5):
    groups = sorted({family(t) for t in tasks}, key=lambda v: sha256(("bb-history-1/" + v).encode()).digest())
    which = {g: i % (count or len(groups)) for i, g in enumerate(groups)}
    return {t: which[family(t)] for t in tasks}


def logistic(S, raw, y, train, penalty=1):
    """Train-only normalization. Stabilize a system with no failures in a training fold."""
    mu, sd = raw[train].mean(0), raw[train].std(0)
    x = (raw - mu) / np.where(sd < 1e-10, 1, sd)
    x[:, sd < 1e-10] = 0
    labels = y[train]
    systems = S[train]
    degenerate = ((systems.T @ labels) == 0) | ((systems.T @ (1 - labels)) == 0)
    anchors = np.eye(S.shape[1])[degenerate]
    beta = difficulty.fit(
        np.vstack([systems, anchors, anchors]),
        np.vstack([x[train], np.zeros((2 * len(anchors), x.shape[1]))]),
        np.r_[labels, np.zeros(len(anchors)), np.ones(len(anchors))],
        l2=penalty,
    )
    return 1 / (1 + np.exp(-np.clip(np.hstack([S[~train], -x[~train]]) @ beta, -30, 30)))


def held_out(rows, visible, september, prompts=None, past=None, folds_count=5):
    """Each workflow family goes to a single test fold across systems and repetitions."""
    tasks = [r["task"] for r in rows]
    folds = fold_ids(tasks, folds_count)
    fold = np.array([folds[t] for t in tasks])
    systems = np.array([r["system"] for r in rows])
    S = (systems[:, None] == np.unique(systems)).astype(float)
    y = np.array([r["failure"] for r in rows], float)
    v = np.log1p([[visible[t][k] for k in FEATURES] for t in tasks])
    designs = {"size": v[:, : len(SIMPLE)], "inputs": v}
    if prompts:
        length = np.log1p([[prompts[t]["prompt_bytes"]] for t in tasks])
        designs["length"] = length
        if past:
            # Separate transfer diagnostic. Never give older grades to the cold-start models.
            history = np.array([[past[t]] for t in tasks])
            designs["desk_history"] = history
            designs["length_history"] = np.hstack([length, history])
            designs["length_history_inputs"] = np.hstack([length, history, v])
    pred = {k: np.full(len(rows), np.nan) for k in ["base", "september", *designs]}
    cols = [k for k in september[tasks[0]] if k != "category"]
    for j in sorted(set(fold)):
        train = fold != j
        require(
            train.any() and (~train).any() and (S[train].sum(0) > 0).all(), "Empty training system or fold"
        )
        pred["base"][~train] = S[~train] @ ((S[train].T @ y[train]) / S[train].sum(0))
        cats = sorted({september[t]["category"] for t, ok in zip(tasks, train) if ok})
        original = np.array([difficulty.raw_row(september[t], cols, cats) for t in tasks])
        pred["september"][~train] = logistic(S, original, y, train)
        for k, raw in designs.items():
            pred[k][~train] = logistic(S, raw, y, train, penalty=8)
    return [
        dict(**r, fold=int(fold[i]), **{k: float(a[i]) for k, a in pred.items()}) for i, r in enumerate(rows)
    ]


def repeat(rows, visible):
    """Exercise the actual known-workflow model at zero within-task variation."""

    def annotated(r):
        return dict(**r, workflow=r["task"], **visible[r["task"]])

    train = [annotated(r) for r in rows if r["rep"] < 3]
    test = [r for r in rows if r["rep"] == 3]
    p = forecast.fit(train, [annotated(r) for r in test])
    require(all(abs(a["history"] - a["model"]) < 1e-10 for a in p), "Unexpected within-task variation")
    return [
        dict(**r, base=a["system"], history=a["history"], model=a["model"])
        for r, a in zip(test, p, strict=True)
    ]


def compare(rows, keys, baseline="base"):
    """Paired, family-block bootstrap of fixed predictions, retaining all models together."""
    y = np.array([r["failure"] for r in rows])
    probs = np.array([[r[k] for k in [baseline, *keys]] for r in rows])
    require(np.all((0 <= probs) & (probs <= 1)) and set(y) <= {0, 1}, "Invalid forecast or label")
    loss = (probs - y[:, None]) ** 2
    groups = sorted({family(r["task"]) for r in rows})
    index = {g: i for i, g in enumerate(groups)}
    blocks = np.zeros((len(groups), len(keys) + 1))
    np.add.at(blocks, [index[family(r["task"])] for r in rows], loss)
    rng = np.random.default_rng(SEED)
    boot = np.concatenate(
        [blocks[rng.integers(len(groups), size=(500, len(groups)))].sum(1) for _ in range(DRAWS // 500)]
    )
    means = loss.mean(0)
    require(means[0] > 0 and (boot[:, 0] > 0).all(), "Undefined relative error")
    results = {}
    for i, k in enumerate(keys, 1):
        results[k] = {
            "brier": float(means[i]),
            "skill": float(1 - means[i] / means[0]),
            "interval": np.quantile(1 - boot[:, i] / boot[:, 0], [0.025, 0.975]).tolist(),
        }
    return {
        "attempts": len(rows),
        "failures": int(y.sum()),
        "tasks": len({r["task"] for r in rows}),
        "families": len(groups),
        "comparator": baseline,
        "brier": float(means[0]),
        "results": results,
    }


def transfer_check(early, late):
    """One-sided test of earlier vs later task risk. Permute whole families within family sizes."""
    a, b = frequency(early), frequency(late)
    groups = defaultdict(list)
    for t in sorted(a):
        groups[family(t)].append(t)
    rng = np.random.default_rng(SEED)
    null = np.zeros(DRAWS)
    observed = 0.0
    for size in sorted(set(map(len, groups.values()))):
        x = np.array([[a[t] for t in g] for g in groups.values() if len(g) == size])
        y = np.array([[b[t] for t in g] for g in groups.values() if len(g) == size])
        observed += float((x * y).sum())
        for i in range(0, DRAWS, 500):
            order = rng.random((500, len(x))).argsort(1)
            null[i : i + 500] += (x[order] * y).sum((1, 2))
    return (1 + int((null >= observed - 1e-12).sum())) / (1 + DRAWS)


def risk_table(early, late):
    failures = Counter(r["task"] for r in early if r["failure"])
    bands = []
    for n in range(7):
        group = [r for r in late if failures[r["task"]] == n]
        if group:
            bands.append(
                {
                    "earlier_failures": n,
                    "tasks": len({r["task"] for r in group}),
                    "attempts": len(group),
                    "failures": sum(r["failure"] for r in group),
                }
            )
    return bands


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--package", type=Path, help="Optional audited development package for exact input overlap"
    )
    a = parser.parse_args()
    require(__debug__, "Enable scorer assertions")
    hashes, sources, visible, sept = original_inputs()
    early, late = desk("sep16", sources), desk("sep28", sources)
    text, prompts = text_rows(sources)
    old = prior_predictions()
    fixed = forward(early, hashes)
    future = [dict(**r, **fixed[r["task"]]) for r in late]
    unique = held_out(late, visible, sept)
    web = held_out(text, visible, sept, prompts, frequency(early + late))
    desk_loo = held_out(late, visible, sept, folds_count=None)
    web_loo = held_out(text, visible, sept, prompts, frequency(early + late), folds_count=None)
    again = repeat(late, visible)
    keys = ["size", "september", "inputs"]
    timeouts = {r["task"] for r in early + late if r["timed_out"]}
    report = {
        "seed": SEED,
        "draws": DRAWS,
        "verified_separately": ancillary(),
        "matches": {
            "tasks": len(hashes),
            "files": sum(map(len, sources.values())),
            "sep16": len(early),
            "sep28": len(late),
            "text": len(text),
            "prompts": len(prompts),
            "website_status": Counter(r["status"] for r in text),
        },
        "forward": compare(future, ["history", "unsmoothed"]),
        "permutation_p": transfer_check(early, late),
        "earlier_failures": risk_table(early, late),
        "by_system": {
            s: compare([r for r in future if r["system"] == s], ["history"])
            for s in sorted({r["system"] for r in late})
        },
        "without_timeout_tasks": compare([r for r in future if r["task"] not in timeouts], ["history"]),
        "desk_unseen": compare(unique, keys),
        "desk_leave_family_out": compare(desk_loo, keys),
        "text_leave_family_out": compare(
            web_loo, [*keys, "length", "length_history", "length_history_inputs"]
        ),
        "text_folds": compare(
            web, [*keys, "length", "desk_history", "length_history", "length_history_inputs"]
        ),
        "text_vs_history": compare(web, ["length_history_inputs"], "length_history"),
        "text_vs_length": compare(web, ["length_history", "inputs", "september"], "length"),
        "text_without_cutoffs": compare(
            [r for r in web if r["status"] != "cutoff"], ["length_history", "inputs"], "length"
        ),
        "repeat": compare(again, ["history", "model"]),
        "registered": {
            "attempts": sum(c["attempts"] for c in old),
            "cells": len(old),
            "baseline": rate_error(old, "baseline_pass"),
            "forecast": rate_error(old, "predicted_pass"),
        },
    }
    bank = None
    if a.package:
        bank, report["development"] = fresh_overlap(a.package, hashes, prompts)
        for name, rows, methods in [
            ("desk", future, ["history"]),
            ("text", web, ["inputs", "length", "length_history"]),
        ]:
            report["development"][name] = compare([r for r in rows if r["task"] in bank], methods)
    out = a.output
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in [
        ("forward", future),
        ("desk-folds", unique),
        ("text-folds", web),
        ("desk-leave-family-out", desk_loo),
        ("text-leave-family-out", web_loo),
        ("repeat", again),
        ("registered", old),
    ]:
        write_csv(out / (name + ".csv"), rows)
    late_failures = Counter(r["task"] for r in late if r["failure"])
    text_failures = Counter(r["task"] for r in text if r["failure"])
    write_csv(
        out / "task-history.csv",
        [
            {
                "task": t,
                "family": family(t),
                "in_development": int(t in bank) if bank is not None else "",
                "sep16_failures": round(6 * fixed[t]["unsmoothed"]),
                "sep16_attempts": 6,
                "forecast_for_sep28": fixed[t]["history"],
                "sep28_failures": late_failures[t],
                "sep28_attempts": 9,
                "dec_failures": text_failures[t] if t in prompts else "",
                "dec_attempts": 7 if t in prompts else 0,
            }
            for t in sorted(hashes, key=lambda t: (-fixed[t]["history"], t))
        ],
    )
    write_csv(
        out / "inputs.csv",
        [
            dict(
                task=t,
                family=family(t),
                **h,
                prompt=prompts.get(t, {}).get("prompt_sha256", ""),
                prompt_bytes=prompts.get(t, {}).get("prompt_bytes", ""),
                **visible[t],
            )
            for t, h in hashes.items()
        ],
    )
    (out / "metrics.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
