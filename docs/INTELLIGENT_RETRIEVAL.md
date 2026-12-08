# Intelligent retrieval evaluation

BM25 and whole-record context remain the defaults. Dense E5, hybrid ranking, and compact context are independent opt-ins. This evaluation uses synthetic Markdown, including fictional project examples, and a local answer model.

## What caused the 80% recall result

The original real-conversation evaluation scored the source IDs returned in context. For its architecture-and-roadmap question, BM25 ranked both expected records in the top three. The 350-estimated-token packet included the roadmap and skipped the architecture record. At 600 estimated tokens both appeared. The missing record was a packing failure. Rechecking used the owner-approved local profile. The underlying records and original run evidence remain outside Git.

The synthetic holdout scores three distinct misses. A candidate miss occurs when an expected record ranks below the top five. A packing miss occurs when a ranked record is absent from the packet. An excerpt miss occurs when the packet carries that record's provenance but omits the expected evidence text.

## Reproduce the comparison

Install the optional `semantic` dependencies and put the following two artifacts in `.local/models/multilingual-e5-small`. Use the pinned upstream revision `614241f622f53c4eeff9890bdc4f31cfecc418b3` and verify the downloads before loading the ONNX graph. The named quantized graph ran using ONNX Runtime's CPU provider on an Apple M3. The upstream model has its own MIT license. [E5 model card](https://huggingface.co/intfloat/multilingual-e5-small) · [Pinned model files](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx) · [ONNX Runtime](https://onnxruntime.ai/docs/install/)

| Upstream file | Local file | SHA-256 |
| --- | --- | --- |
| `onnx/model_qint8_avx512_vnni.onnx` | `model.onnx` | `dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88` |
| `onnx/tokenizer.json` | `tokenizer.json` | `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39` |

```sh
uv sync --locked --extra mcp --extra semantic
mkdir -p .local/v050-evaluation
for mode in bm25 dense hybrid; do
  .venv/bin/python benchmarks/intelligent_run.py \
    --mode "$mode" --model .local/models/multilingual-e5-small \
    > ".local/v050-evaluation/$mode.json"
done
```

Add `--ollama-model qwen2.5:3b-instruct` to repeat the optional answer study with an already installed local Ollama model. The script sends only its fixed synthetic cases to loopback. Each invocation creates a disposable vault and runs one retrieval mode in a fresh process. To try the feature on an explicitly selected local project, use these same retrieval options on `axiom search` or `axiom context` with `--embedding-model` pointing to the model directory. Use `--compact-context` on `context` to select quoted passages. For MCP, the operator supplies these options at launch. Tool callers still control only the existing project, query, and bounded budget.

## Method

The [fixed fixture](../benchmarks/intelligent_holdout.json) contains 26 same-project Markdown records plus one cross-project canary. The 40 held-out queries and their expected sources were fixed before measuring rankings. They cover literal matches, paraphrases, mixed topics, German, Turkish and Spanish cross-language queries, retired and conflicting claims, and unsupported requests. There was no held-out threshold tuning. The same active filter and top-five cutoff apply to all modes. Macro precision is averaged over nonempty result lists. Recall, reciprocal rank and binary nDCG are averaged over the 34 supported queries. Unsupported cases are scored separately for empty retrieval, and stale records are counted across all tasks.

Dense ranking uses a 384-component vector from the title and initial passage, truncating model input to 256 subword tokens. It uses the model's query and passage prefixes, masked mean pooling, unit normalization, cosine, and a configurable minimum similarity of 0.78 for this run. Hybrid uses reciprocal rank fusion with `k=60` over the top-five lists and preserves the engine's verification priority. RRF rewards agreement between the ranked lists without requiring BM25 and cosine scores to share a scale. [Original RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)

The context comparison uses the same candidate lists. It measures record coverage by ID, evidence coverage by a fixed answer code, and packet size at 350 and 600 estimated tokens. Compact mode gives each ranked source a chance to contribute one query-overlapping span, then distributes remaining budget to additional spans. It quotes the selected text and marks omissions, retains provenance, and drops exact repeated passages. The answer study gives an installed Qwen 2.5 3B model each mode's compact 350-token packet for the same 12 predetermined questions. Exact evidence-code set or `INSUFFICIENT` is the rubric. It measures one local model's behavior on this narrow task.

## Results

| Top-five candidate metric | BM25 | Dense E5 | Hybrid RRF |
| --- | ---: | ---: | ---: |
| Precision | 20.3% | 19.5% | 19.0% |
| Recall | 76.5% | 88.2% | 85.3% |
| MRR | 0.721 | 0.799 | 0.795 |
| nDCG | 0.730 | 0.814 | 0.809 |
| Paraphrase recall | 62.5% | 87.5% | 75.0% |
| Cross-language recall | 28.6% | 57.1% | 57.1% |
| Unsupported queries with empty retrieval | 0/6 | 0/6 | 0/6 |
| Stale records returned | 0 | 0 | 0 |

