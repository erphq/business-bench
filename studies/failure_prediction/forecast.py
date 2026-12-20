"""Known-workflow forecasts, frozen before collection. Never fit on confirmation outcomes."""

import argparse
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import risk_bank
from bank import HERE, ROOT, difficulty, digest, require, table
from campaign import read_records, sha
from prepare_cases import FEATURES, SIMPLE
from risk_inputs import RISK

METHODS = ("system", "history", "size", "model")
AUDIT_METHODS = (*METHODS, "context", "audit")
RULE = dict(skill=0.10, alpha=0.05, draws=10000, seed=221214, review_fraction=0.20)


def fingerprint():
    return {
        p.name: digest(p)
        for p in [
            HERE / "forecast.py",
            HERE / "risk_inputs.py",
            HERE / "risk_bank.py",
            HERE / "prepare_cases.py",
            HERE / "campaign.py",
            HERE / "rehearsal-inputs.sha256",
            ROOT / "bench/difficulty.py",
            ROOT / "bench/grade.py",
        ]
    }


def key(row):
    return row["case"], row["system"], row["rep"]


def utc(s):
    t = datetime.fromisoformat(s)
    require(t.tzinfo is not None, "Missing UTC offset")
    return t.astimezone(timezone.utc)


def check_outcomes(matrix, observed, after=None):
    rows = {key(r): r for r in matrix["entries"]}
    require(
        len(rows) == len(matrix["entries"]) == len(observed) and set(rows) == set(map(key, observed)),
        "Missing, unexpected or duplicate attempt",
    )
    for r in observed:
        require(all(r.get(k) == v for k, v in rows[key(r)].items()), "Changed attempt identity")
        require(
            r["status"] in ("pass", "fail", "cutoff", "format", "timeout")
            and r["failure"] == int(r["status"] != "pass"),
            "Invalid or ungraded outcome",
        )
        if after is not None:
            require(utc(r["started"]) > utc(after), "Prediction recorded after start")


def annotated(matrix, bank, rows, risks=None):
    f = bank / "ready/cases.csv"
    require(digest(f) == matrix["features"] and digest(bank / "bank.csv") == matrix["bank"], "Changed inputs")
    features = {r["case"]: r for r in table(f)}
    out = []
    for r in rows:
        data = features[r["case"]]
        require(data["workflow"] == r["workflow"], "Wrong case assignment")
        item = dict(r, **{k: data[k] for k in (*FEATURES, "split", "family")})
        if risks is not None:
            item["prompt_bytes"] = data["prompt_bytes"] if matrix["track"] == "text" else 0
            risk = risks[r["case"]]
            for k in RISK:
                item[k] = float(risk[k]) if int(risk["n_" + k]) else None
        out.append(item)
    return out


def deviations(values, idx, n):
    """Train-only within-workflow differences. Missing values and unsupported slopes contribute zero."""
    raw = np.asarray(values, dtype=float)
    require((np.isnan(raw) | ((raw >= 0) & (raw <= 1))).all(), "Invalid measurement")
    result = np.zeros_like(raw)
    for i in np.unique(idx):
        train = raw[:n][idx[:n] == i]
        count = np.isfinite(train).sum(axis=0)
        mean = np.nansum(train, axis=0) / np.maximum(1, count)
        centered = np.nan_to_num(raw[idx == i] - mean)
        centered[:, count < 2] = 0
        result[idx == i] = centered
    scale = result[:n].std(axis=0)
    result[:, scale < 1e-8] = 0
    # A rare contrast must not get an arbitrarily large weight.
    return np.clip(result / np.maximum(0.05, scale), -3, 3)


