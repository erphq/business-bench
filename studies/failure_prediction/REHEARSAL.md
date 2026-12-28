# Four-system rehearsal

This is a separate development exercise. The input list has one rehearsal case for each of 99 workflows. Neither the original pilot nor the private confirmation sample is used for collection. The runners check [the committed rehearsal inputs](rehearsal-inputs.sha256) and fixture hashes before launch. All commands default to preparation or offline replay unless marked with `--execute`.

| Track | Systems | Task | Attempts |
|---|---|---|---:|
| Workspace | Claude Code and Codex CLI | Produce files in a fresh copy of the same input folder | 48 × 2 |
| Text | Local Qwen3 4B and Qwen3.8 27B | Return the requested files as text using the same prompt | 51 × 2 |

Use paired comparisons within a track. Workflows, tools, time budgets and file handling differ between tracks. Each system gets one attempt per case, so this exercise measures completion on these tasks. It cannot estimate repeatability on a given task.

## Workspace collection

Set `R` to the private rehearsal directory with `bank.csv`, `cases` and `ready`. Set `D` to a new, private directory outside the repository and case bank. Use the project Python environment, including the PDF text tools, for input verification. Put the tools made available to agents on PATH. The effective runtime and installed packages affect the results.

```sh
umask 077
S=studies/failure_prediction
python -B "$S/rehearse.py" "$R" "$D/receipts" claude-code
python -B "$S/rehearse.py" "$R" "$D/receipts" codex-rehearsal
```

Use `CLAUDE_BIN` or `CODEX_BIN` if needed. Check `claude auth status` and `codex login status` locally. Sign in using the native subscription clients. Execution consumes plan usage. The driver forwards a limited set of environment variables and no API key. Use the appropriate account controls for overages. The two shell scripts conform to the [workspace adapter contract](../../harnesses/contract.md).

```sh
python -B "$S/rehearse.py" "$R" "$D/receipts" claude-code --execute --parallel 2
python -B "$S/rehearse.py" "$R" "$D/receipts" codex-rehearsal --execute --parallel 3
```

The defaults are Claude Sonnet and GPT-6 Sol with medium effort. The CLI may map an alias to a particular model version. Inspect each output for the effective model. Changes to `BB_CLAUDE_MODEL` or `BB_CODEX_MODEL` require a separate comparison. Capture the CLI version and adapter hash. The agent gets the task request and a copy of the workspace in a temporary directory. Keep raw logs, session identifiers and answers private. Local execution with sandboxed tools still depends on host state. Use trusted fixtures and dedicated runners for stronger isolation.

Use `--limit 1` to try the first case. Completed receipts are validated on resume. A hidden pending folder signals an incomplete attempt. Investigate the private logs before archiving an infrastructure failure and retrying the affected case with `--offset N --limit 1` (zero-based). Never retry because of a low grade. A workflow timeout is a failure. A failed login or incomplete CLI response blocks the comparison.

## Local text collection

Use the two downloaded models, the local LM Studio server on loopback port 1234 and the optional Python package `lmstudio` for token counting. The example loads one model at a time. Choose a machine with enough memory and close only instances dedicated to this run.

```sh
lms load qwen3-4b -c 40960 --parallel 1 --identifier bb-qwen3-4b
python -B "$S/rehearsal_lm.py" "$R" "$D" bb-qwen3-4b --execute
lms unload bb-qwen3-4b
lms load qwen/qwen3.8-27b -c 65536 --parallel 1 --identifier bb-qwen38-27b
python -B "$S/rehearsal_lm.py" "$R" "$D" bb-qwen38-27b --execute
lms unload bb-qwen38-27b
```

Record model metadata, prompt hashes and input token counts. Send complete prompts with no tools, reasoning off, temperature zero and at most 8,192 output tokens. Classify an input that cannot fit the model window separately as `context`. The local REST response lacks a finish reason, so classify exact output-cap hits as `cutoff`. Both count against end-to-end success. A file framing error is `format`. Grade the exact returned text, with no manual repairs.

## Scoring and forecasts

One exception needs special handling. An unquoted comma in an invoice description can cause the legacy Xero custom check to stop with a parser error. The rehearsal scorer records the original error. It classifies a submission as a format defect only when an independent CSV reader detects unequal row widths, replay of the identical bytes confirms the parser error and at least one other required check fails. Other grader errors block a complete run. This additional diagnostic leaves the original pilot and published grader unchanged.

```sh
python -B "$S/rehearsal_transfer.py" "$R" "$D/archival-estimates.json"
PYTHONPATH="$OA" python -B "$S/rehearsal_scores.py" "$R" "$D" "$D/replay" --audit
python -B "$S/rehearsal_transfer.py" "$R" "$D/four-system.json" --bank "$RUN/bank" --grades "$D/replay/grades.csv"
```

For the first command the inputs are the archived panels and rehearsal requests alone. Average the seven historical methods over the archived systems in the corresponding track. Within each track the same probabilities apply to both new systems. This is an exploratory test of how well older system averages transfer. Timestamp the output before any attempt if prospective evidence is intended.

For the second command, omit `--audit` if the [pinned OpenAuditor checkout](AUDIT.md) is unavailable. The optional checks cover 12 workflows per pair. A different layout or insufficient evidence can leave a check unresolved. An exception calls for review and cannot change the official task score. Use `--partial` for diagnostics only. Default scoring requires all 198 attempts.

The final command prepares private predictions for a separate 396-case, four-system study with two repeats per system per eligible case (1,584 attempts). It makes no model calls. Each system's baseline is its rehearsal failure rate with one added success and one added failure. Each candidate adds the difference between its historical panel estimate on a future case and its mean over the corresponding rehearsal track. Clip to 0.001–0.999 and reuse the same forecast for both repetitions. This offset is exploratory. Compare against the baseline and keep the original three-system packets and commitments unchanged. A forecast file alone does not establish priority or confirm predictive accuracy. Publish a timestamped commitment before collection and preserve the exact configuration and scorer for any subsequent evaluation.

## Four-system forecast commitment · 28 December 2026

The private forecast record for the separate development study has SHA-256 digest `b11f00085ba34f219979677392b6f708a219c97ed54c859bbfe4f4478b9eb2d0`. Verify it with `campaign.sha(packet["record"])` at revision `b9bceea77cb72d1035042052c01589692a3c069a`. The digest covers the recorded predictions, creation time, input and grade hashes, and code fingerprints. Recreating the packet gives a different timestamp.

| Track | Cases | Planned attempts | Settings |
|---|---:|---:|---|
| Workspace | 192 | 768 | Claude Code 2.1.358 reporting Sonnet 5.6 and Codex CLI 0.180.0-alpha.5.1 configured for GPT-6 Sol, both at medium effort |
| Text | 204 | 816 | Qwen3 4B Q4_K_S and Qwen3.8 27B Q8_0, with recorded context windows of 40,960 and 132,608 tokens respectively |

Check the context window reported by LM Studio before collection. In the rehearsal the 27B instance reported 132,608 even though the launch command requested 65,536. Record any model or configuration drift and prepare a separate commitment before collecting under changed conditions.

The comparison of interest is the Brier score of `context_history` against `rehearsal_rate` on each track. Also report the change from `context_history` to `audit_history` and retain every method. Keep attempts from the same workflow family together when resampling. Count a non-pass as a failure under the scoring rules above and report context and formatting issues separately. No outcomes on these 396 inputs were collected for this commitment.

The [original pilot commitments](AUDIT.md) remain in place. Both designs use the same development inputs, so running either would expose those inputs. Reserve the distinct confirmation sample for a later test of any conclusions drawn from development.
