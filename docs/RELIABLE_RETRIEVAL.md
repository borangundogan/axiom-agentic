# Reliable retrieval evaluation

v0.5.1 keeps the v0.5.0 defaults and adds independent experiments for answerability, exact passages, adaptive selection, and model-specific token accounting. Markdown remains the source of truth.

## What the optional gate measures

The gate compares a dense or hybrid result against the best cosine similarity among its returned candidates, the difference between the two highest scores across eligible records, and the largest share of meaningful query terms found in any returned title and its first 4,000 content characters. A strong match clears the gate on its own. A weaker match needs either a margin or literal corroboration. A project with only one eligible record gets zero margin. Passing this heuristic indicates candidate relevance. It cannot verify that the source contains an answer, that a claim is true, or that every part of a mixed question is supported.

The 40 previously used v0.5.0 queries are the development set for this milestone. They are separate from the new [24-query holdout](../benchmarks/reliable_holdout.json). The development sweep compared these examples before running the new holdout.

| Development rule | Supported source recall | Unsupported rejection |
| --- | ---: | ---: |
| Dense, ungated | 97.1% | 0/6 |
| Cosine ≥ .85 | 58.8% | 4/6 |
| Margin ≥ .025 | 38.2% | 5/6 |
| Lexical overlap ≥ .60 | 20.6% | 6/6 |
| Chosen combined rule | 67.6% | 4/6 |

The development selection first favored rules meeting a 75% recall target, then chose the best mean of supported recall and unsupported rejection, using recall as the tie-break. No combined rule met the recall target. The runner froze the selected rule for the new holdout. Accept at cosine ≥ .85, or accept at cosine ≥ .82 with margin ≥ .025 or lexical overlap ≥ .50. The weak development results already justify leaving the gate opt-in.

## Context methods and three different limits

- **Embedding input.** E5 reads up to 256 subword tokens per embedding. The document vector represents the title and initial text. The passage encoder also works in bounded batches. This limit affects how candidates and passages are scored.
- **AXIOM packet.** One request can include up to its configured evidence budget. Run the fixed sweep at 350, 600, 1,024, 2,048, 4,096, 8,192 and 16,384 tokens. The local default remains 1,800 estimated tokens. `project_budget_caps` in AXIOM settings optionally bounds each project. Within MCP the effective cap is the minimum of the local project cap, the agent policy's `max_budget`, and the project's optional `max_budget` in that policy. Requests above the limit are refused.
- **Answer model window.** The model sees the packet, the question, instructions, formatting and generated output. It needs room for all of them. The local study requests an 18,432-token Ollama context with a 55-token response limit. The benchmark logs the actual Ollama prompt and output counts separately from the packet count.

Sentence mode scores complete individual sentences. Passage mode scores exact windows containing the target sentence and up to one adjacent sentence on each side. Both preserve text order and quote from original character offsets. The renderer merges overlapping windows, marks omitted spans, and retains exact record ID, revision and references. The allocator tries to cover terms from different parts of a mixed question before adding more detail. Adaptive mode adds fewer weak or redundant windows when evidence already covers the query. It works within the supplied cap and never chooses a fixed 350- or 600-token ceiling.

The passage search shortlist uses up to five anchor-matching positions and samples the beginning, middle and end of each shortlisted record. This limits local CPU cost, and it can miss a decisive sentence elsewhere in a long document. Adjacent grouping can preserve a qualification that follows a number, but a whole window can exceed a tight budget. The original source remains the way to verify complete wording. The baseline whole-record renderer can truncate its first long record because that behavior predates the new modes.

## Reproduce the benchmark

Install the `semantic` extra and use the pinned E5 files from the [v0.5.0 guide](INTELLIGENT_RETRIEVAL.md). For exact packet accounting, save Qwen's public `tokenizer.json` from revision `14d7620ba47cf51be0b176e14e27e38a34d4ff88` to `.local/models/qwen2.5-3b-instruct/tokenizer.json`. Its SHA-256 is `c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539`. The tokenizer counts raw packet text with padding, truncation and special-token insertion disabled. Prompt templates and model overhead are measured separately in Ollama. [Pinned Qwen tokenizer](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/14d7620ba47cf51be0b176e14e27e38a34d4ff88/tokenizer.json)

```sh
uv sync --locked --extra mcp --extra semantic
mkdir -p .local/v051-evaluation
.venv/bin/python benchmarks/reliable_run.py --split development \
  --embedding-model .local/models/multilingual-e5-small \
  > .local/v051-evaluation/development.json
.venv/bin/python benchmarks/reliable_run.py --split holdout \
  --embedding-model .local/models/multilingual-e5-small \
  --context-tokenizer .local/models/qwen2.5-3b-instruct/tokenizer.json \
  --ollama-model qwen2.5:3b-instruct \
  --model-checkpoint .local/v051-evaluation/model.jsonl \
  > .local/v051-evaluation/holdout.json
```