def fit(rows, targets, enhanced=False):
    """Regularized logistic mixed effects (MAP), shared slopes on within-workflow variation."""
    require(rows and targets, "Empty split")
    systems = sorted({r["system"] for r in rows})
    workflows = sorted({r["workflow"] for r in rows})
    s = {name: i for i, name in enumerate(systems)}
    w = {name: i for i, name in enumerate(workflows)}
    require(all(r["system"] in s and r["workflow"] in w for r in targets), "Unknown system or workflow")
    both = rows + targets
    idx = np.array([w[r["workflow"]] for r in both])
    sid = np.array([s[r["system"]] for r in both])
    n = len(rows)
    y = np.array([r["failure"] for r in rows], float)
    raw = np.log1p(np.array([[float(r[k]) for k in FEATURES] for r in both]))
    require(np.isfinite(raw).all(), "Non-finite features")
    centered = raw.copy()
    for i in w.values():
        centered[idx == i] -= raw[:n][idx[:n] == i].mean(axis=0)
    scale = centered[:n].std(axis=0)
    x = np.clip(centered / np.where(scale > 1e-8, scale, 1), -5, 5)
    x[:, scale <= 1e-8] = 0
    # The design's workload categories are known before the run. No answer or check metadata.
    S = np.eye(len(s))[sid]
    H = np.eye(len(w))[idx]
    J = np.eye(len(w) * len(s))[idx * len(s) + sid]
    ps = {}
    ps["system"] = S @ ((S[:n].T @ y + 0.5) / (S[:n].sum(axis=0) + 1))
    shared = H / np.sqrt(2)
    interaction = J / np.sqrt(6)
    designs = {
        k: x[:, :count] / np.sqrt(8)
        for k, count in [("history", 0), ("size", len(SIMPLE)), ("model", len(FEATURES))]
    }
    if enhanced:
        length = np.log1p([float(r["prompt_bytes"]) for r in both])
        require(np.isfinite(length).all(), "Invalid prompt length")
        for i in w.values():
            length[idx == i] -= length[:n][idx[:n] == i].mean()
        length = np.clip(length / max(0.01, length[:n].std()), -3, 3)
        if length[:n].std() < 1e-8:
            length[:] = 0
        context = np.column_stack([designs["size"], length / np.sqrt(8)])
        risks = deviations([[r[k] for k in RISK] for r in both], idx, n)
        designs.update(context=context, audit=np.hstack([context, risks / np.sqrt(32)]))
    for label, design in designs.items():
        # Regularize workflow and feature effects. Two pseudo-observations stabilize each system intercept.
        X = np.hstack([shared, interaction, design])
        anchors = np.eye(len(s))
        beta = difficulty.fit(
            np.vstack([S[:n], anchors, anchors]),
            np.vstack([X[:n], np.zeros((2 * len(s), X.shape[1]))]),
            np.r_[y, np.zeros(len(s)), np.ones(len(s))],
        )
        logits = np.hstack([S, -X]) @ beta
        ps[label] = 1 / (1 + np.exp(-np.clip(logits, -25, 25)))
    return [{m: float(p[i + n]) for m, p in ps.items()} for i in range(len(targets))]


def losses(rows, predictions, methods=METHODS):
    by = defaultdict(list)
    for r, p in zip(rows, predictions, strict=True):
        by[(r["workflow"], r["system"])].append([(p[m] - r["failure"]) ** 2 for m in methods])
    return {k: np.mean(v, axis=0) for k, v in by.items()}


def choose(rows, enhanced=False):
    train = [r for r in rows if r["split"] == "training"]
    valid = [r for r in rows if r["split"] == "validation"]
    require(not {r["parent"] for r in train} & {r["parent"] for r in valid}, "Hold related examples together")
    methods = AUDIT_METHODS if enhanced else METHODS
    pred = fit(train, valid, enhanced)
    result = losses(valid, pred, methods)
    scores = dict(zip(methods, np.mean(list(result.values()), axis=0).tolist()))
    return min(methods[:-1], key=scores.get), scores


