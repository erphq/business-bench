"""Run disposable copies of the designated rehearsal fixtures. Never collect the 396-case pilot."""

import argparse
import concurrent.futures
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from bank import HERE, ROOT, digest, load, require, table, tree
from prepare_cases import prompt

# bank adds the benchmark runtime directory to the module search path.
import run

ADAPTERS = {
    "claude-code": ("CLAUDE_BIN", "claude", "BB_CLAUDE_MODEL", "sonnet"),
    "codex-rehearsal": ("CODEX_BIN", "codex", "BB_CODEX_MODEL", "gpt-6-sol"),
}


def verify(root):
    rows = table(root / "ready/cases.csv")
    source = table(root / "bank.csv")
    pinned = set((HERE / "rehearsal-inputs.sha256").read_text().splitlines())
    require(
        len(rows) == len(source) == len(pinned) == 99 and {r["input_sha256"] for r in source} == pinned,
        "Use the 99 rehearsal fixtures",
    )
    meta = {r["case"]: r for r in source}
    require(len(meta) == 99 and {r["case"] for r in rows} == set(meta), "Wrong rehearsal cases")
    require(
        sum(r["track"] == "text" for r in rows) == 51 and sum(r["track"] == "workspace" for r in rows) == 48,
        "Wrong allocation",
    )
    for r in rows:
        k = r["case"]
        require(k.startswith("fresh-") and Path(k).name == k, "Invalid case")
        d = root / "cases" / k
        require(
            tree(d) == meta[k]["fixture_sha256"] and tree(d / "workspace") == meta[k]["input_sha256"],
            "Input drift " + k,
        )
        spec = load(d / "task.yaml")
        require(
            spec["id"] == r["workflow"]
            and not spec.get("followup")
            and spec["ask"].strip() == (d / "request.md").read_text().strip()
            and digest(d / "request.md") == meta[k]["request_sha256"],
            "Instruction drift " + k,
        )
        if r["track"] == "text":
            file = root / "ready/prompts" / (k + ".txt")
            require(
                digest(file) == r["prompt_sha256"] and file.read_bytes() == prompt(d, r["workflow"]).encode(),
                "Text drift",
            )
    return rows


def validate(agent, out):
    if agent == "claude-code":
        data = json.loads((out / "claude.json").read_text())
        require(
            data.get("type") == "result" and not data.get("is_error") and data.get("subtype") == "success",
            "Invalid Claude response",
        )
        return {
            "usage": data.get("usage"),
            "models": list(data.get("modelUsage", {})),
            "turns": data.get("num_turns"),
        }
    events = [
        json.loads(line) for line in (out / "codex_events.jsonl").read_text().splitlines() if line.strip()
    ]
    require(events and events[-1]["type"] == "turn.completed", "Codex turn incomplete")
    return {"usage": events[-1].get("usage")}


