# Can earlier results predict which tasks will fail?

**Historical backtest · 16 December 2026**

Earlier failures were informative when agents worked on the same files again. The apparent benefit on the December website study was sensitive to which workflows the models trained on. For tasks with new files, the evidence is still missing. The September difficulty model alone did little to predict failures on unfamiliar workflows.

## The website study

I reproduced all 104 prompts and checked their hashes against the 728 published responses. Seven models each attempted every task once. Of 135 unsuccessful replies, 114 failed checks, 18 hit the output limit and three had a formatting error.

I withheld entire task families from the December training data. For comparisons that use prior performance, I allowed the earlier September results on the same underlying files. The model learned how to use those results from other December tasks. The prompts, tools and systems differed between the two protocols.

| Information available to the predictor | Brier error | Change in error vs model rate |
|---|---:|---:|
| Model's failure rate on the training tasks | 0.13892 | Reference |
| September difficulty model with rubric metadata | 0.13922 | 0.2% higher |
| Four file size and format measures | 0.13625 | 1.9% lower |
| 23 measures of request and file contents | 0.14689 | 5.7% higher |
| Prompt length | 0.13695 | 1.4% lower |
| Earlier desk failure rate | 0.13571 | 2.3% lower |
| Prompt length and earlier desk failure rate | **0.13147** | **5.4% lower** |
| Prompt length, earlier rate and all 23 measures | 0.13576 | 2.3% lower |

Brier error averages the squared difference between a predicted failure probability and the outcome (1 for a failure, 0 for a pass). Lower is better. A change in error does not mean the agent completed more tasks.

Adding earlier results to prompt length reduced error by **4.0%** (95% interval 0.09% to 8.10%). Omitting cutoffs from scoring left a similar estimate, with an interval crossing zero. Adding the 23 measures to length and history increased error by 3.3% (interval from 1.8% lower to 9.2% higher). With one family withheld at a time, length plus history reduced error by 6.3% relative to the model rate. These comparisons are exploratory. No single comparison was registered in advance for this analysis.

**How much does the training sample matter?** A second implementation reproduced the probabilities and then refitted the predictors on 2,000 resamples of entire families. With this extra source of uncertainty, the 5.4% gain over the model rate had a 95% interval of −1.2% to 10.0%. The 4.0% gain over prompt length had an interval of −1.4% to 8.2%. Both include zero. Treat the website result as a lead to test on fresh data.

## September desk tasks

The earlier campaign had six attempts per task across two systems. I averaged each task's failure rate with the overall earlier failure rate, weighting them equally. That forecast used only the 1,122 earlier attempts. It assigned one risk per task across all three later systems because their configurations had changed. I compared it with assigning the overall earlier rate to every task.

| Failures in six earlier attempts | Tasks | Failures in later attempts | Later failure rate |
|---|---:|---:|---:|
| None | 116 | 39 / 1,044 | 3.7% |
| One | 29 | 46 / 261 | 17.6% |
| Two | 23 | 44 / 207 | 21.3% |
| Three or more | 19 | 70 / 171 | 40.9% |

The 71 tasks with at least one earlier failure accounted for 160 of the 199 later failures. Their later failure rate was 25.0%. Using task history reduced Brier error from 0.10433 to 0.09103, a **12.75% reduction** (95% interval 7.4% to 17.7%). No shuffle out of 10,000 matched the observed association between early and late rates (one-sided permutation p ≈ 0.0001). Refitting the earlier average on each resample gave a similar interval of 7.3% to 17.5%. This is evidence for the original files only.

| Later system | Error reduction | 95% interval |
|---|---:|---:|
| Codex with GPT-6-sol | 14.6% | 7.6% to 20.7% |
| Proto with GPT-6-sol | 17.3% | 8.6% to 25.3% |
| Proto with DeepSeek | 5.6% | −3.0% to 13.3% |

I kept the frozen grades, including one timeout with a passing submission. Excluding the four tasks with any timeout from scoring changed the reduction to 12.8%. Using the earlier task rate without averaging it with the overall rate gave 7.0% lower error, with an interval crossing zero.

