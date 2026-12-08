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

The holdout contains 17 same-project records and one foreign canary, with 16 supported and eight unsupported questions. Evidence labels identify full, literal sentences with values, dates and conditions. Recorded source recall measures whether the top eight included the expected IDs. Coverage measures whether the packet preserved the exact facts and their source IDs. Long synthetic journal entries deliberately put some facts deep in source notes and exercise the larger budgets. All packet variants use the same local tokenizer for a fair comparison even though the shipped default uses the byte estimate.

The local answer run uses 11 predetermined questions across all seven budgets. It compares existing dense retrieval with whole-record context against gated dense retrieval with adaptive adjacent passages. The same prompt asks for short values delimited by semicolons or `INSUFFICIENT`. A question earns credit when every labeled value matches, with case, punctuation, and a small set of unit spelling differences normalized. Output phrasing outside this rubric can count as a miss. This is actual generation on one small local model and synthetic corpus.

## Try on a selected local project

```sh
axiom --config /path/to/selected/config.json context --project your-project \
  --task "compare the rollout qualification and backup schedule" --budget 4096 \
  --retrieval-mode dense --embedding-model .local/models/multilingual-e5-small \
  --passage-context passage --adaptive-context \
  --context-tokenizer .local/models/qwen2.5-3b-instruct/tokenizer.json
```

Add `--answerability-gate` to try abstention. The gate covers managed dense and hybrid retrieval, including on an operator-configured MCP server. Approved legacy excerpts retain their existing separate retrieval path. On MCP, all model files and format options are operator-supplied at launch. Tool callers receive no file access and cannot change the gate or allocator. Hosted tokenizer mode applies the larger of the exact count and the previous byte estimate, keeping the previous disclosure-size bound. Only eligible, exact active revisions reach either ranking or the passage scorer.
