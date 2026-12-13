# Workflow reliability pilot

How often does a system still get the right answer when the files change? Start with 22 public file tasks from the [December study](../text104/README.md). For example, all seven models passed the original [credit notes task](../../tasks/desk/credit-notes-apply). This pilot can double the invoice history or move discounts to a separate agreement and compare repeated attempts against a fresh run on the original files.

The pilot runs offline. It reads the website branch at [88907bc](https://github.com/erphq/business-bench/commit/88907bc5a0dc2070d30383136715ed54b1147b1e) and reuses the [September generators](https://github.com/erphq/business-bench/tree/5b758011832be71865f9bfd3e85f90b09f58d15d/tasks/desk) already present there. The site, published results and frozen scorer stay unchanged.

## Reproduce the pilot

From the repository root, use Python 3.12 with the [pinned dependencies](../../requirements.txt) installed. Keep Python assertions enabled. The runner sets `OPENPYXL_LXML=False` for workbook generation. Leave `BENCH_GEN_PYTHON` unset to use the same interpreter throughout.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -p test_reliability22.py
.venv/bin/python -B studies/reliability22/pilot.py --out tmp/reliability22
```

Open `tmp/reliability22/index.html` locally to explore the 22 workflows, 128 changes and seven historical outcomes per workflow. No credentials or model calls are needed. Each run writes to a new directory under `tmp/` or outside the checkout.

| File | Contents |
| --- | --- |
| `index.html` | Standalone study design and the original December results. New scores stay separate. |
| `plan.json` | Controls, prompt and check hashes, model labels, prior outcomes and counts of linked IDs |
| `prompts.jsonl` | 150 prompts with SHA-256 identifiers. Send only the `prompt` field to a model. |
| `case-links.csv` | 1,182 rows from the public evaluation index, matched by workflow ID |
| `scores.json` | Only produced when a complete batch of replies is supplied |

## What the 22 workflows cover

Each selected workflow has a December prompt with seven [recorded outcomes](../../site/src/data/study104.json), September controls and an exact ID match in the [7,978-case index](../../site/public/case-index.csv). The match identifies candidate cases. The index supplies metadata only. Checking those cases requires private input files, answer keys and verification that their rules match. No private case has been scored here.

- **15 pitfall workflows** cover 888 indexed IDs. The [pitfall validator](../../bench/validate_traps.py) switches off one pitfall at a time, then all at once, giving 75 variants. The expected answer stays fixed. It also tests 89 deliberately incorrect answers against the relevant checks.
- **7 difficulty workflows** cover 294 indexed IDs. The [difficulty validator](../../bench/validate_knobs.py) increases workload, rule complexity, cross-document lookups or exception counts, then combines maximum settings. Each of 53 variants has its own generated reference and checks.

The plan records whether the original reference answer still passes each variant. All 75 pitfall changes and six difficulty changes preserve the original answer. For the other 47, reusing it fails a required business check. Moving a discount to a separate document, for example, can preserve the credit notes. Doubling the invoice history requires new calculations. These checks use reference files only and measure grader behavior.

| Workflow | Control | Variants | Known mistakes | Linked IDs | December passes |
| --- | --- | ---: | ---: | ---: | ---: |
| [chargeback-tracker](../../tasks/desk/chargeback-tracker) | Pitfall | 3 | 5 | 29 | 6/7 |
| [commission-clawbacks](../../tasks/desk/commission-clawbacks) | Difficulty | 7 | 0 | 62 | 7/7 |
| [credit-notes-apply](../../tasks/desk/credit-notes-apply) | Difficulty | 7 | 0 | 29 | 7/7 |
| [expense-categorize](../../tasks/desk/expense-categorize) | Pitfall | 4 | 5 | 29 | 5/7 |
| [fx-invoice-gains](../../tasks/desk/fx-invoice-gains) | Pitfall | 5 | 6 | 29 | 5/7 |
| [gift-card-liability](../../tasks/desk/gift-card-liability) | Difficulty | 8 | 0 | 29 | 7/7 |
| [inventory-count-reconcile](../../tasks/desk/inventory-count-reconcile) | Pitfall | 5 | 5 | 110 | 4/7 |
| [investor-update](../../tasks/desk/investor-update) | Pitfall | 6 | 6 | 68 | 7/7 |
| [mileage-reimbursement](../../tasks/desk/mileage-reimbursement) | Difficulty | 8 | 0 | 89 | 3/7 |
| [notes-to-activities](../../tasks/desk/notes-to-activities) | Pitfall | 5 | 5 | 62 | 6/7 |
| [onboarding-welcome-email](../../tasks/desk/onboarding-welcome-email) | Pitfall | 6 | 5 | 89 | 7/7 |
| [plan-change-proration](../../tasks/desk/plan-change-proration) | Difficulty | 7 | 0 | 29 | 6/7 |
| [price-increase-notice](../../tasks/desk/price-increase-notice) | Pitfall | 5 | 6 | 62 | 5/7 |
| [price-list-page](../../tasks/desk/price-list-page) | Pitfall | 7 | 7 | 62 | 6/7 |
| [promo-code-analysis](../../tasks/desk/promo-code-analysis) | Pitfall | 5 | 6 | 62 | 5/7 |
| [proposal-from-notes](../../tasks/desk/proposal-from-notes) | Pitfall | 7 | 6 | 62 | 7/7 |
| [refund-reconciliation](../../tasks/desk/refund-reconciliation) | Pitfall | 5 | 7 | 28 | 7/7 |
| [sales-tax-liability](../../tasks/desk/sales-tax-liability) | Difficulty | 7 | 0 | 28 | 6/7 |
| [supplier-dispute-letter](../../tasks/desk/supplier-dispute-letter) | Pitfall | 3 | 5 | 79 | 5/7 |
| [tenant-ledger-balances](../../tasks/desk/tenant-ledger-balances) | Difficulty | 9 | 0 | 28 | 5/7 |
| [tip-pooling](../../tasks/desk/tip-pooling) | Pitfall | 4 | 7 | 89 | 2/7 |
| [xero-sales-invoices-import](../../tasks/desk/xero-sales-invoices-import) | Pitfall | 5 | 8 | 28 | 7/7 |

The runner verifies the December inputs, recomputes each original prompt byte for byte and requires all 150 prompts to remain distinct after text conversion. Every reference answer must pass through the same file parsing and grading path as a reply. An untouched workspace must fail. The [plan hash](plan.sha256) pins the generated design, including prompt, check and grader hashes. Review any difference against the study inputs before changing this pin.

## Score an offline run

Collect three independent replies per prompt, **450 replies for one system**. Keep the model, provider and settings fixed, use a fresh context each time, and retain the original response text including any file markers. Record each reply as one UTF-8 JSON line. Replace the illustrative values below with the real prompt hash, system identifier and answer.

```json
{"system":"model-provider-settings","prompt_sha256":"<hash from prompts.jsonl>","repeat":1,"finish":"stop","answer":"<raw answer>"}
```

Use repeat numbers 1, 2 and 3. Use `stop` for a completed reply and `length` for a token cutoff. The scorer rejects unknown, mixed, duplicate and incomplete submissions. Provider collection and identity verification are outside this offline runner.

```sh
.venv/bin/python -B studies/reliability22/pilot.py --replies tmp/replies.jsonl --out tmp/reliability22-scored
```

The pilot reuses [December file boundaries](../text104/grade_study.py) and runs the [repository grader](../../bench/grade.py) against each generated task. This keeps all fresh baselines and variants on the same grading path. The historical frozen scores remain separate. Format errors, cutoffs and failed required checks count as unsuccessful attempts. A grader exception stops the run for investigation.

Each condition records the three outcomes, response hashes, failed checks, total passes, whether all three passed and the difference in pass count from that workflow’s fresh baseline. A difference of −1 means one fewer pass in three tries. The 154 historical outcomes provide context only. Repeating a fixed input measures consistency on that input. The study does not estimate performance on unseen cases or live ERP operations. Review the [expense classification ambiguity](https://github.com/erphq/business-bench/issues/19) before drawing conclusions about that workflow.
