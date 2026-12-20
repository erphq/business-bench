# Audit checks and pre-run forecasts

**19 December 2026 · Offline development study.** The 396 cases are unchanged and have no new agent outcomes. The original grader still owns pass and fail. The optional independent review explains discrepancies. It cannot alter the score or supply inputs to a forecast.

## What was measured

I reran the [historical comparison](HISTORICAL.md) across five held-out workflow-family folds. Lower Brier error is better. The text study covers 728 responses across 104 tasks. The September desk comparison covers 1,683 attempts across 187 tasks. The response panel and input hashes are checked by `history_sources.py`.

| Cross-family predictor | Text | Desk |
|---|---:|---:|
| System rate | 0.13892 | 0.10476 |
| Original 23 features, penalty 8 | 0.14689 | 0.10388 |
| File size and format, plus text prompt length when applicable, penalty 8 | 0.13629 | 0.10158 |
| Same context with stronger shrinkage, penalty 32 | 0.13583 | 0.10152 |
| Context plus 18 risk measures, penalty 32 | 0.13761 | 0.10453 |

Relative to the original 23 features, the simpler context model at penalty 32 reduced error by 7.5% on text (paired 95% interval 0.7% to 14.7%) and 2.3% on desk (−2.1% to 7.2%). The intervals resample whole families with fixed predictions. They omit refitting and model selection uncertainty. Audit measures failed to beat that simpler model on both panels. These are exploratory comparisons on previously studied public data. There is only one input draw per historical workflow, so this cannot test discrimination between new cases in a familiar workflow.

**Decision.** Keep a forecast using context and earlier performance as the primary pilot candidate. Compare it against earlier performance alone. Separately compare the addition of the audit measures against the context and history candidate. Keep all methods visible. Do not infer that an indicator of a problem in source data predicts an agent mistake.

## Input measurements

`risk_bank.py` verifies workspace and request hashes. The extractor receives just the request and workspace. It uses CSV, visible workbook sheets and dated text notes. It does not read answer files, hidden generation settings, check metadata, later responses or auditor judgments. Existing feature tables, the pilot split and published scores stay untouched.

| Measure | Definition and interpretation |
|---|---|
| shared_prefix | Fraction of distinct multi-part identifiers lost if the final dash component is removed. Keep complete keys for joins. |
| ambiguous_value, unmatched_value | Proportion of amounts with multiple, or no, candidates within 1% in other files of the same currency group. A one-cent minimum radius applies. This is a proximity heuristic. Unknown currencies form a separate group. |
| conflicting_value | Share of comparable cross-source fields that differ, including policy coverage dates and purchase estimates versus bills. Differences may be legitimate. |
| stale_order | Proportion of adjacent dated note entries in descending order. A proxy for old information appearing later in the text. |
| period_crossing, month_edge | Share of comparable rows spanning calendar months and dates in the first or last two days of a month. |
| threshold_edge | Share of start dates on the 15th or 16th when the visible instructions specify a 15th-day boundary. |
| source_overlap, key_reuse | Cross-file key overlap and repeated occurrences of full identifiers. |
| value_concentration, reversal_share | Largest absolute value as a fraction of absolute values within currency, weighted by item count, and share of negative monetary fields. |
| prefix_variation, remittance_conflict | Bills with a nonnumeric invoice prefix and credits whose recognized reference disagrees with an amount that fits another invoice. |
| bin_overlap, incomplete_price | Shared bins on count sheets and stock identifiers without a parseable receipt cost. |
| blank_fields, duplicate_rows | Blank cell rate and repeated row rate in structured data. |

Support counts accompany every feature. Zero observations mean unavailable. For the prospective fit, measured values are centered within workflow using training observations only. Missing evidence contributes zero after centering. The model clips differences, ignores unsupported or constant columns and uses stronger shrinkage for the new coefficients. Across 5,821 cases, at least one rate varied in 75 of 99 workflows. The same count held on the pilot. Some measures, including conflicts, had support but no within-workflow variation. The remaining workflows can still use the history and size baselines.

## Frozen exploratory pilot

The two digests below commit to the private, timestamped prediction packets for the existing plans. They include one probability per method per planned attempt, sorted by case, system and repetition. Both repetitions receive the same forecast. A new route, input, scorer, or plan needs a new packet before any attempts. Preserve the original commit for scoring. Public commitments alone cannot authenticate provider timestamps.

| Plan | Cases | Attempts | SHA-256 of canonical registration record |
|---|---:|---:|---|
| Text | 204 | 1,224 | `231cc8654450a17a66cb0d6ec58f8051b48d05549a8298200a83ced8c8696fb3` |
| Workspace | 192 | 1,152 | `7c52f3b4ef1f33847e7624fea76c5e30fd1bb7a0fc50f5b664941191f3ed92e6` |

For each workflow, estimate slopes from archived families in the other four folds. Use only the matching historical protocol. Clip new inputs to five training standard deviations. Missing risk values receive the training mean. Seven forecasts cover system rate, history, 23 original measures, context, context plus risks, and both context models combined with history. For a model probability p and f historical failures in n attempts by the same system on the corresponding public task, the history-adjusted forecast is (6p + f) / (6 + n). The prior strength is a design choice. System names may span different builds or providers. Archived grades never become labels on new cases.

The pilot comparison reports Brier error, calibration, capacity at a 20% review budget, paired family intervals and a within-workflow permutation diagnostic. The permutation tests forecast association, not the incremental contribution of a single feature. The pilot remains part of development. Only the independent confirmation protocol can support the predeclared performance claim.

