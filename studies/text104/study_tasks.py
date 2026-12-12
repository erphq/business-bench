"""Select named text deliverables from the public Business Bench task catalog.

Only filenames explicitly supplied in the user's public request are returned.
Nothing is inferred from solutions, grader source, private data, or workspace
contents. A separate conversion pass must check input fidelity and size.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re


REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "site/src/data/tasks.json"
TEXT = {".csv", ".md", ".html", ".ics"}
FILENAME = re.compile(
    r"(?<![\w./\\-])[a-z0-9_][a-z0-9_.-]*\.(?:csv|md|html|ics|xlsx)\b",
    re.IGNORECASE | re.ASCII,
)


def task_outputs() -> dict[str, list[str]]:
    """Return stable task IDs and sorted literal basenames for one-response runs."""
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))["desk"]
    allowed = {}
    seen = set()
    for row in rows:
        task = row["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", task) or task in seen:
            raise ValueError(f"Invalid or repeated task ID: {task}")
        seen.add(task)
        # The public catalog retains relative paths for nested input folders.
        inputs = {Path(path).name.casefold() for path in row["workspaceFiles"]}
        requested = {name for name in FILENAME.findall(row["ask"])
                     if name.casefold() not in inputs}
        declared = set(row["deliverables"])
        # Exclude tasks requiring workbooks or decisions about output names.
        # In particular, never supply the names of recipients of reminder letters.
        if not requested or any(not FILENAME.fullmatch(name)
                                or Path(name).suffix.lower() not in TEXT
                                for name in requested | declared):
            continue
        # Two payment tasks name matches.csv in the prompt and a required
        # custom check. Those filenames are absent from the path-only export.
        confirmed = declared | {
            name for check in row["checks"]
            if check["required"] and check["type"] == "custom"
            for name in FILENAME.findall(check["name"]) if name in requested
        }
        if confirmed != requested or len({name.casefold() for name in requested}) != len(requested):
            raise ValueError(f"Review ambiguous outputs for {task}")
        allowed[task] = sorted(requested)
    return dict(sorted(allowed.items()))


if __name__ == "__main__":
    tasks = task_outputs()
    print(json.dumps({
        "candidate_tasks_before_input_checks": len(tasks),
        "tasks_by_number_of_outputs": Counter(map(len, tasks.values())),
        "tasks_by_output_format": Counter(Path(names[0]).suffix for names in tasks.values()),
    }, indent=2, sort_keys=True))
