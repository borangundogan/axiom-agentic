# v0.5.2 evaluation protocol

The frozen control is `9490a09` with the original v0.5.1 holdout, quantized E5 and SQLite. The new synthetic generator defines 50 development cases and 100 holdout cases. Project families, note bodies and numbers differ across splits. The benchmark labels exact character offsets, source revisions, scope, dates, and expected support before any runs. The held-out templates share task forms with development, so this measures transfer to unseen project families under controlled conditions. It cannot establish recall on private notes or broad language domains. [Fixture generator](../benchmarks/contextual_fixture.py)

The primary comparison is parent Recall@5 and full-clause fact coverage at 2,048 tokens. For promotion, require at least a five-point gain in one of these coverage metrics, no more than a three-point overall supported Recall@5 loss, and no observed permission violations. A latency check requires warm p95 under 250 ms on the M3 for the retrieval and packing path before model generation, or an explicitly opt-in slow path. Require a positive grounded-answer result before considering default changes. Report all results, including per-language losses, hard-negative failures, and the consequences of shared templates. Compare verification at equal retrieval depth and track false abstentions separately. If a candidate misses any target it can remain an experiment.

The generation subset is fixed before scoring. Use the first two held-out project families, select their long, mixed, and hard-unsupported questions, and compare the same local generator across dense whole, ungated contextual passages and gold context at 1,024, 2,048, 4,096 and 8,192. Score evidence values, units, scope and abstention with fixed rules. Gold retrieval uses the expected parent records with whole packing. Gold context injects exact labeled spans so the answer model can be evaluated independently. Keep model assets, run outputs and receipts local.

The split hashes are `cfcc1c49c360c9e783a313784c817d2509d3ffd2158d88732e94b928cf0b635f` (development) and `4cc34e10fd42b033daaf5173dbb7ceaf828c587f7cab8c63d7bbec9453e4d4df` (holdout).

## Reproduce the comparison

```sh
uv sync --locked --extra mcp --extra semantic
mkdir -p .local/v052-evaluation
.venv/bin/python benchmarks/contextual_fixture.py
for split in development holdout; do
  .venv/bin/python benchmarks/contextual_run.py --split "$split" \
    --embedding-model .local/models/multilingual-e5-small \
    --context-tokenizer .local/models/qwen2.5-3b-instruct/tokenizer.json \
    > ".local/v052-evaluation/$split.json"
  .venv/bin/python benchmarks/contextual_summary.py ".local/v052-evaluation/$split.json" \
    > ".local/v052-evaluation/$split-summary.json"
done
```

For the local generation study add `--ollama-model qwen2.5:3b-instruct --model-checkpoint .local/v052-evaluation/model.jsonl` to the holdout. The harness binds to loopback and sends synthetic queries and packets. Identical prompts reuse prior model receipts. Get exact E5 and Qwen tokenizer artifacts from the [v0.5.0 model setup](INTELLIGENT_RETRIEVAL.md) and [v0.5.1 tokenizer setup](RELIABLE_RETRIEVAL.md). For isolated peak RSS, run `--resource-mode dense` and `--resource-mode chunk-hybrid-40` in separate processes without generation. Index build overhead is estimated by subtracting an immediate warm query from the first query. CPU and latency measure the AXIOM process. Generation reports Ollama counters separately.

Whole-record candidate span recall credits any labeled offset inside a retrieved parent. Chunk candidate span recall requires a selected range to cover that labeled offset. Packet coverage requires the evidence in the assembled text or exact quoted range. Precision divides relevant results by the fixed cutoff, with unsupported queries contributing zero. Recall and ranking measures include supported cases and questions with some relevant evidence. All-clause coverage means all labeled evidence spans survived, including both sides of a conflict. For verification, the benchmark supplies explicit keys, scope and dates, excluding all expected values and source IDs. This is a controlled test of verification given structured intent. Open-ended intent parsing and factual inference from general prose remain unmeasured.

## Use the opt-in path

```sh
axiom --config /path/to/selected/config.json context --project your-project \
  --task 'What is the staging timeout on 2026-08-03?' --budget 2048 \
  --retrieval-mode chunk-hybrid --embedding-model .local/models/multilingual-e5-small \
  --candidate-pool 40 \
  --verify-clauses '{"clauses":[{"key":"Timeout","scope":"staging","as_of":"2026-08-03"}]}'
```

