"""Paired stress effects, blinded review selection and development-only power sensitivity."""

import argparse
import json
import secrets
from collections import defaultdict
from pathlib import Path

import numpy as np
import risk_bank
from bank import require, table, write_csv
from forecast import annotated, choose, fit, outcomes, read_matrix


def paired(rows, metadata):
    lookup = {(r["case"], r["system"], r["rep"]): r["failure"] for r in rows}
    require(len(lookup) == len(rows), "Repeated stress observations")
    pairs = []
    for r in rows:
        if r["case"] == r["parent"]:
            continue
        key = r["parent"], r["system"], r["rep"]
        require(key in lookup, "Missing baseline")
        d = metadata[r["case"]]
        require(
            d["pair"] in ("same solution", "same draw") and d["parent"] == r["parent"], "Unmatched comparison"
        )
        pairs.append(
            dict(
                case=r["case"],
                parent=r["parent"],
                system=r["system"],
                rep=r["rep"],
                workflow=r["workflow"],
                kind=d["kind"],
                setting=d["setting"],
                baseline_failure=lookup[key],
                variant_failure=r["failure"],
                change=r["failure"] - lookup[key],
            )
        )
    return pairs


def select_review(rows, n):
    """Export a private sampling key separately. Reviewers see only deidentified bundles."""
    groups = defaultdict(list)
    for r in rows:
        groups[(r["system"], r["workflow"], r["failure"])].append(r)
    rng = secrets.SystemRandom()
    chosen = []
    for group in groups.values():
        count = min(n, len(group))
        for r in rng.sample(group, count):
            chosen.append(
                dict(
                    review_id=secrets.token_hex(12),
                    case=r["case"],
                    system=r["system"],
                    rep=r["rep"],
                    workflow=r["workflow"],
                    verdict=r["failure"],
                    weight=len(group) / count,
                )
            )
    rng.shuffle(chosen)
    return chosen


def adjudicated(sample, labels):
    truth = {r["review_id"]: r["human_verdict"] for r in labels}
    require(
        len(truth) == len(labels) == len(sample) and set(truth) == {r["review_id"] for r in sample},
        "Incomplete review",
    )
    counts = defaultdict(float)
    for r in sample:
        label = truth[r["review_id"]]
        require(label in ("pass", "fail", "ambiguous"), "Invalid review label")
        counts[label, str(r["verdict"])] += float(r["weight"])

    def rate(label, bad):
        den = counts[label, "0"] + counts[label, "1"]
        return counts[label, bad] / den if den else None

    return dict(
        false_accept_rate=rate("fail", "0"),
        false_reject_rate=rate("pass", "1"),
        ambiguous_weight=counts["ambiguous", "0"] + counts["ambiguous", "1"],
    )


def power(dev, draws=2000, enhanced=False):
    """Planning only. Resample whole workflow families, then paired cases, including repeats."""
    baseline, validation = choose(dev, enhanced)
    train = [r for r in dev if r["split"] == "training"]
    val = [r for r in dev if r["split"] == "validation"]
    probabilities = fit(train, val, enhanced)
    family = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r, p in zip(val, probabilities, strict=True):
        b = (p[baseline] - r["failure"]) ** 2
        m = (p["audit" if enhanced else "model"] - r["failure"]) ** 2
        family[r["family"]][r["workflow"]][r["case"]].append(b - m)
    require(len(family) > 1 and validation[baseline] > 0, "Insufficient validation data")
    rng = np.random.default_rng(502)
    candidates = []
    # Center the empirical paired differences at an assumed 15% skill. A normal
    # approximation screens sample sizes. This is not the final bootstrap test.
    for n in (4, 8, 16, 32, 64):
        samples = []
        for group in family.values():
            tasks = []
            for cases in group.values():
                z = np.array([np.mean(x) for x in cases.values()])
                tasks.append(rng.choice(z, (draws, n)).mean(axis=1))
            samples.append(np.mean(tasks, axis=0))
        values = np.asarray(samples)
        sims = values[rng.integers(len(values), size=(len(values), draws)), np.arange(draws)].mean(axis=0)
        se = float(sims.std(ddof=1))
        delta = (sims - sims.mean()) + 0.15 * validation[baseline]
        candidates.append(
            dict(
                cases_per_workflow=n,
                assumed_skill=0.15,
                standard_error=se,
                estimated_probability=float(
                    ((delta >= 0.10 * validation[baseline]) & (delta > 1.96 * se)).mean()
                )
                if se
                else None,
            )
        )
    return dict(
        baseline=baseline,
        validation_brier=validation,
        families=len(family),
        warning="Sensitivity analysis only. Excludes the permutation criterion. Review variability before choosing the sample size.",
        scenarios=candidates,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("stress", "review", "audit", "power"))
    ap.add_argument("study", type=Path)
    ap.add_argument("--bank", type=Path)
    ap.add_argument("--expansion", type=Path)
    ap.add_argument("--risk-bank", type=Path)
    a = ap.parse_args()
    matrix = read_matrix(a.study)
    rows = outcomes(a.study, matrix)
    if a.action == "stress":
        require(matrix["stage"] == "stress" and a.bank, "Supply a stress study and its bank")
        pairs = paired(rows, {x["case"]: x for x in table(a.bank / "bank.csv")})
        write_csv(a.study / "paired.csv", pairs)
    elif a.action == "review":
        sample = select_review(rows, 1)
        folder = a.study / "review"
        folder.mkdir(mode=0o700)
        write_csv(folder / "private-key.csv", sample)
        write_csv(folder / "labels.csv", [dict(review_id=r["review_id"], human_verdict="") for r in sample])
    elif a.action == "audit":
        folder = a.study / "review"
        sample, labels = table(folder / "private-key.csv"), table(folder / "labels.csv")
        report = adjudicated(sample, labels)
        if (a.study / "audit/summary.json").exists():
            from audit_review import adjudicate

            report["independent_review"] = adjudicate(a.study, matrix, sample, labels)
        print(json.dumps(report, indent=2))
    else:
        extra = read_matrix(a.expansion)
        require(
            matrix["stage"] == "pilot"
            and extra["stage"] == "expansion"
            and all(matrix[k] == extra[k] for k in ("systems", "track", "features", "bank", "reps")),
            "Different panels",
        )
        risks = risk_bank.load(a.bank, a.risk_bank) if a.risk_bank else None
        data = annotated(matrix, a.bank, rows + outcomes(a.expansion, extra), risks)
        print(json.dumps(power(data, enhanced=risks is not None), indent=2))


if __name__ == "__main__":
    main()