def summary(rows, predictions, baseline, rule=RULE, enhanced=False, methods=None):
    """Equal workflow and system weights, family bootstrap and joint within-task permutation."""
    methods = methods or (AUDIT_METHODS if enhanced else METHODS)
    candidate = methods[-1]
    require(baseline in methods[:-1], "Bad comparator")
    loss = losses(rows, predictions, methods)
    means = dict(zip(methods, np.mean(list(loss.values()), axis=0).tolist()))
    which = methods.index(baseline)
    fam = {r["workflow"]: r["family"] for r in rows}
    groups = sorted(set(fam.values()))
    require(len(groups) > 1, "Requires multiple independent workflow families")
    num = np.zeros((len(groups), 2))
    den = np.zeros(len(groups))
    for (t, _), v in loss.items():
        i = groups.index(fam[t])
        num[i] += v[[which, -1]]
        den[i] += 1
    rng = np.random.default_rng(rule["seed"])
    n = rule["draws"]
    picks = rng.integers(len(groups), size=(n, len(groups)))
    boot = num[picks].sum(axis=1) / den[picks].sum(axis=1)[:, None]
    alpha = rule["alpha"]
    ci = None
    skill = None
    if means[baseline] > 0:
        skill = 1 - means[candidate] / means[baseline]
        if (boot[:, 0] > 0).all():
            ci = np.quantile(1 - boot[:, 1] / boot[:, 0], [alpha / 2, 1 - alpha / 2]).tolist()
    # Replicates stay grouped and each permutation is shared across systems.
    panel = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    buckets = defaultdict(list)
    for r, p in zip(rows, predictions, strict=True):
        q = p[candidate]
        require(all(np.isfinite(p[k]) and 0 <= p[k] <= 1 for k in methods), "Invalid probability")
        panel[r["workflow"]][r["case"]][r["system"]].append((q, r["failure"], p[baseline]))
        buckets[min(int(q * 10), 9)].append((q, r["failure"], groups.index(r["family"])))
    score = np.zeros(n)
    reference = 0.0
    ranked = []
    for t, cases in sorted(panel.items()):
        data = np.array([[cs[k] for k in sorted(cs)] for c, cs in sorted(cases.items())])
        require(np.allclose(data[:, :, :, 0], data[:, :, 0:1, 0]), "Changed risk across repeated trials")
        q = data[:, :, 0, 0]
        y = data[:, :, :, 1].mean(axis=2)
        reference += (q * y).mean()
        for start in range(0, n, 500):
            chunk = score[start : start + 500]
            order = rng.random((len(chunk), len(cases))).argsort(axis=1)
            chunk += np.mean(q[order] * y, axis=(1, 2))
        for case, cs in cases.items():
            for sysid, items in cs.items():
                ranked.append(
                    (items[0][0], items[0][2], sha([case, sysid]), sum(e[1] for e in items), len(items))
                )
    # Permuting probabilities leaves mean squared probability fixed, so compare only mean p*y.
    pvalue = float((1 + np.sum(score >= reference - 1e-12)) / (1 + n))
    calibration = []
    for i, values in sorted(buckets.items()):
        q, y, labels = np.asarray(values).T
        size = np.bincount(labels.astype(int), minlength=len(groups))
        failures = np.bincount(labels.astype(int), weights=y, minlength=len(groups))
        use = size[picks].sum(axis=1)
        rates = failures[picks].sum(axis=1)[use > 0] / use[use > 0]
        interval = (
            np.quantile(rates, [alpha / 2, 1 - alpha / 2]).tolist() if np.count_nonzero(size) > 1 else None
        )
        calibration.append(
            dict(
                bin=i,
                n=len(values),
                families=int(np.count_nonzero(size)),
                mean_probability=float(q.mean()),
                failure_frequency=float(y.mean()),
                interval=interval,
            )
        )

    def route(index):
        k = int(len(ranked) * rule["review_fraction"])
        ordered = sorted(ranked, key=lambda x: (-x[index], x[2]))
        total = sum(r[3] for r in ranked)
        captured = sum(r[3] for r in ordered[:k])
        left = sum(r[4] for r in ordered[k:])
        return dict(
            reviewed=k,
            decisions=len(ordered),
            caught=captured,
            failures=total,
            recall=captured / total if total else None,
            remaining_failure_rate=(total - captured) / left if left else None,
        )

    return dict(
        n=len(rows),
        families=len(groups),
        brier=means,
        candidate=candidate,
        baseline=baseline,
        skill=skill,
        interval=ci,
        permutation_p=pvalue,
        calibration=calibration,
        model_review=route(0),
        baseline_review=route(1),
        meets_target=bool(ci and ci[0] > 0 and skill >= rule["skill"] and pvalue < alpha),
    )


