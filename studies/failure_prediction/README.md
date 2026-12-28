# Predicting failures before a business task starts

The [four-system rehearsal](REHEARSAL.md) compares Claude Code with Codex on workspace tasks and two local Qwen models on text tasks. It uses 99 separate rehearsal inputs and leaves the original 396-case pilot commitments unchanged.

Estimate the probability that a particular system fails the required checks on new records from a familiar workflow. Compare the estimate with the system's history on that workflow. Every forecast must be recorded before the evaluated attempt.

**Offline status, 19 December 2026.** The bank, six draft run plans, controls, fitting code and scoring code have been exercised locally. There are zero new AI outcomes. The independent confirmation sample and final sample size remain open. This study leaves the website, frozen-v7, the earlier 22-workflow pilot and published results unchanged.

The [audit study and pilot commitments](AUDIT.md) cover 18 new input measures, seven pre-run forecasts per attempt and independent OpenAuditor checks on 12 workflows. The audit step is optional and runs locally after grading. Keep the two timestamped pilot registrations private and preserve their published digests.

The separate [historical backtest](HISTORICAL.md) measures how much earlier results helped on the public tasks. It leaves the new cases unscored.

## What was checked

The source is an independently generated development bank. Its 99 workflow IDs match public generators. The seeds have no mapping to the private evaluation cases on the website. [Source hashes](source.sha256) identify the starting package. [Release hashes](release.sha256) identify the repaired package. Generated workspaces, references, answers and raw receipts stay outside Git.

| Check | Observed result |
|---|---|
| Development set | 5,821 cases in 99 workflows, 40,969 required checks. Every reference solution passed. Empty, untouched and swapped answers failed on every case. |
| Expense categorization | 29 policies now clarify the treatment of Home Depot, CB2 and IKEA. Each case checks source fields and amounts and binds all 14 mandatory IDs to the current transactions. All 638 altered outputs failed. Reordered correct outputs passed. |
| Inventory | Six seeds assigned bin A14 two conflicting roles. These were regenerated at the same seeds with disjoint roles. Only these six solution packages changed. |
| Independent calculations | Recomputed 2,837 rows from inputs across 110 inventory and 28 sales tax cases. All matched. |
| Payroll | All 89 retained cases have eight distinct one-page stubs and seven August rows with reconciled net pay. The new generator includes employee IDs in PayCrest filenames. |
| Revenue reporting | The cancellation pitfall now names the actual month-specific check in 68 cases. |
| Previously rejected draws | The scratch generators recovered 43 commission, two lockbox and one payroll draw. All 46 passed controls and remain outside the development set. |
| Seed-specific mistakes | 457 rejected, three with unchanged answer values. The latter were excluded from the detection count. |
| Stress tests | Of 484 variants, 378 preserve the solution. Of the 106 difficulty changes, 83 share the underlying draw. The 23 remaining changes are excluded from paired estimates. |
| Independent generation rehearsal | One new case per workflow. All 99 passed controls. Their [input hashes](rehearsal-inputs.sha256) are excluded at confirmation registration. |

These tests establish the behavior of the checked graders. Independent subject-matter review of actual passes and failures is outstanding. The other business rules have not all been independently recalculated. A matching draw limits one confounder. Multiple controls can still differ together, so isolate one setting before claiming its causal effect.

## Draft allocation

Each row below uses three configurations and two repetitions. The proposed text panel uses the archived DeepSeek Flash, Claude Sonnet and GPT Astra routes. The workspace plan names the three September adapters. These are planning choices. Provider availability, runtime builds, access and budget must be verified before launch. Keep results separate by protocol.

| Stage | Text cases | Workspace cases | Planned attempts |
|---|---:|---:|---:|
| Pilot, four per workflow | 204 | 192 | 2,376 |
| Remaining development cases | 2,629 | 2,796 | 32,550 |
| Paired stress runs including new baseline attempts | 261 | 292 | 3,318 |

The 34,926 development attempts include the pilot. Stress adds 461 variants and 92 baseline cases. A whole workflow moves to the workspace protocol for a comparison if any included variant requires it. This affects mileage reimbursement. The confirmation stage has no assigned attempt count yet.

### Restore the verified package

Use Python 3.12 with the repository requirements, NumPy and a working LibreOffice installation. Use Poppler's pdftotext for the full process test suite. Run from the repository root. Use private output paths outside the checkout. The package has 17 pinned files. The original synthetic inputs are also available separately in the local project.

```sh
S=studies/failure_prediction
python -B "$S/restore.py" "$PACKAGE" "$RUN"
python -B -m unittest discover -s tests -p test_failure_prediction.py
```

Restore verifies the release before extracting and checks case and prompt fingerprints. It creates `bank`, `stress` and `plans`. Only the prompt text or the request and its workspace go to a participant. Keep all grading archives, metadata, registers and private plans away from participants.

### Rebuild from the original synthetic bank

These steps use a new directory. They preserve the original cases and only modify generated copies. The small generator edits fail closed when their source fragments change. All compilation commands below are offline.

