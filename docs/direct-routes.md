# Task completion across providers

[Rankings](https://businessbench.org/completion) · [Research](https://businessbench.org/research) · [Primary attempts](../site/src/data/frontier) · [Higher-limit attempts](../site/src/data/extended)

## Design

Business Bench sent the same [eight public prompts](../bench/direct_pilot.py) to each selected model. Seven tasks require a CSV and one requires a job posting in Markdown. Accounting accounts for four tasks, HR for two, inventory and sales for one each. This sample was chosen for text-only inputs and single-file outputs. It omits workbooks, ERP access and tool use. One task moves the overall score by 12.5 percentage points. A single attempt cannot measure repeatability.

The cross-provider run on 11 December 2026 requested medium reasoning, no tools, one reply per task and an 8,192-token completion limit. The [runner](../bench/direct_routes.py) verifies the route and public revision metadata, pins one serving provider without fallback and rejects tool activity or external billing. Each provider interprets reasoning settings and the token limit in its own way. We preserve the requested model ID, provider, timing, answer hash and charge. No score comes from a third-party benchmark.

The initial native DeepSeek endpoints returned HTTP 404 before generating any response. We pinned both released versions to Alibaba for the complete eight-task studies. The original controller stopped on incomplete outputs. After inspecting the first length cutoff we standardized the cutoff rule below, replayed existing receipts and continued only unattempted jobs. No scored response was replaced. A separate free-endpoint availability trial hit an HTTP 429 on Gemma and stopped after two Nemotron responses including a cutoff. Neither trial supplied rows for the paid comparison.

A follow-up repeated all eight prompts at 32,768 tokens for seven models, including both proprietary and open-weight models. We chose this subset after observing cutoffs, especially for Gemini 4 Neon. Every model in that subset received eight new requests, including tasks it passed before. We publish both cohorts separately and never take the better score. The seven models completed 41 of 56 tasks at the original limit and 50 of 56 in the follow-up. Cache hits and fresh sampling can change costs, latency and results independently of the limit.

## Acceptance and accounting

- Save the unedited answer as the sole requested output in a fresh copy of the task workspace. The [frozen v7 scorer](../scoring/frozen-v7/scorer.py) must pass every mandatory check. The harness never runs generated code.
- A provider length cutoff counts as an incomplete deliverable, even with a partial file. Its check count is unavailable. Include the charge and time. A transport error without a model response supplies no grade. Publish a ranking only with all eight matched receipts.
- Rank by number of files completed. Ties share a rank and appear in catalog order. A filtered process uses its own denominator. Open-weight filters retain the global ranks for the selected process.
- Sum the [reported USD charges](https://openrouter.ai/docs/cookbook/administration/usage-accounting) across every attempt and divide by the number passed. Leave cost per pass blank when none passed. The estimate calculator at /pricing uses a different historical workload.
- Time is median client request duration across all attempts, excluding local grading. Requests overlapped. Provider load, queuing and caching can affect timings. The primary batch used ten workers with separate continuation jobs, including parallel tasks for Hy4 and MiMo. The follow-up used twelve workers.
- Grok billed separate reasoning beyond the requested answer limit. We check visible tokens against the answer limit and retain the larger billed output count. For inconsistent reasoning subtotals on Baidu, Cohere and Xiaomi, we require validated input plus output totals and withhold the reasoning field. No missing charge is estimated.

## Verify without model access

Use Python 3.12 and the dependencies in the repository root. These commands verify plans, prompt hashes, route identities, mandatory-check counts, cost fields, dates and checksums. Private source responses are necessary to rerun grading and validate the original receipts. Public verification checks internal consistency and cannot independently attest execution.

```sh
python -m unittest discover -s tests -p 'test_direct*.py'
python bench/export_direct_routes.py --verify site/src/data/frontier/astra.json
python bench/direct_extended.py --verify site/src/data/extended/neon.json
```

## Run a new study

The public route check reads model metadata with no inference. The older GPT-6 Sol control belongs only to the historical plan. The [subscription pilot](completion-study.md) uses different clients and has no per-task USD charges.

```sh
CELLS=neon,fable,astra,deepseek-flash,kimi,glm,qwen-35b,minimax,opus,sonnet,hydrogen,grok,qwen-max,deepseek-pro,mistral,muse,step,hy,ernie,nemotron,mimo,ergo,command
python bench/direct_routes.py --cells "$CELLS" --check-routes
```

The next commands make paid requests and send the public inputs to OpenRouter and the pinned providers. Set OPENROUTER_API_KEY privately on a funded, limited key with no external provider billing. Set PRIMARY_CAP_USD and FOLLOWUP_CAP_USD to separate authorized amounts. The batch budget holds estimated exposure before dispatch using the highest observed rates, prompt bytes, completion bounds and a margin. It releases unused reservations against reported costs. An interrupted request stays reserved. A provider-side spending limit supplies a second control. Use a fresh private output directory and review any interruption before continuing.

```sh
python bench/direct_batch.py --cells "$CELLS" --execute 184 --workers 10 \
  --max-usd "$PRIMARY_CAP_USD" --run results/new-primary
python bench/direct_extended.py --execute 56 \
  --max-usd "$FOLLOWUP_CAP_USD" --run results/new-followup
```

Keep prompts, provider payloads, answers, account data and unredacted usage records private. Regrade and redact each model into a new file, for example with the commands below. Check the resulting cohort before replacing any published data.

```sh
python bench/export_direct_routes.py results/new-primary/astra --output results/new-astra.json
python bench/direct_extended.py --run results/new-followup/neon --output results/new-neon.json
```