Omit `--ollama-model` for deterministic ranking, packing and resource measurements. Add `--resource-mode dense-whole` or `--resource-mode gated-adaptive` to run a single renderer in a separate process. The optional model study uses an installed model on loopback. Identical prompts across budgets reuse the measured response, so count them once when tracking local usage. The checkpoint contains synthetic generation receipts and stays under the ignored `.local` directory.

The holdout contains 17 same-project records and one foreign canary, with 16 supported and eight unsupported questions. Evidence labels identify full, literal sentences with values, dates and conditions. Recorded source recall measures whether the top eight included the expected IDs. Coverage measures whether the packet preserved the exact facts and their source IDs. Long synthetic journal entries deliberately put some facts deep in source notes and exercise the larger budgets. All packet variants use the same local tokenizer for a fair comparison even though the shipped default uses the byte estimate. The two fixture hashes are `65702a4ca57982f2421e854255fda27daa6c51008821ff4ac14bbdf56aa6f6a6` for development and `4ae5ecb385a14ab84e37ca137d0da07ede1fcee997e29b40fb47c209ec5f6576` for holdout.

The local answer run uses 11 predetermined questions across all seven budgets. It compares existing dense retrieval with whole-record context against gated dense retrieval with adaptive adjacent passages. The same prompt asks for short values delimited by semicolons or `INSUFFICIENT`. A question earns credit when every labeled value matches, with case, punctuation, and a small set of unit spelling differences normalized. Output phrasing outside this rubric can count as a miss. This is actual generation on one small local model and synthetic corpus.

## Held-out ranking and evidence results

| Top-eight candidate metric | BM25 | Ungated dense | Gated dense |
| --- | ---: | ---: | ---: |
| Precision | 10.6% | 19.4% | 15.4% |
| Supported source recall | 81.3% | 87.5% | 56.3% |
| MRR | 0.781 | 0.820 | 0.563 |
| nDCG | 0.784 | 0.827 | 0.563 |
| Unsupported questions rejected | 0/8 | 0/8 | 7/8 |
| Stale or foreign records returned | 0 | 0 | 0 |
| Mean warm retrieval | 21.3 ms | 24.3 ms | 24.3 ms |

Supported no-hit cases count as zero precision. Correct abstentions on unsupported queries are counted separately from precision. Dense timing includes feature measurement, which is also the input to the gate. The gate rejected five supported questions dense had found, including three questions that required matching a source in another language. The unsupported production override got through because its top result described a closely related staging override. Large similarity, a large margin, and query words are imperfect proxies for claim-level support.

| Packet ceiling | Dense whole facts / mean packet tokens | Dense sentence facts | Dense passage facts | Dense adaptive facts / mean tokens | Gated adaptive facts / mean tokens |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 350 | 40.6% / 337 | 57.3% | 59.4% | 59.4% / 264 | 46.9% / 154 |
| 600 | 46.9% / 577 | 61.5% | 65.6% | 59.4% / 337 | 46.9% / 193 |
| 1,024 | 59.4% / 983 | 44.8% | 65.6% | 59.4% / 435 | 46.9% / 235 |
| 2,048 | 59.4% / 1,749 | 63.5% | 71.9% | 65.6% / 499 | 46.9% / 261 |
| 4,096 | 71.9% / 2,967 | 63.5% | 71.9% | 65.6% / 499 | 46.9% / 261 |
| 8,192 | 77.1% / 5,611 | 63.5% | 71.9% | 65.6% / 499 | 46.9% / 261 |
| 16,384 | 81.3% / 10,456 | 63.5% | 71.9% | 65.6% / 500 | 46.9% / 262 |

At 2,048 tokens, adjacent passages covered 87.5% of expected records and 71.9% of facts. Whole dense covered 71.9% of records and 59.4% of facts. For the mixed retries and backup question, whole dense included one of three facts, adjacent passages included all three, and the gate suppressed the entire result. For a different mixed question about reference budgets and disclosure, the old lexical compact renderer kept both facts and the new semantic renderers kept one. Across the whole fixture, lexical compact peaked at 72.9% fact coverage, close to the 71.9% of adjacent passages and faster to render.

More room did not always retain the facts selected under a smaller budget. For example, sentence-mode coverage fell between 600 and 1,024 tokens as the greedy allocator fit different combinations of excerpts. Adaptive mode reduced token usage but stopped adding useful quotations on some cases. At 2,048 tokens, ungated adaptive retained about 1.50 labeled facts per 1,000 model-counted packet tokens, compared with 0.33 for dense whole. Whole dense recovered additional facts when given more room.