Modes `plain-chunk` and `contextual-chunk` isolate the effect of adding titles and heading breadcrumbs. `chunk-hybrid` combines contextual dense spans, chunk BM25 and the original document route. A parent contributes one fusion vote per route. Each parent supplies up to three distinct ranges. Document fallback uses its best available raw chunk. Existing explicit `--compact-context` or `--passage-context` options select the earlier renderers instead. Close cooperating processes before removing a derived chunk cache. Its next query rebuilds it from the selected snapshot.

The verifier recognizes exact assertions such as `Timeout [staging] = 42 minutes @ 2026-06-01..2026-12-31.`. An undated assertion can support a request with no explicit date. An as-of request requires a valid interval. Distinct in-scope values yield conflict, and a mismatch with an optional requested value also yields conflict. The verifier only sees full assertion lines from emitted spans. It checks consistency against quoted text, while owner review establishes whether those records should be trusted. Ordinary prose may be insufficient under this method. Hosted chunk retrieval remains operator-configurable without new model-supplied arguments, and the verifier is currently exposed on the local CLI.

## Reranker preflight

GTE Multilingual Reranker Base is Apache 2.0 at revision `9ba3cad4568fc0c9299265c963d1eb11df23840d`. The two large assets total about 629 MB. The upstream checkpoint declares native `GteForSequenceClassification` in Transformers 5.23.0. Use a separate arm64 CPU environment on the macOS 14.5 test machine, with local-only loading, no remote model code, safetensors, and SHA-256 checks for each file. Float32 weights alone are approximately 1.22 GB, before working memory and the still-loaded E5 process. Benchmark CPU time and RSS before considering acceleration. Current PyTorch distributions document macOS 15+ for supported MPS builds. [Pinned GTE checkpoint](https://huggingface.co/Alibaba-NLP/gte-multilingual-reranker-base/tree/9ba3cad4568fc0c9299265c963d1eb11df23840d) · [PyTorch platform requirements](https://github.com/pytorch/pytorch/blob/main/RELEASE.md)

The optional benchmark adapter ranks the same hybrid candidates by the best cross-encoder logit over up to two quoted passages per parent. It has no production dependency. Its independent contribution and runtime measurements require owner approval for the weights and a successful local load. BGE Reranker v2 M3 is a comparison option if GTE results justify the additional footprint. [BGE model card](https://huggingface.co/BAAI/bge-reranker-v2-m3)

## Holdout results

| Method | P / R @1 | P / R @3 | P / R @5 | P / R @10 | MRR / nDCG | Candidate exact-span recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 whole | .700 / .667 | .300 / .778 | .200 / .889 | .110 / 1.000 | .824 / .865 | 100.0% |
| E5 dense whole | .600 / .556 | .340 / .911 | .218 / .989 | .110 / 1.000 | .789 / .841 | 100.0% |
| v0.5.1 dense gate | .600 / .556 | .337 / .900 | .216 / .978 | .109 / .989 | .783 / .834 | 98.9% |
| v0.5.1 hybrid whole | .630 / .589 | .347 / .933 | .214 / .967 | .110 / 1.000 | .808 / .856 | 100.0% |
| Plain chunks | .680 / .644 | .343 / .922 | .210 / .944 | .105 / .944 | .840 / .867 | 94.4% |
| Contextual chunks | .670 / .633 | .337 / .900 | .214 / .967 | .110 / 1.000 | .836 / .876 | 100.0% |
| Chunk hybrid, pool 10 | .640 / .600 | .350 / .944 | .216 / .978 | .110 / 1.000 | .825 / .869 | 100.0% |
| Chunk hybrid, pool 40 | .640 / .600 | .350 / .944 | .216 / .978 | .110 / 1.000 | .824 / .868 | 100.0% |

German cross-language and Spanish same-language Recall@5 reached 100% in every arm. Turkish cross-language Recall@5 was 0% BM25, 90% dense, 70% old hybrid, 50% plain chunk, 70% contextual chunk and 80% for either chunk hybrid pool. Each language slice covers ten independent project families with a shared question form. A document route still matters for multilingual recall. Titles and headings improved chunk Recall@10 from 94.4% to 100%. The wider hybrid pool produced identical recall and slightly worse nDCG than pool 10.

| Budget | Dense whole all-clause coverage / mean packet tokens | Plain chunks | Contextual chunks | Chunk hybrid 40 | Gold retrieval with whole packing |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,024 | 88.9% / 955 | 94.4% / 669 | 95.6% / 935 | 97.8% / 936 | 92.2% / 259 |
| 2,048 | 100% / 1,785 | 94.4% / 904 | 100% / 1,916 | 100% / 1,980 | 100% / 264 |
| 4,096 | 100% / 1,984 | 94.4% / 918 | 100% / 2,231 | 100% / 2,368 | 100% / 264 |
| 8,192 | 100% / 1,984 | 94.4% / 918 | 100% / 2,231 | 100% / 2,368 | 100% / 264 |

The fixture packs each labeled claim in one complete line, so span coverage equals all-clause coverage in these aggregate scores. The fixed gold-context packet preserved all labeled evidence at all four budgets and used a mean of 254 tokens. At 2,048, contextual chunks and either hybrid pool correctly classified all 100 structured cases, with 10/10 unsupported rejections and 0/70 false abstentions on fully supported cases. At 1,024, chunk hybrid 40 rejected 10/10 and gave false abstentions on 2/70 fully supported cases. The older cosine gate rejected 0/10 in this hard-negative set and suppressed one of the 70 fully supported queries. This older comparison counts suppression of the candidate list. The structured verifier predicts evidence status after packing and benefits from the supplied structured intent and a deliberately controlled assertion grammar.

| M3 lookup and build cost | Dense whole | Contextual chunks | Chunk hybrid 40 |
| --- | ---: | ---: | ---: |
| Cold retrieval p50 / p95 | 426 / 467 ms | 251 / 288 ms | 670 / 758 ms |
| Warm retrieval p50 / p95 | 13.6 / 15.5 ms | 13.7 / 17.2 ms | 18.5 / 24.4 ms |
| Approximate cold index overhead p50 / p95 | 412 / 452 ms | 238 / 273 ms | 640 / 736 ms |
| Warm retrieval and 2,048-token packing p95 | 35.9 ms | 38.5 ms | 44.5 ms |
| Mean warm retrieval / 2,048 packing CPU | 17.8 / 13.5 ms | 19.5 / 15.6 ms | 27.3 / 16.8 ms |
| Derived cache across ten holdout projects | 400 KiB | 1,180 KiB | 1,580 KiB |

In isolated five-project development processes, peak AXIOM RSS was 1,035 MiB for dense whole and 1,064 MiB for chunk hybrid 40. Process RSS includes the E5 runtime and transient corpus handling. The development and holdout timings describe a small synthetic workload. The chunk hybrid pays both for passage indexing and for the retained document route, which explains most cold overhead.

### Actual local answers

Six predetermined cases per arm and budget used the same local Qwen 2.5 3B model. Entries are exact score and mean actual prompt tokens. Literal-value presence is available separately in the raw run. It gives partial credit for useful information without treating extra or contradictory prose as correct.

| Budget | Dense whole | Ungated chunk hybrid 40 | Gold retrieval | Gold context |
| ---: | ---: | ---: | ---: | ---: |
| 1,024 | 4/6 · 1,083 | 6/6 · 1,008 | 4/6 · 529 | 4/6 · 337 |
| 2,048 | 4/6 · 2,053 | 4/6 · 2,099 | 4/6 · 529 | 4/6 · 337 |
| 4,096 | 4/6 · 2,169 | 4/6 · 2,503 | 4/6 · 529 | 4/6 · 337 |
| 8,192 | 4/6 · 2,169 | 4/6 · 2,503 | 4/6 · 529 | 4/6 · 337 |

At 1,024, both dense-whole long queries produced the later timeout instead of the valid timeout for the requested date. Chunk hybrid returned both dated answers correctly. The gold-context control sometimes echoed the field labels or the entire assertion when asked to return short values. This is a generation or formatting error with gold evidence present. At 2,048 both tested retrieval paths included the requested literal values in all six answers, and both dropped to 4/6 under the stricter exact rubric. The study scored 96 combinations from 48 unique prompts. Ollama recorded 70,681 prompt-evaluation tokens, 474 output tokens and 121.8 seconds across those calls. Mean model latency at 1,024 was 4.24 s dense whole and 2.54 s chunk hybrid in this small, shared-runtime sample.

### Decision

The sealed fixture did not meet the predeclared promotion test at 2,048. The strongest existing whole-record control already reached 100% evidence coverage there, and the new arm had no five-point gain in Recall@5. Compact contextual retrieval is useful at 1,024 and keeps all provenance exact. Neither a 40-candidate pool nor a new vector database is justified by these numbers. Keep the experiments opt-in. Prefer the narrower pool as the next controlled configuration, and test heterogeneous documents with independently written queries and richer prose before attempting a default change. The GTE arm still requires owner approval and experiment results.
