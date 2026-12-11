# Business Bench leaderboards

For a business process, which model and agent pass the most tasks, how long does an attempt take, and what does it cost?

## What counts

- A setup is a model, agent and campaign. Show the campaign date and link to its evidence. Keep repeated campaigns separate even when the model and agent names match.
- Use the released desk ledger and complete named desk campaigns on the same file tasks and frozen scorer. Do not mix application-building tasks or ERP state checks into these rates.
- The seven file categories group tasks by deliverable. The seven business processes group them by the operation requested. Review the [explicit membership list](../site/src/lib/process-rankings.ts) when adding a task. Assign at most one process. Leave ambiguous tasks in the file views.
- The provisional ERP view covers only the workflows in the pilot ledger. Show a small-sample notice on comparisons with fewer than ten tasks. This is an editorial cue, not a significance test.

## Ranking and cost

| Measure | Definition | Default order |
|---|---|---|
| Pass rate | Attempts passing every required check divided by all attempts in the setup and scope | Highest first |
| Time | Median wall-clock seconds per attempt, including unsuccessful attempts | Lowest first |
| Estimated cost | Arithmetic mean of the recorded USD estimates per attempt, including unsuccessful attempts | Lowest first |

Sort using unrounded values. Give ties the same rank and leave missing measurements unranked at the bottom. Withhold a time or cost if any observation for the setup is missing or invalid. An unpublished cost stays blank in the CSV. Never infer a price from another deployment of the same model.

Compare the measured setups descriptively. Task exposure, provider, sampling and host load differ. A highlighted model's summary uses its highest pass-rate setup in that view and quotes only that setup's time and cost.

## Interface and release

- Start at [all file tasks](https://businessbench.org/). Switch process or task type, inspect included tasks and sort the table. On mobile, switch between pass rate, time and cost.
- Select a bar or legend entry for a [model highlight](https://businessbench.org/compare/accounting/gpt-6-sol). Share copies the page URL, including the chosen metric and sort. The page has a dedicated social preview. Download PNG saves both chart panels. Export CSV includes all setups in the selected scope and their source links.
- Follow the [evaluation workflow](desk-matrix.md) and [release checklist](reproducibility.md). Only verified, reviewed ledgers go under the published results directories. A plan or provider list alone cannot add a score.
- In `site/`, run `bun install --frozen-lockfile`, `python3 scripts/export_tasks.py --check`, `bun test` and `bun run deploy:dry-run`. Preview with `bun run preview`. Check desktop and phone layouts, links, downloads, restored selections, missing costs and tied ranks. After deploying `businessbench-site`, recheck the public URLs and chart files.

See the [progress log](../STATUS.md#leaderboard-progress) for current coverage.

### Browser and deployment checks

With Python Playwright and its Chromium browser installed, run `python3 scripts/check_comparisons.py http://127.0.0.1:4321` from `site/` against the preview, then repeat against `https://businessbench.org` after deployment. The checks exercise links, clipboard content, downloads, sorting and mobile layout. Update the expected values against the ledgers when a campaign is released.

For a code or asset update with the existing Worker domains unchanged, use the [Wrangler version commands](https://developers.cloudflare.com/workers/wrangler/commands/workers/#versions) from `site/`. Run `bunx wrangler versions upload --config wrangler.jsonc` and use the returned version ID in `bunx wrangler versions deploy VERSION_ID@100% --config wrangler.jsonc`. Check `bunx wrangler deployments list` and the public site. Route changes are separate. A general `wrangler deploy` can update the Worker before reporting a zone route permission error.
