"""Poll GitHub and deploy a checked main artifact using the operator's CLI sessions."""
import fcntl
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import quote
import zipfile

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state.json"
REPO = "erphq/business-bench"
SITE = ".github/workflows/site.yml"
REQUIRED = {
    SITE: ("push", {"build"}),
    ".github/workflows/verify.yml": ("push", {"verify"}),
    "dynamic/github-code-scanning/codeql": ("dynamic", {
        "Analyze (actions)", "Analyze (javascript-typescript)", "Analyze (python)",
    }),
}


def gh(path, payload=None, raw=False):
    args = ["gh", "api", f"repos/{REPO}/{path}"]
    if payload is not None:
        args += ["--input", "-"]
    data = subprocess.check_output(args, timeout=180,
                                   input=json.dumps(payload).encode() if payload is not None else None)
    return data if raw else json.loads(data)


def head():
    return gh("branches/main")["commit"]["sha"]


def complete(page, key):
    if len(page[key]) != page["total_count"]:
        raise ValueError("Incomplete GitHub results for " + key)
    return page[key]


def eligible(sha):
    runs = complete(gh(f"actions/runs?branch=main&head_sha={sha}&per_page=100"), "workflow_runs")
    checks = complete(gh(f"commits/{sha}/check-runs?filter=latest&per_page=100"), "check_runs")
    statuses = complete(gh(f"commits/{sha}/status?per_page=100"), "statuses")
    if any(s["state"] != "success" for s in statuses):
        return None
    if any(c["status"] != "completed" or c["conclusion"] != "success" for c in checks + runs):
        return None
    selected = {}
    for path, (event, names) in REQUIRED.items():
        candidates = [r for r in runs if r["path"] == path and r["event"] == event
                      and r["head_sha"] == sha and r["head_branch"] == "main"
                      and r["head_repository"]["full_name"] == REPO]
        if not candidates:
            return None
        run = max(candidates, key=lambda r: r["id"])
        jobs = {c["name"] for c in checks if c["app"]["id"] == 15368
                and c["check_suite"]["id"] == run["check_suite_id"]}
        if not names <= jobs:
            return None
        selected[path] = run
    return selected[SITE]["id"], selected[SITE]["run_attempt"]


def unpack(data, directory):
    # Permit data and one prebundled Worker only. Do not execute repository code.
    routes = {"/updates", "/rss.xml"}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 512 * 1024**2:
            raise ValueError("Oversized release")
        for member in archive.infolist():
            name = member.filename
            if member.is_dir():
                continue
            if name == "worker.js":
                target = directory / "runtime" / "worker.js"
            elif name in {"wrangler.jsonc", "routes.json"}:
                target = directory / name
            elif name.startswith("dist/") and all(p and not p.startswith(".") for p in name.split("/")):
                target = directory / name
                relative = name[5:]
                if relative not in {"_headers", "_redirects"}:
                    route = "/" + quote("" if relative == "index.html" else relative.removesuffix(".html"),
                                        safe="/!'()*")
                    if route in routes:
                        raise ValueError("Duplicate route")
                    routes.add(route)
            else:
                raise ValueError("Unexpected artifact entry")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                out.write(archive.read(member))
    trusted = (ROOT / "wrangler.jsonc").read_bytes()
    config = directory / "wrangler.jsonc"
    if config.read_bytes() != trusted:
        raise ValueError("Review changed Worker configuration before installing")
    # Isolate the entry point so --no-bundle cannot attach dist as Worker modules.
    config.write_text(json.dumps({**json.loads(trusted), "main": "runtime/worker.js"}))
    manifest = json.loads((directory / "routes.json").read_text())
    if len(routes) < 678 or manifest.keys() != routes:
        raise ValueError("Incomplete route coverage")
    for route, item in manifest.items():
        if item["status"] != (404 if route == "/404" else 200) or not re.fullmatch("[0-9a-f]{64}", item["sha256"]):
            raise ValueError("Invalid route expectation")
    return len(routes)


def download(sha, build, directory):
    run, attempt = build
    artifacts = gh(f"actions/runs/{run}/artifacts?per_page=100")["artifacts"]
    artifact, = [a for a in artifacts if a["name"] == f"businessbench-{sha}-{attempt}" and not a["expired"]]
    data = gh(f"actions/artifacts/{artifact['id']}/zip", raw=True)
    if artifact["digest"] != "sha256:" + hashlib.sha256(data).hexdigest():
        raise ValueError("GitHub artifact checksum mismatch")
    return unpack(data, directory)


def wrangler(directory, *args):
    return subprocess.check_output([ROOT / "node_modules/.bin/wrangler", *args],
                                   cwd=directory, timeout=300, text=True)


def active(directory):
    deployments = json.loads(wrangler(directory, "deployments", "list", "--json"))
    version, = max(deployments, key=lambda d: d["created_on"])["versions"]
    if version["percentage"] != 100:
        raise RuntimeError("Unexpected traffic split")
    return version["version_id"]


def save(state):
    tmp = STATE.with_suffix(".new")
    tmp.write_text(json.dumps(state) + "\n")
    tmp.replace(STATE)


def report(state, status, description):
    print(status, description, flush=True)
    gh(f"deployments/{state['deployment']}/statuses", {
        "state": status, "description": description, "environment_url": "https://businessbench.org/",
        "log_url": f"https://github.com/{REPO}/actions/runs/{state['run']}",
    })


def release(state, build, directory):
    sha = state["sha"]
    count = download(sha, build, directory)
    current = active(directory)
    message = f"GitHub main {sha}"
    if "version" not in state:
        upload = wrangler(directory, "versions", "upload", "--no-bundle", "--message", message,
                          "--tag", "main-" + sha[:10])
        version = re.search(r"Worker Version ID: ([0-9a-f-]{36})", upload).group(1)
        state.update(previous=current, version=version)
        save(state)
    version = state["version"]
    if current != version:
        if current != state["previous"] or state.get("activated"):
            raise RuntimeError("Production changed independently")
        if active(directory) != current or eligible(sha) != build or head() != sha:
            raise RuntimeError("Main, checks or production changed during upload")
        wrangler(directory, "versions", "deploy", version + "@100", "--yes", "--message", message)
    state["activated"] = True
    save(state)
    report(state, "in_progress", f"Checking {count} routes on {version}")
    subprocess.run(["bun", ROOT / "verify-live.mjs", directory / "routes.json"], check=True, timeout=600)
    if active(directory) != version:
        raise RuntimeError("Worker version changed during verification")
    report(state, "success", f"{count}/{count} routes verified on {version}")
    state["verified"] = True
    save(state)


def poll():
    sha = head()
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("sha") == sha and (state.get("verified") or state.get("retry_after", 0) > time.time()):
        return
    build = eligible(sha)
    if not build or head() != sha:
        print("Waiting for all main checks", sha, flush=True)
        return
    if (state.get("sha"), state.get("run"), state.get("attempt")) != (sha, *build):
        deployment = gh("deployments", {"ref": sha, "auto_merge": False, "environment": "production",
                                         "description": "Business Bench checked main build"})
        state = dict(sha=sha, deployment=deployment["id"], run=build[0], attempt=build[1])
        save(state)
    try:
        report(state, "in_progress", "Validating checked main artifact " + sha)
        with tempfile.TemporaryDirectory() as temp:
            release(state, build, Path(temp))
    except Exception as error:
        state["retry_after"] = time.time() + 600
        save(state)
        report(state, "failure", f"Release or route verification failed ({type(error).__name__})")
        raise


if __name__ == "__main__":
    with (ROOT / "release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        poll()
