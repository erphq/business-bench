# Business Bench on 104 file tasks

Can a model return usable business files in one reply? We give seven models the same 104 requests, with no tools. A task passes only if every required check succeeds across all requested files. Each model gets one attempt per task, for 728 attempts in total.

## Verify the study offline

Run these commands from the repository root on Linux or macOS with Python 3.12. Install the pinned [dependencies](../../requirements.txt) once. After setup, rebuilding prompts and testing the grader require no API key or network access.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

```sh
.venv/bin/python -B studies/text104/prepare.py
.venv/bin/python -B studies/text104/grade_study.py
```

The first command rebuilds all prompts in memory and checks the [frozen plan](plan.json). It verifies the task list, exclusions, source and prompt SHA-256 hashes, parser versions and scorer fingerprint. The original interpreter was Python 3.12.14. Other 3.12 patch versions must reproduce the same data. The second command checks all 104 reference solutions against 597 mandatory checks and runs negative controls for invalid or incomplete responses. Keep Python assertions enabled.

## What the sample covers

The [selector](study_tasks.py) uses the [public catalog](../../site/src/data/tasks.json) to find explicit output filenames in each request. From the [187 file tasks](../../tasks/desk), it excludes 58 that require workbook outputs or filenames determined by the answer. The [input converter](study_inputs.py) excludes another 25 with PDF pages lacking usable text. The resulting 104 tasks form a subset selected for text compatibility.

| Task category | Tasks |
| --- | ---: |
| Spreadsheet | 28 |
| Reformatting | 26 |
| Bookkeeping | 24 |
| Drafting | 16 |
| Tooling | 9 |
| Reports | 1 |

The 399 input files include UTF-8 text, spreadsheets and PDFs. Text retains its original line endings. Spreadsheet rows include typed values, number formats, dates, merged ranges, formula text and available saved results. We never recalculate formulas. PDF conversion preserves page order and approximate spacing using the text layer. The conversion loses some layout and styling, omits graphics and uses no OCR.

Each model must produce 110 files across 104 tasks. There are 99 single-file tasks, four two-file tasks and one three-file task. The outputs include 84 CSV files, 16 Markdown files, nine HTML files and one calendar file.

The [process mapping](process-map.json) groups work by business function separately from task category. It covers 30 accounting, 12 sales, 11 HR, seven inventory, six procurement and one finance task. The other 37 tasks count toward the overall result. The process analysis leaves ranks blank for unassigned tasks and groups with fewer than five observations. The study contains no manufacturing or ERP operation tasks.

## Request and grading protocol

[Preparation](prepare.py) embeds each public request and its input files in a single message, with files sorted by relative path. It supplies the requested output names. Reference solutions and grading instructions stay out of the prompt.

[Collection](study_calls.py) checks the model and provider identities against the [previous seven-model runs](../../site/src/data/extended). It sends fresh OpenRouter requests, disables provider fallback and requests medium reasoning and a maximum of 32,768 output tokens. The default collection settings allow up to 12 concurrent requests, with at most four per model.

