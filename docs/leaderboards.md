# Business Bench leaderboards

Which model completes the most work for a given business process, at what cost and how quickly?

## Publication rule

Use one complete, dated study across the public site, technical report, pricing tools, search index and social cards. Every published comparison must be reproducible from its attempts. When replacing a study, regenerate the reports against the new evidence or withdraw them. Never change a measurement date to the build date.

Retain earlier study materials in the repository for reproducibility. The site does not serve their results. The Worker forwards retired page links to the corresponding current section and returns HTTP 410 for withdrawn exports. A request for an old dataset must never download a different experiment.

Group tasks by deliverable and by [business process](../site/src/lib/process-rankings.ts). Assign at most one business process. Keep unassigned tasks in the overall and file category views. Disclose small samples and show coverage without a process ranking when fewer than two tasks qualify.

## Frontier models · 11 December 2026

Open the homepage, [model directory](https://businessbench.org/models) and [study](https://businessbench.org/completion/104) with the same 104-task comparison. Give all seven models one reply per task, no tools and a requested 32,768-token limit. Use the [study plan](../studies/text104/README.md) and [public records](../site/src/data/study104.json). Require 728 matched receipts. Rank models by tasks passing every required check, preserve ties and place the faster model first in a tie. Count cutoffs and format errors as missed tasks. Include failures in both median time and total spend per success.

Plot completion vertically. Use a logarithmic horizontal axis. Cost per pass increases from left to right, placing lower-cost, high-completion models at the upper left. The speed view keeps faster responses at the upper right. The dashed curve connects models that no other observed model matches or beats on both displayed measures with at least one strict improvement. It does not predict intermediate performance. The green area shows the two visible limits. The matching list applies all three limits together. Start with 80% completion, 10 US cents per pass and 30 seconds median time. Accept user changes and a reset to those defaults. Report mandatory checks as a separate measure. Never infer an IQ score.

Offer one PNG per model, filtered charts and CSVs, and all 21 pair charts. Each pair compares the same task IDs and reports both successes, each model’s exclusive successes and shared misses. The 104 file tasks cover five business processes with at least five examples each. The lone finance case contributes to the overall score. None of these 104 tasks covers manufacturing.

### Homepage comparisons

Lead with the measured cost, speed and completion difference between Astra and Neon. Link to the paired evidence. Use the same pair by default. Prioritize rankings on phones. Link only to measured examples. Of the 104 tasks, 66 belong to five ranked processes, 37 have no process label and one is in finance.

Choose one task group across the chart, ranking, head-to-head view, examples and attempt records. Apply the open-weight filter after computing ranks. Keep the task group, weight filter, targets, horizontal axis, pinned model, sort order and pair in share links. Keyboard activation and clicks pin a model. Pointer movement previews it temporarily.

Keep CSV model blocks, ranking graphics and embeds in the displayed order. Ranks always reflect task completion. Missing costs sort last in either direction. Generate custom plot and pair images from the selected totals. Clearly identify the full-study fallback when scripts are disabled.

### Study pages and costs

For [Neon vs Astra](https://businessbench.org/vs/gemini-4-neon-vs-gpt-6-3-astra), match all 104 task IDs, prompt hashes and required check counts. Group tasks by which models passed. Include failed attempts in each bill and compute the difference in microdollars before rounding. Divide the spending gap by the difference in passes to get the cost per additional success across the batch. Show each model’s own cost per pass separately. Publish the paired CSV, high-resolution chart and social preview from the same records.

Use “Model performance across business processes” on the study, homepage, link preview and main downloads. Display the number of models, file tasks and attempts together. Use “Case library” for catalogue links in navigation. Keep the evaluation library separate from measured results. Each model profile at `/models/study/<id>` links to six comparisons and the attempt ledger. Each of the 187 file pages shows the December results or the exclusion reason recorded in the plan. Filter the task library with `/tasks?study=104#desk`.

On `/pricing` and `/cost-calculator`, show measured cost per pass, completion and median time together. Multiply the unrounded cost per pass by the requested number of successes for the projection. Measure spending from the selected attempts, including failures. Show no projection for a model with zero passes. State how caching, failures and the task mix affect interpretation.

### Case catalogue

The [case library](https://businessbench.org/cases) lists only the 7,978 evaluation cases from 122 templates across seven processes. Apply the same selection to the page, coverage totals, public index and filtered downloads. Keep stable case and workflow IDs. Redirect old links from `/tasks/10000`. Exclude the 2,022 development cases and their templates from evaluation. Offer seven practice ZIPs separately. Keep evaluation files and answers private. There are no model scores for this collection.

## Release checks

From `site/`, run `python3 scripts/export_tasks.py --check`, `bun test` and `bun run deploy:dry-run`. The build checks receipt dates, routes, prompt and file hashes, complete model coverage, study downloads, retired content, page links, search metadata and the sitemap. Regenerate the two main charts and their hash manifest with the [study renderer](../studies/text104/frontier.cjs) when changing inputs or chart text.

### Browser and deployment checks

With Python Playwright and its Chromium browser installed, run `python3 scripts/check_comparisons.py http://127.0.0.1:4321` from `site/` against the preview, then repeat against `https://businessbench.org` after deployment. The checks exercise links, clipboard content, downloads, sorting and mobile layout. Update the expected values against the ledgers when a campaign is released.

For a code or asset update with the existing Worker domains unchanged, use the [Wrangler version commands](https://developers.cloudflare.com/workers/wrangler/commands/workers/#versions) from `site/`. Run `bunx wrangler versions upload --config wrangler.jsonc` and use the returned version ID in `bunx wrangler versions deploy VERSION_ID@100% --config wrangler.jsonc`. Check `bunx wrangler deployments list` and the public site. Route changes are separate. A general `wrangler deploy` can update the Worker before reporting a zone route permission error.