**Other tests answer different questions.** With no history for withheld task families, the original September model reduced error by just 0.04% on the later desk campaign. The 23 input measures reduced it by 0.84%. Both intervals included zero. Using repetitions one and two of the later campaign to estimate repetition three reduced error by 16.4% relative to a system rate. All input features were constant within each task, so the prospective model and its history-only comparator produced identical predictions. Repetition number defines a split and does not guarantee time order.

I also recomputed the [previously registered pitfall forecasts](../../forecasts/2026-09-28-trap-envelope) from their published counts. Across 33 settings and 99 attempts, Brier error was 0.25700 versus 0.25174 for the baseline, about 2.1% worse. Prediction hashes, registry entries and recorded times matched. The original variant files are unavailable for an independent regrade.

## What to test next

The private development package contains 5,821 different workspaces. All 99 workflow names appear in the desk data and 51 appear in the website study. **Zero workspaces and zero text prompts matched exactly.** The earlier rates are useful comparison points only. The 99-workflow historical subset gave a 7.9% desk error reduction (interval −0.9% to 15.4%). Historical results must never be copied onto the new cases.

Keep the planned 396-case pilot balanced. Use the same systems on four new cases per workflow. Compare the new predictors against the system and workflow history baselines. For text, add a separate sensitivity comparison with prompt length. Review failures and successes blindly, especially on expense categorization where the grader has changed. Reserve independently generated cases to test whether predictions improve on the strongest baseline.

## Audit and reproduction

- [September 16 ledger](../../results/latest) and [September 28 ledger](../../results/desk/complete-desk-comparison-2026-09-28) include 2,805 attempts on 187 tasks. The pinned workspace and request hashes cover 822 inputs. Every input matched its file digest in every final artifact inventory. Requests match the frozen task definitions and the published repository versions. The desk ledgers do not include a separate sent-prompt hash.
- The [December plan](../text104/plan.json) and [redacted website records](../../site/src/data/study104.json) provide exact prompt matching. I used the published grades. The private model replies were unavailable. The smaller direct pilot, frontier and extended panels were verified separately and excluded because they reuse only eight tasks with different protocols. The ERP process pilot used different tasks and all 60 attempts passed.
- Five balanced folds keep all attempts from one family together. The two payments-match tasks share a file. The two monthly-report tasks share a request. A second pass holds out one whole family at a time. Folds use no grades. Inputs come from the original request and workspace. The September explanatory model additionally uses rubric metadata. The 23-feature comparison uses a cross-workflow adaptation of the September logistic solver with log-transformed counts and an L2 penalty of 8. The original explanatory model uses its default penalty of 1. All scaling and fitting use training rows only.
- Unless marked as refitted, intervals resample whole task families 10,000 times, comparing the same rows for both methods. They condition on the fitted forecasts and exclude uncertainty from refitting, new systems and workload shifts. The permutation test shuffles earlier records by family within family size. Both use seed 221214. The secondary analysis in [refit.py](refit.py) uses seed 161226 and resamples families with replacement, keeping repeated copies of each family in its original fold. It re-estimates training rates, feature scaling and coefficients. It still conditions on the observed systems and fold assignment. There is no correction for multiple comparisons. These are public tasks used in development.

From the repository root, use Python 3.12 with the repository dependencies and NumPy. Choose a new output directory.

```sh
python -B studies/failure_prediction/historical.py /tmp/bb-history
python -B studies/failure_prediction/refit.py /tmp/bb-history
python -B -m unittest discover -s tests -p test_historical.py -v
```

The optional `--package PATH` reads only two verified manifests in the offline package to check overlap. The report in `metrics.json` includes uncertainty and sensitivity analyses. Start with `task-history.csv` for individual workflows. The other prediction CSVs reuse attempts for different comparisons and must not be pooled. All probabilities refer to failure except the original `registered.csv`, which records pass probabilities.
