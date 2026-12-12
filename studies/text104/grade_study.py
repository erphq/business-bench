"""Offline frozen-v7 grading for the text study. Run this file to self-test."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import cache
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

if __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare import DESK, ROOT, SCORER, SCORER_HASH, marker, scorer_fingerprint, sha
from study_tasks import TEXT, task_outputs


@cache
def _plan():
    if not __debug__:
        raise RuntimeError("Scorer verification requires Python without -O")
    scorer_fingerprint()
    study = json.loads((ROOT / "plan.json").read_text(encoding="utf-8"))
    if study["scorer_manifest_sha256"] != SCORER_HASH:
        raise ValueError("Wrong scorer for this study")
    allowed = task_outputs()
    for task, spec in study["tasks"].items():
        names = spec["outputs"]
        if task not in allowed or names != allowed[task] or not names:
            raise ValueError("Unexpected file list in plan")
        if any(Path(n).name != n or Path(n).suffix.lower() not in TEXT for n in names):
            raise ValueError("Only allowlisted text basenames are supported")
    return study["tasks"]


@cache
def _required(task):
    file = SCORER.parent / "tasks/desk" / task / "task.yaml"
    definition = yaml.safe_load(file.read_text(encoding="utf-8"))
    count = sum(bool(c.get("required", True)) for c in definition["checks"])
    if definition["id"] != task or not count:
        raise ValueError("Invalid frozen check definition")
    return count


def _split(names, answer):
    """Multiple-file boundaries include one line break before each following marker."""
    if len(names) == 1:
        return [answer]
    headers = list(re.finditer(rb"(?m)^[ \t]*<<<FILE[^\n]*(?:\n|$)", answer))
    if len(headers) != len(names) or headers[0].start() != 0:
        return None
    files = []
    for i, (name, header) in enumerate(zip(names, headers)):
        literal = marker(name).encode("utf-8")
        if header.group() not in (literal + b"\n", literal + b"\r\n"):
            return None
        end = headers[i + 1].start() if i + 1 < len(headers) else len(answer)
        # The newline that puts the next marker on its own line belongs to
        # the transport envelope. Preserve any actual file newline before it.
        content = answer[header.end():end]
        if i + 1 < len(headers):
            content = content.removesuffix(b"\r\n") if content.endswith(b"\r\n") else content.removesuffix(b"\n")
        files.append(content)
    return files


@cache
def _schema_grader():
    scorer_fingerprint()
    spec = importlib.util.spec_from_file_location("bb_frozen_csv", SCORER.parent / "bench/grade.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@cache
def _headers(task):
    file = SCORER.parent / "tasks/desk" / task / "task.yaml"
    return [s for s in yaml.safe_load(file.read_text())["checks"]
            if s["type"] == "csv_columns" and s.get("required", True)]


def _score(task, workspace):
    # A required schema check may fail before dependent column lookups
    # are even possible. Evaluate the original check first for every CSV.
    for spec in _headers(task):
        assert spec["path"] in _plan()[task]["outputs"] and spec["path"].endswith(".csv")
        mod = _schema_grader()
        try:
            valid, _ = mod.c_csv_columns(str(workspace), None, spec)
        except (mod.pd.errors.EmptyDataError, mod.pd.errors.ParserError):
            valid = False
        if not valid:
            return dict(passed=False, required=_required(task), met=None, status="format")
    # Only the local, fingerprinted grader runs. No API key, inherited Python
    # paths, shell, model-generated executables, network calls or browser.
    home = str(workspace.parent)
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", str(SCORER), task, str(workspace)],
        cwd=home, env={"HOME": home, "TMPDIR": home, "PATH": "/usr/bin:/bin",
                        "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        close_fds=True, timeout=120,
    )
    if proc.returncode:
        raise RuntimeError("Frozen scorer did not complete for " + task)
    try:
        result = json.loads(proc.stdout)
    except (ValueError, UnicodeError):
        raise RuntimeError("Unreadable frozen verdict for " + task) from None
    if result.get("task") != task or result.get("grader_errors") != []:
        raise RuntimeError("Invalid frozen verdict or grader error for " + task)
    checks = [c for c in result["checks"] if c["required"]]
    if len(checks) != _required(task) or any(type(c["passed"]) is not bool for c in checks):
        raise RuntimeError("Missing or invalid required checks for " + task)
    met = sum(c["passed"] for c in checks)
    passed = met == len(checks)
    if result["passed"] is not passed:
        raise RuntimeError("Inconsistent frozen verdict for " + task)
    return dict(passed=passed, required=len(checks), met=met, status="pass" if passed else "fail")


def grade(task: str, outputs: list[str], finish: str, answer: bytes) -> dict:
    """Return aggregate counts only. A scorer fault never becomes a failed task."""
    spec = _plan().get(task)
    if not spec or outputs != spec["outputs"]:
        raise ValueError("Task or outputs do not match the frozen study")
    if finish not in ("stop", "length") or not isinstance(answer, bytes):
        raise ValueError("Unsupported response")
    if finish == "length":
        return dict(passed=False, required=_required(task), met=None, status="cutoff")
    files = _split(spec["outputs"], answer)
    if files is None:
        return dict(passed=False, required=_required(task), met=None, status="format")
    # Build a new workspace exclusively from the pinned public inputs.
    source = DESK / task / "workspace"
    with tempfile.TemporaryDirectory(prefix="business-bench-") as temp:
        workspace = Path(temp) / "workspace"
        workspace.mkdir()
        for relative, digest in spec["sources"].items():
            src = source / relative
            if (Path(relative).is_absolute() or ".." in Path(relative).parts
                    or src.is_symlink() or not src.resolve().is_relative_to(source.resolve())):
                raise ValueError("Invalid workspace input")
            data = src.read_bytes()
            if sha(data) != digest:
                raise ValueError("Public workspace input changed for " + task)
            target = workspace / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(data)
        for name, content in zip(spec["outputs"], files, strict=True):
            with (workspace / name).open("xb") as f:
                f.write(content)
        return _score(task, workspace)


def _self_test():
    """Use public examples strictly for testing, never as prompt inputs."""
    tasks = _plan()
    multi = next(k for k, v in tasks.items() if len(v["outputs"]) == 2)
    names = tasks[multi]["outputs"]
    first, second = [marker(name).encode() + b"\r\n" for name in names]
    assert _split(names, first + b"A\r\n" + second + b"B") == [b"A", b"B"]
    assert _split(names, first + b"A\n\n" + second + b"B\n") == [b"A\n", b"B\n"]
    assert _split(names, first + b"A\n\n\n" + second + b"B") == [b"A\n\n", b"B"]
    for invalid in (b"", first, second + first, first * 2, first + b" <<<FILE other>>>\n" + second,
                    b"prefix\n" + first + second, first + second + b"<<<FILE extra>>>"):
        result = grade(multi, names, "stop", invalid)
        assert result == dict(passed=False, required=_required(multi), met=None, status="format")
    for task, wrong in (("../x", names), (multi, names[::-1]), (multi, ["../x.csv"])):
        try:
            grade(task, wrong, "stop", b"")
        except ValueError:
            continue
        raise AssertionError("An unexpected filename was accepted")
    assert grade(multi, names, "length", b"partial") == dict(
        passed=False, required=_required(multi), met=None, status="cutoff")
    single = "job-posting-from-notes"
    failed = grade(single, tasks[single]["outputs"], "stop", b"Missing information.")
    assert failed["status"] == "fail" and failed["met"] < failed["required"]
    for invalid in (b"", b"wrong,header\n1,2\n"):
        assert grade("month-end-accruals", ["accruals.csv"], "stop", invalid)["status"] == "format"

    def verify(task):
        names = tasks[task]["outputs"]
        source = DESK / task / "reference_solution"
        parts = []
        for name in names:
            content = (source / name).read_bytes()
            if len(names) > 1:
                parts.append(marker(name).encode() + b"\n")
            parts.append(content)
            if name != names[-1]:
                parts.append(b"\n")
        result = grade(task, names, "stop", b"".join(parts))
        assert result["passed"] and result["status"] == "pass" and result["required"] == result["met"], task
        return result["required"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        checks = sum(pool.map(verify, tasks))
    print(f"Passed {len(tasks)} reference fixtures, {checks} required checks, and negative cases")


if __name__ == "__main__":
    _self_test()
