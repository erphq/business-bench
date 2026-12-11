# Frontier and open-weight model evaluation

The [model catalog](../bench/desk_models.json) defines **24 proposed model configurations** across 18 model developers. OpenRouter classified 14 as open-weight on December 11, 2026. These are evaluation targets. Only verified, released ledgers count toward the leaderboard.

The [OpenRouter model list](https://openrouter.ai/api/v1/models) supplies IDs, canonical slugs and weight availability. Each row also selects a [provider route](https://openrouter.ai/docs/guides/routing/provider-selection) from the model’s endpoint list. The default [reference agent](../bench/reference_router.py) is public and uses the standard benchmark image. Check the actual served revision, provider, quantization and reasoning settings in the private traces. Public availability can change, and some routes require account-specific access.

## Plan without inference

Use Python 3.11 or 3.12 and the [repository dependencies](../README.md#install-and-verify-without-calling-a-model). From the repository root, the first command prints a JSON plan entirely offline. The second reads public model and endpoint metadata without sending any task, credentials or inference requests.

```bash
python bench/desk_matrix.py --label desk-expansion
python bench/desk_matrix.py --label desk-expansion --check-routes
python -m unittest discover -s tests -p 'test_desk_matrix.py' -v
python -m unittest discover -s tests -p 'test_reference_router.py' -v
```

The default plan schedules 187 public desk tasks × three repetitions × 24 model configurations, or 13,464 attempts. Restrict `--cells` to catalog names and `--tasks` to desk task IDs for smaller studies. The default campaign uses `reference-router-<cell>` IDs. A single invocation uses the same agent and tasks for each model. Use separate, explicitly named campaigns for other harnesses, build tasks or ERP scenarios.

## Run a small study

Execution requires a dedicated Linux host, Docker and a benchmark-owned `OPENROUTER_API_KEY` supplied by the environment. Use an account with an approved spending limit. Each attempt can make multiple billable requests and send synthetic task data to the selected service. The examples below schedule one smoke attempt and a separate two-model study.

```bash
bash docker/build.sh
python bench/desk_matrix.py --label smoke-glm --cells glm \
  --tasks address-standardize --runs 1 --execute 1
python bench/desk_matrix.py --label paired-desk --cells astra,glm
# Billable. Use the exact attempt count from the reviewed plan.
python bench/desk_matrix.py --label paired-desk --cells astra,glm --execute 1122
```

The runner checks the release inventory and frozen scorer before execution. It checks model revisions and endpoint capabilities before each repetition and before export. An existing label or a mismatched attempt count stops execution. It records resolved image IDs, commit, host Python and dependency versions, configuration, task list and budgets in `results/<label>/plan.json`. Retain the image archives, host and dependency inventory, CLI build, account permissions and observed tool list with the study.

## What the reference agent does

The [controller](../bench/reference_router.py) calls OpenRouter’s [Chat Completions API with one function tool](https://openrouter.ai/docs/guides/features/tool-calling). It restricts routing to the declared endpoint, disables fallback, and checks the returned provider name, model identity and token usage for each completion. Each attempt requests high reasoning with a 64,000-token output limit per request and up to 150 turns. Each call sends the request and conversation history, including prior tool output, to the provider. Use only authorized data and keep traces private.

Only the trusted controller runs on the host. Each generated Python program is streamed to a new Docker container with a clean environment, a read-only root filesystem, no network and only the writable task workspace mounted. The API key stays with the controller. Calls share files in that workspace. Each call has a 60-second limit and a 16,000-byte output limit. Use a dedicated nonproduction machine for untrusted artifacts and host-side grading.

The runner uses two CPUs, 6 GiB, the task timeout and the standard shutdown allowance. It runs one attempt at a time in repetition, task and model order. Timing includes model calls and tool startup. Record load variations and interpret timing descriptively.

## Optional private agent

To run a separate Proto campaign, [obtain a runtime](../README.md#run-the-benchmark-with-proto), build with `PROTO_RUNTIME=/path/to/runtime bash docker/build.sh` and add `--harness proto` to the plan and execution commands. This uses `business-bench:release-proto` with `proto-router-<cell>` IDs. Proto runs in a networked container with the benchmark key and a fresh home per attempt. Its tools, runtime and isolation differ from the reference agent. Report those conditions separately.

## Verify and release

- Keep every attempted outcome. An attempt with no recorded input tokens, an unexpected model name or a frozen grading error stops the study for investigation. For Proto, the usage check applies to the entire attempt. A partial request trace can still pass it. Before release, audit request coverage against the provider records and disclose any missing telemetry. Preserve interrupted records and use fresh labels for new studies. A subset produces private results and receipts only.
- The runner retains each raw grade separately. It also scores the workspace with conservative-v7 and writes a receipt containing the original result hash, scorer identity, verdict and artifact hashes to `results/<label>/receipts/`. Prices remain unknown, including for names present in the historical pricing table.
- For the complete desk inventory, the [desk exporter](../bench/export_desk_campaign.py) builds and verifies a private candidate in `results/<label>/candidate/<label>/`. Review execution failures, route evidence, file names, conflicts, exposure, timing and any exclusions before release. Publish only the reviewed campaign, ledger, summary and provenance under `results/desk/<label>/`. Run `python bench/export_desk_campaign.py --verify` and follow the [release checklist](reproducibility.md#publishing-a-new-desk-campaign) before wiring a new campaign into the website.
- To add a model, record a unique cell name, model ID, canonical slug, provider tag and weight flag in the catalog. Review and refresh the source inventory with `python bench/release_manifest.py --write`, inspect the diff, rerun the checks above and commit the reviewed version before running.
