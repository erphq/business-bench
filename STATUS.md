# Status

[Model performance across business processes](https://businessbench.org/completion/104) · 11 December 2026 · 7 models · 104 file tasks · 728 attempts

## Leaderboard progress

- Updated the homepage to lead with the measured Astra and Neon trade-off. Linked the process and file filters across the chart, rankings, examples, pair comparison and attempt records. Brought rankings forward on mobile.
- Added adjustable cost, time and completion limits, shareable pinned selections and downloads that follow the displayed sort. Check all 24 task and weight selections in all six sort orders during site verification.

[Publication rules](docs/leaderboards.md) · [Study protocol](studies/text104/README.md) · [Attempt records](site/src/data/study104.json)

- Rebuilt rankings, costs, task results, methods and the technical report from the same measured study. Retired the pilot reports and repeatability comparison. One reply per task cannot measure run-to-run consistency.
- Published rankings for five business processes and six file categories. Finance has one eligible task. Manufacturing and extraction have none.
- Separated scores from untested specifications and the 7,978 synthetic evaluation cases. The case library contributes no model results.
- Added release checks for current study identity, complete exports, withdrawn content and social previews. Old data files are no longer served by the site.

### Implementation log

- Added sortable rankings for all 187 file tasks, seven file categories, seven business processes and the separate ERP pilot. The five file setups have 2,805 attempts across two campaigns. Only two setups have published costs.
- Assigned 132 tasks by business operation. Accounting has 50, procurement 15, inventory 9, manufacturing 2, sales 26, HR 17 and finance 13. The other 55 remain in the file views. Manufacturing has four setups tied on six attempts each.
- Generated 62 comparison pages with matching downloadable PNGs and social previews, plus 16 CSV exports. Checked desktop and mobile layouts, sorting, highlighting, sharing and downloads.
- Validated the planned routes for 24 models, including 14 open-weight models. A complete run would take 13,464 attempts. These route checks produced no model results.
- Deployed to `businessbench-site` on the existing domains. Verified all 62 comparison URLs, 62 charts, 62 link previews and 16 CSV files against the build. The browser checks passed on the live site at 1440 and 390 pixels and with JavaScript disabled.

### Study development · 2026-12-11

- Added [Gemini 4 Neon vs GPT-6.3 Astra](https://businessbench.org/vs/gemini-4-neon-vs-gpt-6-3-astra) with paired results, downloadable evidence and a shareable chart. Neon passed six tasks Astra missed and missed two Astra passed. The four additional passes cost $10.95 across the batch. The 93 tasks both passed account for 92.3% of the spending gap.

- Updated the homepage, chart exports and study with the title “Model performance across business processes”. Named the catalogue “Case library” in navigation and moved the case counts into the library details. Added seven searchable model profiles, a cost per success calculator and December results or explicit exclusions on all 187 file tasks. Comparison pages distinguish the measured December groups from September agent runs. Historical research stays available with its original scope.

- The [case library](https://businessbench.org/cases) and CSV now contain only the 7,978 evaluation cases from 122 templates across seven business functions. The 2,022 development records remain in the source catalogue. Seven examples are available separately. Reference checks passed, and both blank and swapped answers failed. Model evaluations and external review remain pending.
- Added an interactive [104-task study](https://businessbench.org/completion/104), downloadable cost and speed plots, process filters, a task-by-task comparison of every model pair and the [evaluation code](studies/text104/README.md). The [pilot](https://businessbench.org/completion) remains available separately.
- Replayed 728 receipts for the 104-task comparison. OpenRouter reported $75.53. Gemini 4 Neon passed 99 tasks, GPT-6.3 Astra 95 and Claude Fable 5.2 93. Astra was fastest at 11.6 seconds median. Claude Sonnet 5.5 and DeepSeek V4.1 Flash 1017 each passed 85, with 67 shared successes. Kimi K3.1 Pro passed 75 and Qwen4 35B A3B passed 61.
- Changed the cost axis to increase left to right across the interactive chart, share card and downloads. Kept faster responses to the right in the time view.

- Checked the September repeatability table against 1,683 receipts. Separated 187 task outcomes from 561 per-attempt results per setup. Documented the timeout rule and original grading differences. Published a separate [punctuation sensitivity check](studies/text104/sensitivity.py) for the 104-task study. It changed one verdict in an offline replay. The published scores retain the frozen rules.

### Earlier updates · 2026-12-11

- Promoted the [seven-model follow-up](https://businessbench.org/completion) to the homepage and model directory. The [23-model study](https://businessbench.org/completion/8192) retains its own ranks, filters, downloads and evidence. Added seven model charts and nine filtered chart and CSV pairs for the follow-up. Documented Neon’s cutoffs and Astra’s cached input. This update used existing records with no new API calls.

- Verified 184 primary responses across 23 models. Of these, 103 passed, 70 reached the output limit and 11 finished with failed checks. OpenRouter reported $7.643354 in primary charges and $4.157679 for 56 follow-up requests. The combined cost was $11.80. The [published charts](https://businessbench.org/research) preserve tied ranks and separate limits.

- Restored the Business Bench introduction. Added the [cross-provider study](https://businessbench.org/completion), per-model charts, process filters, cost per completed file and task-level evidence. Recorded actual charges, including cutoffs and failed files.
- Ran seven models again on all eight tasks with 32,768 tokens. Those models completed 50/56 files, compared with 41/56 at 8,192 tokens. [Study design and reproduction](docs/direct-routes.md).
- Completed a separate [single-response pilot](https://businessbench.org/completion#cli) of 24 attempts. GPT-6.3 Astra and GPT-6.2 Sol each passed 8/8, GPT-6 Luna 1/8. The [study note](docs/completion-study.md) explains the public verification and unavailable task prices. The [cross-provider study](docs/direct-routes.md) has a separate runner for the same eight prompts.
- Lead with verified task completion and business workflows. Keep price estimates separate. Track non-brand search impressions and clicks where Search Console is connected.
- Verified 23 dated API rates for the [process cost chart](docs/leaderboards.md#current-prices-and-cost-per-100-attempts). Estimate token costs per 100 attempts using fixed usage from 1,188 historical attempts on 132 tasks. Keep these estimates separate from measured results.
- Added three historical model profiles, three pairwise comparisons, a searchable task library and a calculator for cost per attempt and per pass. Only two file setups have complete historical cost estimates.
- Made the public reference agent the default for the 24-model plan. Execution needs Linux, Docker and a benchmark-owned OpenRouter key with a spending limit. The private agent is optional. Offline tests and public route checks passed. The 187-task tool-enabled evaluation across all 24 models has yet to run.

## Published evidence

| Track | Implemented inventory | Published evaluation | Boundary |
|---|---|---|---|
| Desk | 187 tasks | `complete-desk-comparison-2026-09-16`: 561 attempts per system; Proto + DeepSeek V4.1 Flash 507 accepted, Codex + GPT-5.6-sol 473. `complete-desk-comparison-2026-09-28`: 561 attempts per system; Proto + DeepSeek V4.1 Flash 502 accepted, Proto + gpt-6-sol 495, Codex + gpt-6-sol 487 | Development-exposed fixtures and a retrospective common scorer. The release compares different models and non-contemporaneous cohorts; the later campaign matches model, account and host for the gpt-6-sol pair, but its repetitions ran under different loads |
| OpenRouter | 104 text-compatible file tasks | [Seven-model records](site/src/data/study104.json) | One response, no tools, no repeats. Time and cost depend on the provider and routing. |
| OpenRouter pilot | Eight selected desk tasks | [Primary](site/src/data/frontier) and [higher-limit](site/src/data/extended) ledgers | One attempt at each tested limit. No tools. Account for caching, provider settings and service load. |
| Single-response pilot | Eight selected desk tasks | [Ledger](site/src/data/direct-pilot.json) with one attempt per requested model and task | No tools, no repeats, no per-attempt charges available |
| Build | 20 task packs, each with three changes | No completed acceptance-validated campaign | Packs and probes are available; application correctness has not been established by a published build evaluation |
| Process | Nine tasks including six clerical pilot tasks | `pilot-process-2026-09-27`: the six pilot tasks at seed 0, five repetitions per system; both systems 30/30, zero recorded breaches | Local mode, no practitioner review, three tasks without published results |

The desk ledger retains original and frozen verdicts: 447 versus 431 original passes,
507 versus 473 under `conservative-v7`. The research paper separates complete
acceptance, partial-check fractions, repeated success, workload composition, evaluator
sensitivity, and resource use. [Evidence map and verification commands](docs/reproducibility.md).

The 28 September desk campaign ran Proto and Codex on gpt-6-sol at high reasoning, on the
same subscription account and host, three repetitions of all 187 tasks. Proto passed 495
of 561 attempts and Codex 487: a paired difference of +1.4 points with a descriptive
interval of −1.8 to +4.8. A third cell, Proto on DeepSeek V4.1 Flash through DeepSeek's own
API, passed 502. It is not pooled with the release. Its ledger and conditions are in
[`results/desk/complete-desk-comparison-2026-09-28/`](results/desk/complete-desk-comparison-2026-09-28/).

The process pilot names Proto CLI 0.2.119 and Codex CLI 0.158.0-alpha.2.1, both using
gpt-5.6-sol through a ChatGPT subscription. Its median attempt times are 290 s and
164 s; these are observations from the released local pilot, not isolated estimates
of harness efficiency. Its ledger and exact conditions are in
[`results/process/pilot-process-2026-09-27/`](results/process/pilot-process-2026-09-27/).

An earlier four-arm `full-1` snapshot exists in Git history. Its original-grader
results are not pooled with the current frozen-scorer comparison.

## Implemented without a new score claim

- bb-erp, process runner, state/audit checks, oracle and negative-control validation.
  The runner starts local processes; process container isolation is still planned.
- `ap-invoice-backlog`, the first analyst-band process task, with 16 negative controls.
  Its source and validation are distinct from a completed agent campaign.
- `plan_feasible`, `forecast_error`, and `not_fooled`, plus planning, event-log and
  adversarial generator helpers. These are infrastructure for the [v2 design](docs/v2/README.md),
  not a released 100-task v2 suite or a human baseline.
- The wiki site, shared paper manuscript, generated Markdown/TeX, and published PDF.
  CI builds the site and paper; a successful build alone is not a live deployment check.
- Measurement science and grader integrity ([docs/measurement-science.md](docs/measurement-science.md)):
  - trap switches and per-trap mutants on 71 desk generators, and difficulty settings on 10 saturated tasks;
  - measurement graph, difficulty model, delegation-envelope and renewable-benchmark tooling, and a failure-triage queue;
  - metamorphic tests and a scorer-change gate;
  - bb-erp property, crash and replay tests, and fault injection;
  - two new process tasks, belief revision and need-to-know;
  - policy registries that regenerate every process handbook.

  With no flags, generators, runner and grader behave as before. The first agent runs and the pre-registered trap
  forecast recorded there are development observations, not a published campaign.

## Next evidence to obtain

1. Independently review accepted and rejected artifacts, including plausible wrong
   outputs and valid alternatives. Publish sampling rules and adjudications, with
   false-acceptance and false-rejection estimates under that sampling design.
2. Review the process handbooks and exceptions with practitioners. Expand beyond the
   saturated six-task local pilot only with reviewed contracts and documented isolation.
3. Freeze scorer, fixtures, environments and configurations before a new campaign.
   Separate fixed-fixture repetition, new seeded instances and held-out templates;
   control model and environment when claiming a harness comparison.
4. Execute the proposed human baseline and a complete build acceptance campaign.
   Protocols and budget estimates exist; participant recruitment, completed attempts,
   and independent verdict records are not established by this repository.
5. Record effective runtime/image/dependency and skill configuration per attempt.
   The adapters accept environment overrides, and current homes differ across tracks.

The planned sequence and non-goals are in [GOALS.md](GOALS.md). Historical design
documents describe intended extensions; their status notes distinguish those plans
from the inventory and campaigns above.
