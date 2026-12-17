"""Independent refitting sensitivity analysis on the historical CSV files. Requires only NumPy."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

DRAWS = 2000
SEED = 161226


def read(folder, name):
    with (folder / (name + ".csv")).open(newline="") as f:
        return list(csv.DictReader(f))


def bootstrap(families, rng):
    groups, codes = np.unique(families, return_inverse=True)
    for _ in range(DRAWS):
        pick = rng.integers(len(groups), size=len(groups))
        yield np.repeat(np.arange(len(codes)), np.bincount(pick, minlength=len(groups))[codes])


def estimate(X, y, S, train):
    # Independently written penalized logistic fit. Duplicate families stay in the same fold.
    avg = X[train].mean(axis=0)
    sd = X[train].std(axis=0)
    x = (X - avg) / np.where(sd < 1e-10, 1, sd)
    x[:, sd < 1e-10] = 0
    design = np.column_stack([S, x])
    penalty = np.zeros(design.shape[1])
    penalty[S.shape[1] :] = 8
    matrix = design[train]
    target = y[train]
    single = ((S[train].T @ target) == 0) | ((S[train].T @ (1 - target)) == 0)
    if single.any():
        anchor = np.eye(design.shape[1])[: S.shape[1]][single]
        matrix = np.vstack([matrix, anchor, anchor])
        target = np.r_[target, np.zeros(len(anchor)), np.ones(len(anchor))]
    coef = np.zeros(design.shape[1])
    for _ in range(50):
        prob = 1 / (1 + np.exp(-np.clip(matrix @ coef, -30, 30)))
        slope = matrix.T @ (target - prob) - penalty * coef
        hessian = matrix.T @ (matrix * (prob * (1 - prob))[:, None]) + np.diag(penalty)
        delta = np.linalg.solve(hessian, slope)
        coef += delta
        if np.max(np.abs(delta)) < 1e-8:
            break
    else:
        raise RuntimeError("Logistic refit did not converge")
    return 1 / (1 + np.exp(-np.clip(design[~train] @ coef, -30, 30)))


def text_fit(idx, fold, y, S, X):
    y, fold, S, X = y[idx], fold[idx], S[idx], X[idx]
    pred = np.empty((len(y), 4))
    for j in range(5):
        train = fold != j
        assert train.any() and (~train).any()
        pred[~train, 0] = S[~train] @ ((S[train].T @ y[train]) / S[train].sum(axis=0))
        for i, columns in enumerate((1, 2, X.shape[1]), 1):
            pred[~train, i] = estimate(X[:, :columns], y, S, train)
    loss = ((pred - y[:, None]) ** 2).mean(axis=0)
    return pred, [1 - loss[2] / loss[0], 1 - loss[2] / loss[1], 1 - loss[3] / loss[2]]


def desk_fit(idx, a, b):
    earlier = a[idx]
    y = b[idx]
    rate = earlier.mean()
    hist = (earlier + rate) / 2
    return 1 - np.mean((hist - y) ** 2) / np.mean((rate - y) ** 2)


def report(point, values):
    return {"original": float(point), "interval": np.quantile(values, [0.025, 0.975]).tolist()}


def main():
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Output directory from historical.py")
    folder = parser.parse_args().folder
    rng = np.random.default_rng(SEED)
    metrics = json.loads((folder / "metrics.json").read_text())
    info = {r["task"]: r for r in read(folder, "inputs")}
    prior = {r["task"]: r for r in read(folder, "task-history")}
    desk = read(folder, "forward")
    a = np.array([int(prior[r["task"]]["sep16_failures"]) / 6 for r in desk])
    b = np.array([int(r["failure"]) for r in desk])
    original = desk_fit(np.arange(len(a)), a, b)
    assert abs(original - metrics["forward"]["results"]["history"]["skill"]) < 1e-10
    replicates = [desk_fit(idx, a, b) for idx in bootstrap([info[r["task"]]["family"] for r in desk], rng)]
    out = {"draws": DRAWS, "seed": SEED, "desk_history_vs_earlier_mean": report(original, replicates)}
    text = read(folder, "text-folds")
    tasks = [r["task"] for r in text]
    y = np.array([int(r["failure"]) for r in text], float)
    fold = np.array([int(r["fold"]) for r in text])
    systems = np.array([r["system"] for r in text])
    S = (systems[:, None] == np.unique(systems)).astype(float)
    length = np.log1p([int(info[t]["prompt_bytes"]) for t in tasks])
    history = np.array(
        [(int(prior[t]["sep16_failures"]) + int(prior[t]["sep28_failures"])) / 15 for t in tasks]
    )
    features = list(next(iter(info.values())))[6:]
    assert len(features) == 23 and features[0] == "bytes"
    data = np.log1p([[float(info[t][k]) for k in features] for t in tasks])
    X = np.column_stack([length, history, data])
    expected = np.array(
        [[float(r[k]) for k in ["base", "length", "length_history", "length_history_inputs"]] for r in text]
    )
    pred, full = text_fit(np.arange(len(y)), fold, y, S, X)
    out["max_probability_difference"] = float(np.max(np.abs(pred - expected)))
    assert out["max_probability_difference"] < 1e-8
    values = np.array(
        [text_fit(idx, fold, y, S, X)[1] for idx in bootstrap([info[t]["family"] for t in tasks], rng)]
    )
    for i, k in enumerate(
        ["length_history_vs_model_rate", "length_history_vs_length", "add_23_to_length_history"]
    ):
        out[k] = report(full[i], values[:, i])
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
