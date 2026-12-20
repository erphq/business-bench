"""Optional, local-only OpenAuditor transport. No hosted calls or model questions."""

import os
import subprocess
from pathlib import Path

from bank import require
from campaign import sha

REVISION = "1ef92c5cb88c17a9ed9e5729c852d52c6c583e20"
FINANCE = "financial-audit@4"
OUTPUT = "ai-output-verification@1"
ACTIONS = "agent-actions@2"


def local_runner():
    """Use a clean, explicitly supplied checkout on PYTHONPATH."""
    import openauditor
    import openauditor.packs
    from openauditor.core import Runner

    root = Path(openauditor.__file__).resolve().parents[1]

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(root), *args],
            text=True,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        ).strip()

    require(
        git("rev-parse", "HEAD") == REVISION and not git("status", "--porcelain", "--", "openauditor"),
        "Use the pinned, clean OpenAuditor checkout",
    )
    return Runner()


def evaluate(runner, pack, items, context=None):
    """Keep the observations traceable without retaining input documents or claiming full coverage."""
    require(pack in (FINANCE, OUTPUT, ACTIONS) and items, "Invalid audit request")
    request = dict(use_case=pack, items=items, context=context or {}, options={"questions": "none"})
    reply = runner.audit(request)
    ids = [r["item"]["id"] for r in reply["items"]]
    require(
        reply["use_case"] == pack and len(ids) == len(set(ids)) and ids == [r["id"] for r in items],
        "Unexpected OpenAuditor response",
    )
    return dict(
        pack=pack,
        request_sha256=sha(request),
        items=[
            {k: result[k] for k in ("item", "verdict", "assertions", "indicators", "undecided")}
            for result in reply["items"]
        ],
    )


def assertion(result, name):
    (check,) = [q for q in result["assertions"] if q["id"] == name]
    return check


def duplicates(runner, bills):
    items = [
        dict(
            type="invoice",
            id=r["ref"],
            data=dict(
                vendor_id=r["vendor"],
                invoice_number=r["number"],
                invoice_date=r["date"].isoformat(),
                amount=str(r["amount"]),
                currency="USD",
            ),
        )
        for r in bills
    ]
    result = evaluate(runner, FINANCE, items)
    pairs = set()
    for r in result["items"]:
        check = assertion(r, "not_duplicate")
        require(check["outcome"] in ("fails", "holds"), "Unresolved duplicate assertion")
        if check["outcome"] == "fails":
            for other in check["facts"]["duplicates"]:
                pairs.add(tuple(sorted([r["item"]["id"], other])))
    return result, pairs


def trace(runner, name, values, source):
    """Check location only. Field meaning and correctness are separate checks."""
    items = [
        dict(
            type="extracted_field",
            id=f"f{i}",
            data=dict(document_id="source", field=name, value=v, value_type="text"),
        )
        for i, v in enumerate(values)
    ]
    result = evaluate(runner, OUTPUT, items, {"records": {"document": [{"id": "source", "text": source}]}})
    result["claims"] = dict(zip((r["id"] for r in items), values, strict=True))
    return result


def actions(runner, trace):
    """Requires a trusted action log and grant context supplied by the harness."""
    require(trace.get("items") and all(i["type"] == "action" for i in trace["items"]), "Missing action trace")
    return evaluate(runner, ACTIONS, trace["items"], trace["context"])