## Independent review

Use a separate clean local OpenAuditor checkout at revision `1ef92c5cb88c17a9ed9e5729c852d52c6c583e20` if available. The integration uses the versioned Python core with questions disabled. It requires no hosted calls, credentials or model backend. The standard benchmark, predictors and public tests do not require this optional checkout.

| Workflow | Independent checks |
|---|---|
| Duplicate invoice finder | Resolve vendor names and clerk prefixes. Compute ordered duplicate pairs and amounts using the case policy. Retain OpenAuditor’s financial rule as a separate source diagnostic. |
| Payments match and v2 | Reconcile open balances, split payments, repeated bank exports and allocation keys. Also check v2 unapplied amounts, card fees and wire tolerances. |
| Payroll journal | Recheck employee totals, withholding accounts, garnishments, cash, account membership and debit-credit balance. |
| Month-end accruals | Check August AP exclusions, supporting references and the stated minimum. |
| Sales tax liability | Recompute tax by jurisdiction, certificate dates and effective rates under the case rules. |
| Inventory count | Reperform relabeling, count deduplication, units and variance. |
| Inventory valuation | Trace on-hand units and latest receipt cost by SKU. |
| Bank reconciliation | Check the statement balance, service charge, interest and bank descriptions. |
| Deferred revenue | Verify submitted contract IDs and annual fees. |
| Prepaids | Tie start dates and premiums to the register. |
| Loan schedule | Tie amounts and lender splits to the posting dates. |

The checks cover 547 development cases including 48 pilot cases. The other 87 workflows return unresolved for business review. These are partial tests. They do not validate all workbook formulas, classify every account, or establish completeness of every schedule. Changed stress policies are excluded. The audit output records checked fields, comparisons and source references. A location match says only that the value occurred in the source. Missing evidence, unsupported formats and unresolved assertions are kept distinct from an exception. Unresolved work needs review.

The file-based controls found no exceptions on the 547 reference submissions, flagged all 547 targeted changes and referred all 547 missing submissions. Each change tests one rule, including a balanced but misclassified payroll entry. The independent financial pack found 236 of the 290 expected invoice pairs after prefix cleanup and raised 24 additional flags. These differences follow from different policies and do not override BusinessBench's 10-day rule.

Only comparable USD fields get signed differences. The largest absolute single-field difference can be compared to an optional positive threshold supplied per workflow. No threshold means unrated. This diagnostic does not estimate loss or statutory materiality. Never add overlapping fields or both sides of a journal. A trusted agent log can be checked separately for scope and approvals. An absent log leaves action review unmeasured.

## Reproduce offline

Set `RUN` to the private restored package from the [study guide](README.md). Set `OUT` to a fresh private path and `OA` to the optional checkout. The historical backtest and input extraction use the public dependencies. Do not expose the reports, solutions, plans or forecasts to agents.

```sh
S=studies/failure_prediction
umask 077
mkdir -p "$OUT"
python -B "$S/risk_bank.py" "$RUN/bank" "$OUT/bank"
python -B "$S/risk_bank.py" "$RUN/stress" "$OUT/stress"
python -B "$S/risk_backtest.py" "$OUT/history.json"
PYTHONPATH="$OA" python -B "$S/audit_controls.py" "$RUN/bank" "$OUT/controls"
BB_TEST_OPENAUDITOR=1 PYTHONPATH="$OA" python -B -m unittest discover -s tests -p test_audit_prediction.py
```

For a new pilot plan only, create new timestamped registrations before collection. For existing frozen plans use the matching saved packets and published digests above. The following commands do not collect answers.

```sh
for t in text workspace
do
    python -B "$S/pilot_forecast.py" register "$RUN/bank" "$RUN/plans/$t-pilot" "$OUT/$t.json" --risks "$OUT/bank"
done
```

After the original grade step, replay with the exact original campaign arguments and `--action audit`. Keep the original workspace receipt path for workspace plans. This example reviews the text plan. `DIGEST` must equal the recorded commitment for the chosen plan.

```sh
T="$RUN/plans/text-pilot"
PYTHONPATH="$OA" python -B "$S/campaign.py" "$RUN/bank" "$T" pilot --track text --systems deepseek-flash,sonnet,astra --reps 2 --action audit
python -B "$S/pilot_forecast.py" score "$RUN/bank" "$T" "$OUT/text.json" --commitment "$DIGEST"
```

Optional `--thresholds FILE` accepts a JSON mapping from workflow to approved USD amount. Optional `--traces DIR` reads one JSON file per attempt named by the canonical outcome hash with extension `.json`. It must contain `attempt_sha256`, the action pack's `items` and its trusted `context`. The review checks replay agreement before publishing `audit/findings.jsonl` and `audit/summary.json` alongside the existing outcomes. Run the original blinded review and `diagnostics.py audit STUDY` for weighted miss and false flag estimates among supported workflows. The miss estimate assumes all unresolved submissions are escalated. Missing denominators remain unestimated.

After expansion, add `--risk-bank DIR` to the power diagnostic. For the distinct confirmation study, build risk tables separately for development and fresh cases. Add `--risk-bank DIR --future-risk DIR` to the original `forecast.py register` command to compare the new within-workflow model against the validation winner including the original 23-feature model. The original forecasting protocol remains available without either option.