def verify(path, matrix):
    packet = json.loads(path.read_text())
    require(packet["sha256"] == sha(packet["record"]), "Prediction commitment changed")
    record = packet["record"]
    require(
        record["matrix"] == sha(matrix) and record["code"] == fingerprint() and record["rule"] == RULE,
        "Scoring code, matrix or rule changed",
    )
    require(len(record["predictions"]) == len(matrix["entries"]), "Incomplete forecasts")
    return record


def read_matrix(folder):
    return json.loads((folder / "matrix.json").read_text())


def outcomes(folder, matrix, after=None):
    data = read_records(folder / "outcomes.jsonl")
    check_outcomes(matrix, data, after)
    return [dict(x) for x in sorted(data, key=key)]


def register(a):
    target = read_matrix(a.test)
    require(
        target["stage"] == "confirmation" and target["bank"] != digest(a.bank / "bank.csv"),
        "Need a separate confirmation bank",
    )
    require(
        not any((a.test / k).exists() for k in ["private", "outcomes.jsonl"]), "Confirmation already started"
    )
    dev = []
    training = []
    require(bool(a.risk_bank) == bool(a.future_risk), "Supply both risk tables together")
    enhanced = bool(a.risk_bank)
    risks = risk_bank.load(a.bank, a.risk_bank) if enhanced else None
    future = risk_bank.load(a.future, a.future_risk) if enhanced else None
    for folder, stage in [(a.pilot, "pilot"), (a.expansion, "expansion")]:
        matrix = read_matrix(folder)
        require(
            matrix["stage"] == stage
            and all(matrix[k] == target[k] for k in ("track", "systems", "reps", "grader", "parser")),
            "Incompatible development panel",
        )
        dev.extend(annotated(matrix, a.bank, outcomes(folder, matrix), risks))
        training.append(digest(folder / "outcomes.jsonl"))
    for field in ("case", "input_sha256", "solution_sha256"):
        require(
            not {x[field] for x in table(a.bank / "bank.csv")}
            & {x[field] for x in table(a.future / "bank.csv")},
            "Reused development " + field,
        )
    require(
        not set((HERE / "rehearsal-inputs.sha256").read_text().splitlines())
        & {x["input_sha256"] for x in table(a.future / "bank.csv")},
        "Rehearsal inputs cannot confirm forecasts",
    )
    require(len({key(r) for r in dev}) == len(dev), "Duplicate development attempts")
    targets = annotated(target, a.future, sorted(target["entries"], key=key), future)
    best, validation = choose(dev, enhanced)
    predictions = fit(dev, targets, enhanced)
    record = dict(
        matrix=sha(target),
        training=training,
        risk_tables=[digest(d / "manifest.json") for d in (a.risk_bank, a.future_risk)] if enhanced else [],
        code=fingerprint(),
        validation=validation,
        baseline=best,
        predictions=predictions,
        registered=datetime.now(timezone.utc).isoformat(),
        rule=RULE,
    )
    with a.registration.open("x") as f:
        json.dump(dict(record=record, sha256=sha(record)), f, allow_nan=False)
    print("Publish this commitment before collection", sha(record))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("register", "score"))
    ap.add_argument("test", type=Path)
    ap.add_argument("future", type=Path)
    ap.add_argument("registration", type=Path)
    ap.add_argument("--pilot", type=Path)
    ap.add_argument("--expansion", type=Path)
    ap.add_argument("--bank", type=Path)
    ap.add_argument("--risk-bank", type=Path, help="Opt in to audit forecasts with development risk table")
    ap.add_argument("--future-risk", type=Path, help="Matching confirmation risk table")
    a = ap.parse_args()
    if a.action == "register":
        require(a.pilot and a.expansion and a.bank, "Supply development outcomes and bank")
        register(a)
    else:
        m = read_matrix(a.test)
        r = verify(a.registration, m)
        obs = annotated(m, a.future, outcomes(a.test, m, r["registered"]))
        report = summary(obs, r["predictions"], r["baseline"], enhanced=bool(r.get("risk_tables")))
        with (a.test / "evaluation.json").open("x") as f:
            json.dump(report, f, indent=2, allow_nan=False)
        print(report)


if __name__ == "__main__":
    main()