def execute(agent, root, dest, row, config, env):
    name = row["case"]
    path = dest / (name + "__" + agent + "__r1")
    source = root / "cases" / name
    spec = load(source / "task.yaml")
    require(spec["id"] == row["workflow"] and not spec.get("followup"), "Unexpected task")
    binding = dict(
        task=name, workflow=row["workflow"], harness=agent, run=1, fixture=tree(source), config=config
    )
    if path.exists():
        run.checked_files(path)
        original = json.loads((path / "result.json").read_text())
        require(
            all(original[k] == v for k, v in binding.items()) and original["artifacts"] == tree(path / "ws"),
            "Changed attempt",
        )
        require(original["timed_out"] or original["exit_code"] == 0, "Failed attempt")
        if not original["timed_out"]:
            require(
                all(original.get(k) == v for k, v in validate(agent, path / "out").items()), "Changed result"
            )
        return
    pending = dest / ("." + name + "-" + agent)
    pending.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="bb-") as tmp:
        tmp = Path(tmp).resolve()
        ws = tmp / "ws"
        shutil.copytree(source / "workspace", ws)
        out = tmp / "out"
        out.mkdir()
        prompt = tmp / "request.txt"
        prompt.write_text(spec["ask"].strip() + "\n")
        start = datetime.now(timezone.utc).isoformat()
        print(start, agent, row["workflow"], "start", flush=True)
        begin = time.monotonic()
        timed_out = False
        with (pending / "stdout.log").open("xb") as so, (pending / "stderr.log").open("xb") as se:
            proc = subprocess.Popen(
                [str(ROOT / "harnesses" / (agent + ".sh")), str(ws), str(prompt), str(out)],
                cwd=ws,
                env=env,
                start_new_session=True,
                stdin=subprocess.DEVNULL,
                stdout=so,
                stderr=se,
            )
            try:
                code = proc.wait(timeout=int(spec.get("timeout_s", 1200)) + 60)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(proc.pid, signal.SIGKILL)
                code = proc.wait()
        wall = round(time.monotonic() - begin, 2)
        for folder in (out, ws):
            run.checked_files(folder)
            shutil.copytree(folder, pending / folder.name)
    require(code == 0 or timed_out, "CLI failed, review private logs in " + str(pending))
    details = {} if timed_out else validate(agent, pending / "out")
    result = dict(
        **binding,
        **details,
        started_utc=start,
        exit_code=code,
        timed_out=timed_out,
        wall_s=wall,
        artifacts=tree(pending / "ws"),
        grader_errors=[],
        cost_usd=None,
    )
    (pending / "result.json").write_text(json.dumps(result, indent=2))
    pending.rename(path)
    print(agent, row["workflow"], "timeout" if timed_out else "done", wall, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("agent", choices=ADAPTERS)
    ap.add_argument("--limit", type=int, default=48)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args()
    os.umask(0o077)
    require(1 <= a.parallel <= 4 and 1 <= a.limit <= 48, "Check requested scope")
    require(0 <= a.offset < 48, "Invalid start")
    rows = [r for r in verify(a.root) if r["track"] == "workspace"][a.offset : a.offset + a.limit]
    print("Verified", len(rows), "workspace cases", flush=True)
    if not a.execute:
        return
    a.dest = a.dest.resolve()
    require(
        not a.dest.is_relative_to(a.root.resolve()) and not a.dest.is_relative_to(ROOT),
        "Use a private output directory outside the repository and the fixtures",
    )
    a.dest.mkdir(mode=0o700, parents=True, exist_ok=True)
    key, exe, model, default = ADAPTERS[a.agent]
    binary = shutil.which(os.environ.get(key, exe))
    require(binary, "Missing command " + exe)
    env = {
        k: os.environ[k]
        for k in ("HOME", "USER", "LOGNAME", "TMPDIR", "PATH", "LANG", "LC_ALL")
        if k in os.environ
    }
    env.update({key: binary, model: os.environ.get(model, default), "PYTHONDONTWRITEBYTECODE": "1"})
    version = subprocess.check_output([binary, "--version"], text=True, env=env).strip()
    if a.agent == "claude-code":
        status = json.loads(subprocess.check_output([binary, "auth", "status", "--json"], env=env))
        require(
            status.get("loggedIn") and status.get("authMethod") == "claude.ai",
            "Sign into Claude Code using your subscription",
        )
    else:
        status = subprocess.run(
            [binary, "login", "status"], env=env, capture_output=True, text=True, check=True
        )
        require(
            "logged in using chatgpt" in (status.stdout + status.stderr).lower(),
            "Use Codex with ChatGPT sign-in",
        )
    config = dict(adapter=digest(ROOT / "harnesses" / (a.agent + ".sh")), model=env[model], version=version)

    def worker(row):
        execute(a.agent, a.root, a.dest, row, config, env)

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.parallel) as pool:
        jobs = [pool.submit(worker, row) for row in rows]
        try:
            for job in concurrent.futures.as_completed(jobs):
                job.result()
        except BaseException:
            for job in jobs:
                job.cancel()
            raise


if __name__ == "__main__":
    main()