At the 2,048 ceiling, dense whole averaged 69 ms to pack and about 67 ms of process CPU per query. Ungated adjacent passages took 337 ms wall / 580 ms CPU, and ungated adaptive passages took 278 ms wall / 527 ms CPU, including E5 passage scoring. Gated adaptive took 167 ms wall / 314 ms CPU, partly because abstentions skipped passage scoring. Separate single-renderer processes peaked at 472 MiB RSS for dense whole and 490 MiB for gated adaptive. These timings are one Apple M3 run and exclude the Ollama process. A dense-whole packet at the 16,384 ceiling averaged 10,456 Qwen-counted tokens versus 15,251 by the byte estimate, showing why the tokenizer choice matters at larger budgets.

## Local model answers across all budgets

| Packet ceiling | Dense whole exact / factual | Gated adaptive exact / factual | Mean actual prompt tokens, whole / gated | Mean model latency, whole / gated |
| ---: | ---: | ---: | ---: | ---: |
| 350 | 3/11 / 6/11 | 3/11 / 5/11 | 430 / 246 | 1.82 s / 0.39 s |
| 600 | 3/11 / 6/11 | 3/11 / 6/11 | 680 / 286 | 1.50 s / 0.64 s |
| 1,024 | 3/11 / 7/11 | 3/11 / 6/11 | 1,103 / 332 | 1.72 s / 0.63 s |
| 2,048 | 3/11 / 6/11 | 3/11 / 6/11 | 1,974 / 359 | 3.01 s / 0.69 s |
| 4,096 | 3/11 / 6/11 | 3/11 / 6/11 | 3,358 / 359 | 5.48 s / 0.69 s |
| 8,192 | 4/11 / 8/11 | 3/11 / 6/11 | 6,470 / 359 | 14.25 s / 0.69 s |
| 16,384 | 2/11 / 7/11 | 3/11 / 6/11 | 12,147 / 359 | 36.63 s / 0.69 s |

Exact scores use the fixed benchmark rubric. The supplementary factual score is a post-hoc Codex review of saved answers. It credits equivalent wording and units that the question makes explicit. It still requires all requested facts and qualifications, and it accepts a clearly explained abstention. For example, “every 72 hours” is equivalent to “72 hours.” A bare “42” for a cache lifetime omits its unit, and “36” remains wrong. At the largest whole-record budget the model emitted an incorrect cache lifetime and an incorrect references budget. It also explained an otherwise correct abstention, which the exact rubric counted as a failure. The three unsupported model questions received factual abstentions from both approaches at every budget. The gating experiment's seven-of-eight rejection result comes from retrieval, across all eight unsupported holdout cases.

The study scored 154 variant-budget-case combinations from 87 unique local prompts. Ollama reported 281,672 prompt-evaluation tokens, 705 generated tokens, and 708 seconds summed across those unique calls. The longest actual prompt was 16,230 tokens. Ollama showed 7.9 GB for the running model and 100% GPU placement on Apple unified memory. Repeated prompts share their measured response and latency in the table.

**Budget recommendation for this workload.** Start a fact-critical long-note profile at an 8,192-token whole-record ceiling. It produced the best actual answers on this holdout and used about half the prompt tokens of the 16,384 setting. A 1,024 ceiling is a useful latency-sensitive option for routine lookups, with 7/11 factually correct in this study versus 8/11 at 8,192. Ungated adjacent passages at 2,048 preserved 71.9% of labeled facts and are a candidate for another answer study. We did not run generation against that ungated mode, so its answer accuracy is unmeasured. Keep the existing public defaults while validating the profile recommendation on broader tasks and additional local models.

## Try on a selected local project

```sh
axiom --config /path/to/selected/config.json context --project your-project \
  --task "compare the rollout qualification and backup schedule" --budget 4096 \
  --retrieval-mode dense --embedding-model .local/models/multilingual-e5-small \
  --passage-context passage --adaptive-context \
  --context-tokenizer .local/models/qwen2.5-3b-instruct/tokenizer.json
```

Add `--answerability-gate` to try abstention. The gate covers managed dense and hybrid retrieval, including on an operator-configured MCP server. Approved legacy excerpts retain their existing separate retrieval path. On MCP, all model files and format options are operator-supplied at launch. Tool callers receive no file access and cannot change the gate or allocator. Hosted tokenizer mode applies the larger of the exact count and the previous byte estimate, keeping the previous disclosure-size bound. Only eligible, exact active revisions reach either ranking or the passage scorer.
