"""Local-only LM Studio text rehearsal. No model loads without a separate operator action."""

import argparse
import json
import os
import time
from datetime import datetime, timezone
from http.client import HTTPConnection
from pathlib import Path

from bank import require
from rehearse import verify

# Instance identifiers are deliberate. Refuse to run against a different model.
MODELS = {"bb-qwen3-4b": "qwen3-4b", "bb-qwen38-27b": "qwen/qwen3.8-27b"}


def api(path, data=None):
    client = HTTPConnection("127.0.0.1", 1234, timeout=1800)
    try:
        client.request(
            "POST" if data else "GET",
            "/api/v1/" + path,
            json.dumps(data) if data else None,
            {"Content-Type": "application/json"},
        )
        response = client.getresponse()
        require(response.status == 200, f"LM Studio returned HTTP {response.status}")
        return json.loads(response.read())
    finally:
        client.close()


def config(name):
    require(name in MODELS, "Unknown instance")
    return dict(
        model=name,
        reasoning="off",
        temperature=0,
        max_output_tokens=8192,
        store=False,
        integrations=[],
        stream=False,
    )


def inventory(name):
    model = next((m for m in api("models")["models"] if m.get("key") == MODELS[name]), None)
    require(model and model["type"] == "llm", "Missing local model")
    instances = [x for x in model["loaded_instances"] if x["id"] == name]
    require(len(instances) == 1, "Load the indicated named instance first")
    return model, instances[0]["config"]["context_length"]


def collect(root, dest, rows, name):
    import lmstudio

    cfg = config(name)
    dest.mkdir(parents=True, mode=0o700, exist_ok=True)
    model, context = inventory(name)
    with lmstudio.Client() as client:
        handle = next(m for m in client.llm.list_loaded() if m.identifier == name)
        prompts = {r["case"]: (root / "ready/prompts" / (r["case"] + ".txt")).read_text() for r in rows}
        counts = {k: handle.count_tokens(v) for k, v in prompts.items()}
    meta = dest / "model.meta"
    if meta.exists():
        old = json.loads(meta.read_text())
        require(
            all(model.get(k) == old.get(k) for k in ("key", "quantization", "size_bytes")), "Model changed"
        )
        require(
            any(
                x["id"] == name and x["config"]["context_length"] == context for x in old["loaded_instances"]
            ),
            "Window changed",
        )
    else:
        meta.write_text(json.dumps(model))
    count_path = dest / "inputs.tokens"
    if count_path.exists():
        require(json.loads(count_path.read_text()) == counts, "Input token count drift")
    else:
        count_path.write_text(json.dumps(counts))
    for i, row in enumerate(rows, 1):
        key = row["case"]
        path = dest / (key + ".json")
        if path.exists():
            record = json.loads(path.read_text())
            require(
                record["case"] == key
                and record["config"] == cfg
                and record["prompt_sha256"] == row["prompt_sha256"],
                "Incompatible prior attempt",
            )
            continue
        print(i, key, flush=True)
        pending = path.with_suffix(".pending")
        with pending.open("x") as f:
            f.write(key)
        receipt = dict(
            case=key,
            config=cfg,
            prompt_sha256=row["prompt_sha256"],
            start=datetime.now(timezone.utc).isoformat(),
        )
        if counts[key] >= context:
            receipt.update(context_exceeded=True, wall_s=0)
        else:
            require(inventory(name)[1] == context, "Changed window")
            begin = time.monotonic()
            raw = api("chat", dict(input=prompts[key], **cfg))
            require(raw["model_instance_id"] == name, "Wrong LM Studio instance")
            receipt.update(response=raw, wall_s=round(time.monotonic() - begin, 2))
        pending.write_text(json.dumps(receipt, ensure_ascii=False))
        pending.rename(path)
        print(i, "done", receipt["wall_s"], flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("name", choices=MODELS)
    ap.add_argument("--execute", action="store_true")
    args = ap.parse_args()
    os.umask(0o077)
    rows = [r for r in verify(args.root) if r["track"] == "text"]
    print("Verified", len(rows), "text cases", flush=True)
    if args.execute:
        collect(args.root, args.dest / args.name, rows, args.name)


if __name__ == "__main__":
    main()