```sh
export OPENPYXL_LXML=False
python -B "$S/bank.py" "$SOURCE" "$BUILD/bank"
python -B "$S/variants.py" repair "$SOURCE" "$BUILD/bank" "$BUILD/recovered"
python -B "$S/variants.py" stress "$SOURCE" "$BUILD/bank" "$BUILD/stress"
python -B "$S/prepare_cases.py" "$BUILD/bank" development
python -B "$S/prepare_cases.py" "$BUILD/stress" stress
```

Review all accepted differences in the generated mutation logs before admitting a new release. The independent verifier covers the default inventory and sales tax cases. It does not assume that stress variants use the same rules. A graded output must pass every required check.

### Collection and review

`campaign.py` defaults to offline planning. This example writes a new private plan. The restored example already has one under `plans/text-pilot`.

```sh
python -B "$S/campaign.py" "$RUN/bank" "$NEW_PLAN" pilot \
    --track text --systems deepseek-flash,sonnet,astra --reps 2
```

For a funded run only, pass the same arguments and append `--action collect --execute 1224 --max-usd "$APPROVED_USD"`. Supply OPENROUTER_API_KEY via the environment. Every plan directory has its own cumulative budget. The reused [website collector](../text104/study_calls.py) checks pinned routes and available funds, reserves each request and blocks ambiguous receipts. A new panel needs a new plan. No live route was checked during the offline rehearsal.

Replay with the same arguments and `--action grade`. The website code handles transport and file framing. The [22-workflow grader adapter](../reliability22/pilot.py) uses each generated task's own reference and checks. Format failures and cutoffs count as failures. Grader and infrastructure errors block the batch. Use `expansion` for the remaining development cases. For stress, use the stress bank and supply `--development "$RUN/bank"`.

For workspace jobs the runner is separate. Use an isolated [desk harness](../../bench/run.py) with the exact case directories, harness IDs and repetition numbers in jobs.csv. Use the development directory for stress baselines and the stress directory for variants. Preserve result.json, the workspace and the adapter receipts for each attempt. Replay with `--action grade --receipts PATH`. A timed-out agent counts as a failure. The historical adapters need separate runtimes and access. OpenRouter alone does not supply those environments. Use `--track all-workspaces` for a consistent workspace-only investigation across all workflows.

Use `diagnostics.py review STUDY` to sample across system, workflow and grader verdict. The private sampling key maps review IDs to receipts. Supply the reviewers with the request, inputs and submitted outputs labeled by review ID only. Record pass, fail or ambiguous in labels.csv. Run `diagnostics.py audit STUDY` for inverse-probability-weighted error estimates. Adjudicate disagreements before freezing a scorer. For a stress batch, `diagnostics.py stress STUDY --bank "$RUN/stress"` produces paired changes in the binary failure indicator.

## Confirmation protocol

All claims are limited to the recorded agent versions and workload. The public bank is available for development. It has 4,715 training and 1,106 validation cases. Each case and all its repetitions stay together. The pilot is wholly in training. Stress cases are outside this fit.

1. Use `diagnostics.py power PILOT --expansion EXPANSION --bank BANK` to examine planning scenarios after collecting development results. It uses family and case resampling and an assumed 15% improvement. It does not guarantee power for the joint release rule. Freeze the sample size, eligibility, stopping rule and policy for rejected draws before generating the private sample.
2. Use `variants.py fresh PACKAGE BANK FUTURE --per-workflow N --seed PRIVATE_SEED` and `prepare_cases.py FUTURE confirmation`. Select fresh seeds independently of difficulty. Log all rejected draws. Verify no overlap with development or rehearsal. Plan the same panel and protocol with campaign.py using stage confirmation.
3. Run `forecast.py register TEST FUTURE REGISTER --bank BANK --pilot PILOT --expansion EXPANSION`. The comparator with lowest grouped validation Brier error is selected from system rates, pooled workflow history and history with simple file statistics. Refit on development outcomes. Publish the resulting SHA-256 commitment in a separately timestamped record before any confirmation attempt. A local hash alone does not demonstrate priority.
4. Run confirmation with `--registration REGISTER`. Check the public commitment, replay the receipts and use `forecast.py score TEST FUTURE REGISTER`. Changed forecasts or code, mixed panels, duplicate or missing attempts, and timestamps at or before registration block scoring. Retire a test set once its results inform a change.

The model extends the September logistic solver with regularized workflow and system-by-workflow effects. Its predictors are counts from the visible request and workspace. Within-workflow centering, scaling and clipping are fitted using training data. Measures such as similar amounts, cross-file identifiers, repeated IDs, scan density and rule wording are proxies. Their value must be tested. Predictions are sorted by case, system and repetition. The protocol covers future records in familiar workflows. Testing transfer to entirely new workflows requires a separate study.

Brier error is the mean squared difference between a probability and the binary failure outcome. Weight each system and workflow equally. The proposed success rule requires at least 10% relative improvement over the frozen comparator, a paired 95% workflow-family bootstrap interval above zero, and a one-sided permutation p-value below 0.05. The test uses 10,000 bootstrap samples and 10,000 shuffles within workflows with systems and repetitions kept together. Report calibration and failures caught at a 20% review budget separately. Use independently approved loss weights and observed review performance for any financial claims.