These are synthetic scores. Dense missed a paraphrase about verifying a backup by checksum and missed the English questions about Turkish access-review and German power-loss records. Fusion had lower aggregate recall than dense but did best on nDCG for paraphrases alone. A five-result ranker returns near matches for unsupported questions. The system needs an independent answerability check before classifying a question as supported.

| Context variant | BM25 record / fact coverage | Dense record / fact coverage | Hybrid record / fact coverage |
| --- | ---: | ---: | ---: |
| Whole 350 | 64.2% / 64.2% | 65.7% / 65.7% | 70.1% / 70.1% |
| Compact 350 | 75.5% / 43.6% | 82.8% / 48.5% | 81.4% / 47.1% |
| Whole 600 | 75.5% / 75.5% | 84.3% / 84.3% | 81.4% / 81.4% |
| Compact 600 | 76.5% / 55.9% | 88.2% / 59.8% | 85.3% / 64.2% |

For dense at 350 tokens, whole context had four candidate misses and eleven packing misses. Compact kept the same four candidate misses and reduced packing misses to three, while introducing sixteen excerpt misses. In this fixture, a query about revocation sometimes brought the correct roadmap sentence into view and omitted its adjacent evidence label. Preserve the whole-record option when the completeness of a source matters. For future passage work, test adjacent-sentence grouping, relevance calibration, and per-topic selection on fresh labels.

| Cost on Apple M3, 16 GB | BM25 | Dense E5 | Hybrid RRF |
| --- | ---: | ---: | ---: |
| Warm retrieval p50 / p95 | 17.7 / 18.1 ms | 21.7 / 23.0 ms | 22.1 / 23.0 ms |
| First query with empty cache | 18.9 ms | 384.7 ms | 390.0 ms |
| Approximate index build overhead | 1.8 ms | 363.1 ms | 368.0 ms |
| Model initialization | — | 575.6 ms | 555.7 ms |
| Derived cache | 48 KiB | 64 KiB | 112 KiB |
| Process CPU for 40 queries and context scoring | 746 ms | 1,409 ms | 1,427 ms |
| Peak AXIOM process RSS | 42.0 MiB | 524.2 MiB | 597.0 MiB |

Index build overhead is the difference between the first uncached query and an immediate repeat of the same query. RSS excludes Ollama. The model and tokenizer consume another 129 MiB on disk. These are single-run measurements on a small vault. Full-project file scanning and linear vector search can scale differently on larger corpora.

| Local Qwen study on compact 350 | BM25 | Dense E5 | Hybrid RRF |
| --- | ---: | ---: | ---: |
| Correct answers | 3/12 | 5/12 | 4/12 |
| Mean estimated packet tokens on 40 queries | 332.1 | 338.1 | 338.6 |
| Mean actual model prompt tokens on 12 requests | 480.0 | 490.9 | 496.3 |
| Mean model response tokens | 5.8 | 5.2 | 6.9 |
| Mean local model request latency | 1.12 s | 1.09 s | 1.20 s |

The answer model sometimes returned a verification label instead of an evidence code and sometimes omitted one code from a multipart answer. It produced one unrelated code in the BM25 subset. The deterministic coverage scores describe available evidence. The model scores depend on its ability to use that evidence. The local answer study used the same compact renderer and prompt for all modes. Whole-record answer correctness remains unmeasured.

Keep both experiments opt-in. The dense recall gains justify retaining a local semantic option, but the unsupported cases, cold cost, and low absolute answer accuracy argue against making it the default. A reranker would add another model pass. First test abstention and fact-preserving passage selection on a separate development set, then validate on a fresh holdout.

## Permissions and limits

In hosted mode, the existing engine validates project scope, effective active lifecycle, and the exact SHA-256 revision grant before passing any record to either ranker. The cache uses the operator's separate MCP state. Managed Markdown remains authoritative. Each vector cache is keyed by a fingerprint covering the eligible snapshot and model files. On each semantic request, the server rechecks the on-disk revision. Removing a grant from the policy still requires restarting the server, because policy is loaded at startup. Stop the process before deleting its derived `<project>.dense.sqlite3` cache. The next eligible semantic query rebuilds it. Keep writable state and model directories under the operator's control.

The CPU pass scans all eligible vectors and does not embed approved legacy vault excerpts. Long notes can lose meaning past the 256-token embedding window. The cache has one eligible snapshot per project, so switching filters can cause a rebuild. A cosine score or ranked hit cannot establish that the collection answers the question. Compact scoring is lexical and can choose a term-matching but uninformative sentence, especially on paraphrases. Exact deduplication can hide corroborating text in an additional record. Provenance identifies quoted evidence and supports checking the source, while the authoritative record holds the full text.
