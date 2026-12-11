# Can a single response complete a business task?

**11 December 2026 · Business Bench research note**

[CLI results](https://businessbench.org/completion#cli) · [CSV](https://businessbench.org/completion.csv) · [JSON](https://businessbench.org/completion.json) · [Chart](https://businessbench.org/completion.png) · [Public ledger](../site/src/data/direct-pilot.json)

## Question and findings

We explored two hypotheses. A model could produce a complete business file in one response without tools. Models that completed the same tasks might differ in elapsed time. This small, descriptive follow-up stands apart from the [September studies](../README.md#read-the-paper-and-specification).

| Requested model ID | Tasks completed | Completion rate | Required checks met | Median elapsed time |
|---|---:|---:|---:|---:|
| `gpt-6.3-astra` | 8/8 | 100% | 51/51 | 15.8 s |
| `gpt-6.2-sol` | 8/8 | 100% | 51/51 | 20.6 s |
| `gpt-6-luna` | 1/8 | 12.5% | 26/51 | 17.6 s |

GPT-6.3 Astra and GPT-6.2 Sol tied for first on completion. Both passed the first seven tasks in the plan and the eighth, [customer value summary](https://businessbench.org/tasks/customer-value-summary). All three passed the Markdown job posting. GPT-6 Luna missed at least one required check on each of the seven CSV files. On the [chargeback tracker](https://businessbench.org/tasks/chargeback-tracker) it passed six of seven checks, so that file earned no task credit.

## Protocol

The [runner](../bench/direct_pilot.py) sent the same eight selected public tasks to each requested model through a Codex subscription using `codex-cli 0.177.1` at medium reasoning effort. Each task received one attempt per model, 24 attempts in total. Each prompt contained the task request and the text of the input files. The runner rotated model order by task and allowed up to three concurrent CLI processes.

Each response came from a fresh ephemeral session in a temporary directory with a read-only sandbox. The exporter rejects tool events and requires one final text message. The runner wrote that message verbatim to the requested file in a separate copy of the task workspace. It ran the [frozen v7 scorer](../scoring/frozen-v7/scorer.py) in a separate local process. The prompts omitted reference answers. The scorer treated model output as data. This local pilot used no container-level isolation.

A task passed when every mandatory check passed. Each task counts once regardless of its check count. Time is the median of eight local CLI durations per model, including failures and excluding grading. The subscription supplied token counts but no per-attempt charges. Cost fields stay blank. The [API cost comparison](https://businessbench.org/pricing) uses a separate historical workload.

## Reproduction and boundaries

With the [repository dependencies](../README.md#install-and-verify-without-calling-a-model) installed, run these offline checks from the repository root.

```bash
python bench/direct_pilot.py
python bench/export_direct_pilot.py --verify site/src/data/direct-pilot.json
python - <<'PY'
import json, statistics
from pathlib import Path
rows = json.loads(Path("site/src/data/direct-pilot.json").read_text())["attempts"]
for model in dict.fromkeys(row["model"] for row in rows):
    group = [row for row in rows if row["model"] == model]
    print(model, sum(r["passed"] for r in group), "/", len(group),
          sum(r["met"] for r in group), "/", sum(r["required"] for r in group),
          round(statistics.median(r["seconds"] for r in group), 1))
PY
```

The [public verifier](../bench/export_direct_pilot.py) checks the ledger checksum, complete task matrix, prompt and scorer hashes, usage fields, timing receipt consistency and mandatory check arithmetic. Regrading requires the private files, CLI events, timing records and original timestamps. With those files, `python bench/export_direct_pilot.py PRIVATE_RUN_DIR` regrades the responses and prints the redacted ledger. An authorized fresh run with `python bench/direct_pilot.py --run NEW_PRIVATE_DIR` consumes subscription quota and produces a new observation.

The IDs above are the literal names requested from the CLI. The receipts cannot independently attest the served model or elapsed time. Load and network delays can affect timing. Eight public tasks with one observation each give no estimate of repeatability or performance across all 187 file tasks. The [research overview](https://businessbench.org/research) records the same task outcomes and the planned [cross-provider study](direct-routes.md).
