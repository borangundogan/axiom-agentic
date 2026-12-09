# v0.5.2 GTE reranking evaluation

## Frozen protocol

Compare E5/SQLite chunk hybrid at candidate pool 10 against GTE reordering **the same ten or fewer parent hits and the same exact spans**. Preserve the document retrieval route. GTE scores the first two spans per parent with a 256-token pair limit, batches of eight, four CPU threads and a maximum logit per parent. It changes parent order only. Use the pinned Apache 2.0 GTE revision `9ba3cad4568fc0c9299265c963d1eb11df23840d` and the existing Qwen 2.5 3B model for answer generation. Pin the model and prompt, use seed 2026, temperature zero, 55 output tokens and the same packet budgets of 1,024, 2,048, 4,096 and 8,192. [GTE model card](https://huggingface.co/Alibaba-NLP/gte-multilingual-reranker-base)

The primary holdout contains 24 individually written questions and 20 independently authored synthetic prose notes. The notes mix handoffs, policy, meeting minutes, competing claims, lab notes, and multilingual user documentation. Evidence is labeled with literal source spans, including qualifications where necessary. Unsupported cases have topical near matches. The 12 cases marked for generation are frozen with permitted exact answer forms. The 100 older templated cases are a separate retrospective check. Do not tune reranking settings using either result.

Promotion requires an absolute gain of at least five percentage points in Precision@3 or nDCG@10 on the prose set, with no greater than a three-point Recall@5 loss, no lower all-fact packet coverage at 1,024, and more exact grounded answers at 2,048. Added p95 reranking latency must stay within 150 ms and incremental peak RSS within 1.5 GiB on the M3. If any gate fails, keep GTE in the isolated benchmark and move on to the Memory Manager.

The frozen prose SHA-256 is `ceeff0f48f9216eaae7fc67dc73675c11aa936a7ab0b82b06e6ec5926cd68492`. The external E5 and Qwen tokenizer assets reuse the earlier verified local controls. The isolated retrieval process used PyTorch 2.10.0 and Transformers 5.23.0, with `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, local-files-only loading, disabled remote model code, safetensors, and the workspace network sandbox. All five model and configuration hashes matched the pinned upstream revision. The reranker consumed only synthetic chunks returned by the existing authorized AXIOM engine. The Qwen answer run used the already installed model over loopback.

## Prose holdout ranking and evidence

| Metric | Pool 10 | Pool 10 + GTE |
| --- | ---: | ---: |
| Precision@1 / @3 / @5 | 70.8% / 27.8% / 16.7% | 75.0% / 27.8% / 16.7% |
| Recall@1 / @3 / @5 / @10 | 80.0% / 90.0% / 90.0% / 95.0% | 85.0% / 90.0% / 90.0% / 95.0% |
| Exact span Recall@1 / @3 / @5 / @10 | 80.0% / 90.0% / 90.0% / 95.0% | 85.0% / 90.0% / 90.0% / 95.0% |
| MRR / nDCG@10 | .874 / .892 | .908 / .918 |

Precision uses the fixed cutoff as denominator, including four hard-negative cases. Recall, MRR and nDCG are averaged over the 20 cases with supporting evidence. Both arms have the same candidate set and exact spans for each query. GTE moved the confirmed weekday opening hours above the unstarted Saturday trial. It could not recover the Turkish learning-kit note for an English query because the required record was absent from the ten candidates. For the ambiguous pump question, GTE moved the winter-garden rule from seventh to sixth.

| Prose language slice | Cases | Precision@1, pool 10 / GTE | Recall@5, pool 10 / GTE |
| --- | ---: | ---: | ---: |
| English | 4 | 75% / 100% | 100% / 100% |
| German | 2 | 100% / 100% | 100% / 100% |
| Turkish | 2 | 100% / 100% | 100% / 100% |
| Cross-language | 4 | 75% / 75% | 75% / 75% |

Other groups isolate ambiguity, temporal validity, conflicting records, social scope, and unsupported requests. These slices are too small for broad language claims. At 1,024 tokens both arms quoted all labeled facts for 90.0% of evidence-bearing cases. At the three larger ceilings coverage saturated at 95.0%. The remaining miss originated in candidate retrieval, so raising the context budget or reranking the same set could not recover it.

| Prose budget | Mean evidence packet tokens, pool 10 / GTE | All-fact coverage, pool 10 / GTE |
| ---: | ---: | ---: |
| 1,024 | 833 / 836 | 90% / 90% |
| 2,048 | 1,636 / 1,637 | 95% / 95% |
| 4,096 | 1,972 / 1,972 | 95% / 95% |
| 8,192 | 1,972 / 1,972 | 95% / 95% |

## Local resource cost

| Measure on arm64 M3 CPU | Result |
| --- | ---: |
| GTE initialization, wall / CPU including hash verification | 4.07 s / 3.28 s |
| First cold rerank, wall / CPU | 492 / 578 ms |
| Warm chunk lookup p50 / p95 | 31 / 46 ms |
| Added warm reranking p50 / p95 | 342 / 437 ms |
| Reranker process CPU time per query, p50 / p95 | 407 / 514 ms |
| Peak retrieval process RSS, isolated baseline / paired | 770 / 1,847 MiB |
| Incremental RSS | 1,077 MiB |
| GTE assets, all five verified files | 629,020,790 bytes |
| SQLite derived indexes, either process | 124 KiB |

Baseline and paired runs used the same Python environment with separate fresh vaults. Their baseline candidate ordering matched for every query. The paired process performs retrieval once and then scores the exact in-memory result. Resource numbers exclude Ollama and its unified-memory allocation. GTE writes no additional derived index. Results describe a single-machine sample.

## Local answers

The same 12 predetermined questions were scored at every budget. An exact accepted answer counts as grounded for a supported question only if the corresponding packet contains every labeled source span. Unsupported questions require an explicit abstention. This tests that the answer agrees with the evidence in the packet and leaves attribution to individual citations out of the rubric. It is an exact short-answer score on one local model.

| Budget | Grounded answers, pool 10 / GTE | Mean prompt tokens, pool 10 / GTE | Mean generator latency, pool 10 / GTE |
| ---: | ---: | ---: | ---: |
| 1,024 | 5/12 / 6/12 | 955 / 956 | 3.10 s / 2.01 s |
| 2,048 | 6/12 / 5/12 | 1,834 / 1,835 | 4.79 s / 4.86 s |
| 4,096 | 5/12 / 5/12 | 2,204 / 2,204 | 5.99 s / 5.96 s |
| 8,192 | 5/12 / 5/12 | 2,204 / 2,204 | 5.99 s / 5.96 s |

At 1,024, the reranked packet led Qwen to answer the German repair cutoff with just `19:15`, while the baseline appended an incorrect abstention. At 2,048, the reranked answer used a **46-dollar ground-travel cap** for an unsupported hotel reimbursement question. The baseline correctly abstained. Hard-negative model abstentions were 3/3 for both at 1,024, 3/3 baseline versus 2/3 with GTE at 2,048, and 2/3 for both at the larger budgets. This is separate from evidence coverage.

The answer study scored 96 combinations using 62 distinct prompts. Ollama reported 113,686 prompt-evaluation tokens, 453 generated tokens, and 305 seconds summed across distinct calls. Identical prompts across budgets reuse their saved result. Short generation latency differences in this single run reflect warm-state and prompt-cache effects. They are separate from the measured cross-encoder latency.

## Retrospective comparison

The same pool-10 experiment on the prior 100 templated questions raised Precision@1 from 64% to 74%, nDCG from .869 to .924, and Recall@5 from 97.8% to 100%. The German cross-language slice rose from 0/10 to 10/10 at rank one, and Turkish cross-language Recall@5 rose from 8/10 to 10/10. Both already saturated all-fact coverage at 2,048 tokens. At 1,024, coverage rose from 97.8% to 100%. The larger gains on repeated synthetic task forms failed to transfer to the prose ranking slices. Use the independent prose set for the production decision.

## Decision

Keep GTE in the experimental benchmark. The prose study missed three promotion gates. Precision@3 had no gain and nDCG improved by 2.6 points, below the five-point target. At 2,048 the reranked arm lost one grounded answer. Added p95 latency was 437 ms against a 150 ms cap. The incremental RSS was within its limit, and Recall@5 and 1,024-token evidence coverage held steady. Keep pool 10, exact-disclosure boundaries and the document retrieval route. Proceed to owner review for v0.5.2, then prioritize the v0.6.0 Automatic Memory Manager.

## Reproduction

Create a separate arm64 Python 3.12 environment. Install `torch==2.10.0`, `transformers==5.23.0` and the AXIOM `semantic` extra there. Place the five pinned files in the local GTE directory before running. The adapter verifies all of them before loading. [Upstream pinned model files](https://huggingface.co/Alibaba-NLP/gte-multilingual-reranker-base/tree/9ba3cad4568fc0c9299265c963d1eb11df23840d)

```sh
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mkdir -p .local/v052-reranking
.local/v052-gte-runtime/bin/python benchmarks/reranking_run.py retrieve \
  --split prose --embedding-model .local/models/multilingual-e5-small \
  --context-tokenizer .local/models/qwen2.5-3b-instruct/tokenizer.json \
  --gte-model .local/models/gte-multilingual-reranker-base \
  > .local/v052-reranking/prose-paired.json
.venv/bin/python benchmarks/reranking_run.py answer .local/v052-reranking/prose-paired.json \
  --checkpoint .local/v052-reranking/model.jsonl > .local/v052-reranking/prose-answers.json
.venv/bin/python benchmarks/reranking_run.py summary .local/v052-reranking/prose-answers.json
```

Omit `--gte-model` for the isolated resource baseline. Use `--split retrospective` to recreate the prior 100 templated questions under the same reranking comparison. Both retrieval modes are offline. The answer subcommand requires local Ollama with `qwen2.5:3b-instruct` already installed. Raw run records, prompts, model assets and disposable databases stay outside Git.