| Model | Requested model ID | Provider |
| --- | --- | --- |
| GPT-6.3 Astra | `openai/gpt-6.3-astra` | OpenAI |
| Claude Fable 5.2 | `anthropic/claude-fable-5.2` | Anthropic |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5.5` | Anthropic |
| Gemini 4 Neon | `google/gemini-4-neon` | Google AI Studio |
| DeepSeek V4.1 Flash 1017 | `deepseek/deepseek-v4.1-flash-1017` | Alibaba |
| Kimi K3.1 Pro | `moonshotai/kimi-k3.1-pro` | Moonshot AI |
| Qwen4 35B A3B | `qwen/qwen4-35b-a3b` | Alibaba |

[Grading](grade_study.py) creates a fresh workspace containing the original inputs and the returned file bytes. It runs the [frozen v7 scorer](../../scoring/frozen-v7/scorer.py). The scorer never executes generated code or renders returned HTML.

Single-file replies are saved verbatim. For multiple files, each file starts with its exact `<<<FILE filename>>>` marker on a separate line, in the requested order. One line break introducing the next marker belongs to the separator. All other file bytes are preserved.

Two parsing decisions were clarified during collection. A blank separator line caused a CSV reader exception, so the parser now handles the separator as described above. A missing column caused a downstream lookup error, so the grader runs the original mandatory CSV header checks first, including permitted aliases. Earlier responses were replayed under the same rules. A grader error blocks export.

| Status | Interpretation | Task credit |
| --- | --- | ---: |
| `pass` | Every mandatory check passed | 1 |
| `fail` | At least one mandatory check failed | 0 |
| `format` | Invalid file framing or required CSV headers | 0 |
| `cutoff` | Generation stopped at the token limit | 0 |

For `format` and `cutoff`, the individual checks are ungraded. An empty check count in the CSV records this distinction.

## Reading the results

- **Completion** is tasks passed divided by 104. Equal pass counts share a rank. One task changes the score by about 0.96 percentage points.
- **Cost per pass** is the sum of reported API charges for all 104 attempts, including failures, divided by tasks passed. It is undefined for zero passes.
- **Median time** includes all attempts. Provider load, caching and concurrent requests can affect time and cost.
- **Checks met** counts verified requirements. Checks vary in difficulty and can depend on each other. This measure cannot establish a model's IQ.

Each model answered each task once. Results describe these routes, tasks and conditions. They do not establish repeatability or performance on a profession as a whole. Keep these observations separate from the eight-task pilot and the historical tool-enabled campaigns.

## Sensitivity to apostrophes

This study includes all eight tasks from the earlier pilot. Each was requested afresh. We compared the original scores with one exploratory change after grading. The offline command `.venv/bin/python -B studies/text104/sensitivity.py` needs the private receipts. It verifies the identities of all 728 replies and checks for U+2019. It grades the original and a copy with U+2019 replaced by U+0027 for each of the 24 affected replies, without touching the published grades.

Only DeepSeek V4.1 Flash 1017 on `refund-apology-letter` changed, from four to five of five checks. The check for a promise of credit recognises a negated contraction with a straight apostrophe. The published score remains 85/104 under frozen v7. This sensitivity would give 86/104. Address both punctuation forms in a prospectively versioned grader, then replay all models together.

## Collect a new run

The following commands contact OpenRouter. Use a dedicated funded key with a spending limit. Supply `OPENROUTER_API_KEY` through the environment or the repository's ignored `.env` file. Set `STUDY_CAP_USD` in your shell to a positive lifetime dollar cap for this run, up to 150.

The preflight checks the prompts, provider availability, prices, key limits and credit without requesting inference.

```sh
.venv/bin/python -B studies/text104/collect.py --max-usd "${STUDY_CAP_USD:?Set a run cap in USD}"
```

**The following command makes billable requests.** The collector reserves funds before each request and limits spending to the available account credit, remaining key allowance and remaining run cap. A low cap may stop the run before completion.

```sh
.venv/bin/python -B studies/text104/collect.py --max-usd "${STUDY_CAP_USD:?Set a run cap in USD}" --execute 728 --workers 12
```

Rerun the same command to resume. The collector verifies completed observations and skips them. If a request may have been billed but its receipt is missing, collection stops for billing review. Keep the original run directory intact. Use a separate clean checkout for an independent repeat.

## Replay and audit

After collection, run the following offline commands. The first verifies the private receipts, regrades every answer, checks for any changed verdicts and exports only when all seven models have a complete run. The second recomputes the main summary metrics from the matching CSV, checks prompt hashes and ranks, and writes process and paired comparisons alongside it.

```sh
.venv/bin/python -B studies/text104/evaluate.py --replay --export
.venv/bin/python -B studies/text104/analysis.py results/text-104-summary/business-bench-104-7-models.json
```

The `-pairs.csv` file reports how many tasks both models, only one or neither passed for each of the 21 model pairs. The `-processes.csv` file gives counts, times and costs by business function.

Raw requests, responses and receipts stay in the ignored `results/text-104-december/` directory. Grades are cached in `results/text-104-grades/`. Exports go to `results/text-104-summary/`. With only the exported JSON summary and its matching CSV, you can run `analysis.py` to check the arithmetic. Independently regrading the original submissions requires the private responses and receipts.

## Rebuild the publication charts

The website and the two large downloads read the same [redacted receipts](../../site/src/data/study104.json). A public checkout can regenerate them without model access. Install the site dependencies with Bun, install Python Playwright and its Chromium browser for the Python environment on your path, and use Node.js to run the renderer. From the repository root run

```sh
(cd site && bun install --frozen-lockfile)
python3 -m playwright install chromium
node studies/text104/frontier.cjs results/text-104-summary
(cd site && bun test && bun run check && bun run build && bun run verify)
```

The renderer writes full-resolution PNG and SVG files along with smaller previews. The label offsets are specific to this study. Check both plots before updating the two publication PNGs in `site/public/` and the matching `study-104-hashes.json` in this directory. The website verifier checks that both charts, the renderer and the study data match this manifest. The study data export for a new run is `business-bench-104-7-models-receipts.json`. The website wraps the raw records in a model-level JSON object and emits a separate CSV with lowercase Boolean values. Use the original Python summary and CSV together for `analysis.py`.
