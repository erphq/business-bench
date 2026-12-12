"""Offline sensitivity test for U+2019 in verified private responses.

This reads the original replies without changing the frozen scorer, published
grade ledger or cache. Outputs only counts and IDs, never submitted text.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json

from evaluate import REPO, ROOT, RUN
from grade_study import grade
from study_calls import read_attempt


def check(row, tasks):
    task = row["task"]
    receipt, answer = read_attempt(RUN, row["cell"], task)
    if any(row[field] != receipt[field] for field in ("cell", "task", "finish", "prompt_sha256", "response_sha256")):
        raise ValueError("Receipt mismatch")
    normalized = answer.replace("’".encode("utf-8"), b"'")
    if normalized == answer:
        return False, None
    outputs = tasks[task]["outputs"]
    before = grade(task, outputs, row["finish"], answer)
    if any(row[key] != value for key, value in before.items()):
        raise ValueError("Original replay differs from published verdict")
    after = grade(task, outputs, row["finish"], normalized)
    return True, None if before == after else (before, after)


def main():
    tasks = json.loads((ROOT / "plan.json").read_text())["tasks"]
    rows = json.loads((REPO / "site/src/data/study104.json").read_text())
    expected = {(m, t) for m in json.loads((ROOT / "names.json").read_text()) for t in tasks}
    if len(rows) != 728 or {(r["cell"], r["task"]) for r in rows} != expected:
        raise ValueError("Missing or duplicated replies")
    touched = Counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r, (changed, delta) in zip(rows, pool.map(lambda row: check(row, tasks), rows), strict=True):
            if changed:
                touched[r["cell"]] += 1
            if delta:
                print(r["cell"], r["task"], *delta)
    print("Checked", len(rows), "replies. U+2019 occurred in", sum(touched.values()), dict(touched))


if __name__ == "__main__":
    main()
