# Business Bench leaderboards

For a business process, which model and agent pass the most tasks, how long does an attempt take, and what does it cost?

## What counts

- A setup is a model, agent and campaign. Show the campaign date and link to its evidence. Keep repeated campaigns separate even when the model and agent names match.
- Use the released desk ledger and complete named desk campaigns on the same file tasks and frozen scorer. Do not mix application-building tasks or ERP state checks into these rates.
- The seven file categories group tasks by deliverable. The seven business processes group them by the operation requested. Review the [explicit membership list](../site/src/lib/process-rankings.ts) when adding a task. Assign at most one process. Leave ambiguous tasks in the file views.
- The provisional ERP view covers only the workflows in the pilot ledger. Show a small-sample notice on comparisons with fewer than ten tasks. This is an editorial cue, not a significance test.

## Frontier models · 11 December 2026

Open the homepage, [model directory](https://businessbench.org/models) and [study](https://businessbench.org/completion/104) with the same 104-task comparison. Give all seven models one reply per task, no tools and a requested 32,768-token limit. Use the [study plan](../studies/text104/README.md) and [public records](../site/src/data/study104.json). Require 728 matched receipts. Rank models by tasks passing every required check, preserve ties and place the faster model first in a tie. Count cutoffs and format errors as missed tasks. Include failures in both median time and total spend per success.

Plot completion vertically. Use a logarithmic horizontal axis. Cost per pass increases from left to right, placing lower-cost, high-completion models at the upper left. The speed view keeps faster responses at the upper right. The dashed curve connects models that no other observed model matches or beats on both displayed measures with at least one strict improvement. It does not predict intermediate performance. The green area is an illustrative target of 80% completion at up to 10 US cents per success or 30 seconds median time. Report mandatory checks as a separate measure. Never infer an IQ score.

Offer one PNG per model, filtered charts and CSVs, and all 21 pair charts. Each pair compares the same task IDs and reports both successes, each model’s exclusive successes and shared misses. Keep the archive and pilot separate from these comparisons. The 104 file tasks cover five business processes with at least five examples each. The lone finance case contributes to the overall score. None of these 104 tasks covers manufacturing.

### Study pages and costs

For [Neon vs Astra](https://businessbench.org/vs/gemini-4-neon-vs-gpt-6-3-astra), match all 104 task IDs, prompt hashes and required check counts. Group tasks by which models passed. Include failed attempts in each bill and compute the difference in microdollars before rounding. Divide the spending gap by the difference in passes to get the cost per additional success across the batch. Show each model’s own cost per pass separately. Publish the paired CSV, high-resolution chart and social preview from the same records.

Use “AI performance across business processes” on the study, homepage chart, link preview and main downloads. Display the number of models, file tasks and attempts together. Use “Case library” for catalogue links in navigation. Keep the evaluation and development counts separate from measured model results. Each model profile at `/models/study/<id>` links to six comparisons and the attempt ledger. Each of the 187 file pages shows the December results or the exclusion reason recorded in the plan. Filter the task library with `/tasks?study=104#desk`.

On `/pricing` and `/cost-calculator`, show measured cost per pass, completion and median time together. Multiply the unrounded cost per pass by the requested number of successes for the projection. Keep the rate card and September volume estimates separate. State how caching, failures and the task mix affect interpretation.

### Case catalogue

The [case library](https://businessbench.org/cases) lists only the 7,978 evaluation cases from 122 templates across seven processes. Apply the same selection to the page, coverage totals, public index and filtered downloads. Keep stable case and workflow IDs. Redirect old links from `/tasks/10000`. Exclude the 2,022 development cases and their templates from evaluation. Offer seven practice ZIPs separately. Keep evaluation files and answers private. There are no model scores for this collection.

### Eight-task pilot

Use `/completion` for the earlier cross-provider task study. The unit is a complete file. Require all eight observations per model, identical input hashes, a fixed provider, recorded charges and the frozen scorer. Include length cutoffs as failed deliverables. Rank by completed tasks, preserve ties and calculate cost per pass from all charges including failures. Use elapsed request time for the median. The four filters cover four accounting tasks, two HR tasks, one inventory task and one sales task. State each denominator.

The [pilot rankings](https://businessbench.org/completion) open with the 32,768-token follow-up. Only the seven retested models appear there. Use fresh responses from the [follow-up ledgers](../site/src/data/extended). The [original ranking](https://businessbench.org/completion/8192) contains 23 models at 8,192 tokens from the [primary ledgers](../site/src/data/frontier). Show each run’s cutoffs and cached input alongside its charges.

Use `/extended` for the higher-limit pilot exports and `/frontier` for the original. Filtered files under `/studies/` use the prefix `extended-` only for the follow-up. Preserve earlier model links by routing `/completion#api-{cell}` to the original ranking. Keep the cohorts separate. Link the [two-limit chart](https://businessbench.org/limits.png) to [research](https://businessbench.org/research). Provide downloadable charts for each model, scoped CSV and PNG downloads, share links, the scorer and the [study protocol](direct-routes.md).

## Codex CLI pilot · 11 December 2026

The [Codex CLI ranking](https://businessbench.org/completion#cli) uses the [24-attempt ledger](../site/src/data/direct-pilot.json). Rank requested models by tasks passing every required check. GPT-6.3 Astra and GPT-6.2 Sol tied at 8/8. GPT-6 Luna passed 1/8. Show the median of all eight elapsed times per model and leave subscription charges blank. Keep this one-response, no-tool pilot separate from September campaigns and from [cross-provider evaluations](direct-routes.md). Follow the [study note](completion-study.md) for verification.

## Ranking and cost

| Measure | Definition | Default order |
|---|---|---|
| Pass rate | Attempts passing every required check divided by all attempts in the setup and scope | Highest first |
| Time | Median wall-clock seconds per attempt, including unsuccessful attempts | Lowest first |
| Estimated cost | Arithmetic mean of the recorded USD estimates per attempt, including unsuccessful attempts | Lowest first |

Sort using unrounded values. Give ties the same rank and leave missing measurements unranked at the bottom. Withhold a time or cost if any observation for the setup is missing or invalid. An unpublished cost stays blank in the CSV. Never infer a price from another deployment of the same model.

Compare the measured setups descriptively. Task exposure, provider, sampling and host load differ. A highlighted model's summary uses its highest pass-rate setup in that view and quotes only that setup's time and cost.

## Discovery

- Lead with current model names such as GPT-6.3 Astra and practical questions about work such as reconciling bank statements or processing invoices. Link the price chart to the underlying rates. Link historical scores to dated campaigns.
- Use `/models` for current profiles, pilot results, dated API rates and historical profiles. Keep the three September comparisons under `/vs/<pair>`. Show each setup separately, including repeatability, agent, date and available costs. Let people search `/tasks` by workflow, deliverable or role and inspect the checks.
- In `/cost-calculator`, scale the two published historical cost estimates by attempt volume. For cost per pass, divide estimated spending across all observed attempts, including failures, by observed passes. Leave it unavailable for zero passes or missing costs.
- Where Search Console is connected, track impressions and clicks from queries that omit the Business Bench name. Group them by model, workflow and landing page to guide the next comparisons.

## Current prices and cost per 100 attempts

At `/pricing`, compare 23 named model routes using the [dated price snapshot](../site/src/lib/api-prices.json). Refresh with `python3 site/scripts/snapshot_prices.py`, review the diff and verify with `--check`. Keep the [script](../site/scripts/snapshot_prices.py) and snapshot under version control. Include route sources, date, cache-read prices, discounts already included and DeepSeek’s weekend UTC rates in the chart or accompanying data.

Hold usage fixed across routes. The [September 28–29, 2026 ledger](../results/desk/complete-desk-comparison-2026-09-28/) supplies 1,188 attempts across 132 file tasks, three setups and three repetitions. For each process or the combined workload, subtract cache reads from total input to get uncached input. Sum each token type across all attempts, including failures. Rates are USD per million tokens.

`USD per 100 attempts = 100 × (uncached inputs × input rate + cache reads × read rate + outputs × output rate) / (attempts × 1,000,000)`

For a no-cache comparison, charge all input tokens at the uncached rate. Use standard text rates for prompts up to 32,000 input tokens. Exclude long-context charges, cache writes, tools, infrastructure and volume pricing. Actual token counts and cache hits vary by model and provider. This estimate measures price differences only. It supplies no new scores or historical costs.

## Interface and release

- Start at [all file tasks](https://businessbench.org/). Switch process or task type, inspect included tasks and sort the table. On mobile, switch between pass rate, time and cost.
- Select a bar or legend entry for a [model highlight](https://businessbench.org/compare/accounting/gpt-6-sol). Share copies the page URL, including the chosen metric and sort. The page has a dedicated social preview. Download PNG saves both chart panels. Export CSV includes all setups in the selected scope and their source links.
- The [24-model evaluation plan](desk-matrix.md) defaults to the public reference agent. Use `--harness proto` for a separate optional campaign. Follow the [release checklist](reproducibility.md). Only verified, reviewed ledgers go under the published results directories. A plan or provider list alone cannot add a score.
- In `site/`, run `bun install --frozen-lockfile`, `python3 scripts/export_tasks.py --check`, `bun test` and `bun run deploy:dry-run`. Preview with `bun run preview`. Check desktop and phone layouts, links, downloads, restored selections, missing costs and tied ranks. After deploying `businessbench-site`, recheck the public URLs and chart files.

See the [progress log](../STATUS.md#leaderboard-progress) for current coverage.

### Browser and deployment checks

With Python Playwright and its Chromium browser installed, run `python3 scripts/check_comparisons.py http://127.0.0.1:4321` from `site/` against the preview, then repeat against `https://businessbench.org` after deployment. The checks exercise links, clipboard content, downloads, sorting and mobile layout. Update the expected values against the ledgers when a campaign is released.

For a code or asset update with the existing Worker domains unchanged, use the [Wrangler version commands](https://developers.cloudflare.com/workers/wrangler/commands/workers/#versions) from `site/`. Run `bunx wrangler versions upload --config wrangler.jsonc` and use the returned version ID in `bunx wrangler versions deploy VERSION_ID@100% --config wrangler.jsonc`. Check `bunx wrangler deployments list` and the public site. Route changes are separate. A general `wrangler deploy` can update the Worker before reporting a zone route permission error.
