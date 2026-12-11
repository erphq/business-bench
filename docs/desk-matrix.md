# Frontier and open-weight model evaluation

The [model catalog](../bench/desk_models.json) defines **24 proposed Proto configurations** across 18 model developers. OpenRouter classified 14 as open-weight on December 11, 2026. These are evaluation targets. Only verified, released ledgers count toward the leaderboard.

The [OpenRouter model list](https://openrouter.ai/api/v1/models) supplies IDs, canonical slugs and weight availability. Each row also selects a [provider route](https://openrouter.ai/docs/guides/routing/provider-selection) from the model’s endpoint list. The route is a request to the Proto runtime. Check the actual served revision, provider, quantization and reasoning settings in the private traces. Public availability can change, and some routes require account-specific access.

## Plan without inference

Use Python 3.11 or 3.12 and the [repository dependencies](../README.md#install-and-verify-without-calling-a-model). From the repository root, the first command prints a JSON plan entirely offline. The second reads public model and endpoint metadata without sending any task, credentials or inference requests.

```bash
python bench/desk_matrix.py --label desk-expansion
python bench/desk_matrix.py --label desk-expansion --check-routes
python -m unittest discover -s tests -p 'test_desk_matrix.py' -v
```

The default plan schedules 187 public desk tasks × three repetitions × 24 model configurations, or 13,464 attempts. Restrict `--cells` to catalog names and `--tasks` to desk task IDs for smaller studies. Each campaign arm uses the ID `proto-router-<cell>` to distinguish it from historical adapters. A single invocation uses the same Proto agent and tasks for each model. Use separate, explicitly named campaigns for other harnesses, build tasks or ERP scenarios.

## Run a small study

Execution requires a dedicated Linux host, Docker, a [separately supplied Proto bundle](../README.md#run-the-benchmark-with-proto) and a benchmark-owned `OPENROUTER_API_KEY` supplied by the environment. Use an account with an approved spending limit. Each attempt can make multiple billable requests and send synthetic task data to the selected service. The examples below schedule one smoke attempt and a separate two-model study.

```bash
PROTO_RUNTIME=/path/to/runtime bash docker/build.sh
python bench/desk_matrix.py --label smoke-glm --cells glm \
  --tasks address-standardize --runs 1 --execute 1
python bench/desk_matrix.py --label paired-desk --cells astra,glm
# Billable. Use the exact attempt count from the reviewed plan.
python bench/desk_matrix.py --label paired-desk --cells astra,glm --execute 1122
```

The runner checks the release inventory and frozen scorer before execution. It checks model revisions and endpoint capabilities before each repetition and before export. An existing label or a mismatched attempt count stops execution. It records resolved image IDs, commit, host Python and dependency versions, configuration, task list and budgets in `results/<label>/plan.json`. Retain the image archives, host and dependency inventory, CLI build, account permissions and observed tool list with the study.

Each model gets a fresh container and home per attempt. The adapter requests high reasoning, 64,000 output tokens per request and up to 150 iterations. The runner uses two CPUs, 6 GiB, the task timeout and the standard shutdown allowance. It runs one attempt at a time in repetition, task and model order. Record load variations and interpret timing descriptively. Network access remains enabled. The benchmark key is available to the container, and raw workspaces and logs must stay private.

## Verify and release

- Keep every attempted outcome. An attempt with no recorded input tokens, an unexpected model name or a frozen grading error stops the study for investigation. The usage check applies to the entire attempt. A partial request trace can still pass it. Before release, audit request coverage against the provider records and disclose any missing telemetry. Preserve interrupted records and use fresh labels for new studies. A subset produces private results and receipts only.
- The runner retains each raw grade separately. It also scores the workspace with conservative-v7 and writes a receipt containing the original result hash, scorer identity, verdict and artifact hashes to `results/<label>/receipts/`. Prices remain unknown, including for names present in the historical pricing table.
- For the complete desk inventory, the [desk exporter](../bench/export_desk_campaign.py) builds and verifies a private candidate in `results/<label>/candidate/<label>/`. Review execution failures, route evidence, file names, conflicts, exposure, timing and any exclusions before release. Publish only the reviewed campaign, ledger, summary and provenance under `results/desk/<label>/`. Run `python bench/export_desk_campaign.py --verify` and follow the [release checklist](reproducibility.md#publishing-a-new-desk-campaign) before wiring a new campaign into the website.
- To add a model, record a unique cell name, model ID, canonical slug, provider tag and weight flag in the catalog. Review and refresh the source inventory with `python bench/release_manifest.py --write`, inspect the diff, rerun the checks above and commit the reviewed version before running.
