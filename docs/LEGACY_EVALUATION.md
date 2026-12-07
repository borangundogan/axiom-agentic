# v0.2.0 retrieval evaluation

The benchmark creates a disposable vault with eight approved notes and two unapproved old notes across research and engineering. It runs 12 synthetic evaluation queries against a fixed glossary and a literal-keyword baseline. The labels identify ten required sources. Neither policy has access to those labels at runtime. Both use a 1,000-estimated-token context budget and a limit of four candidates per source. Results score citations actually emitted, with micro precision and recall. Stale selections count unapproved old sources delivered. Regression tests separately enforce changed-digest rejection and managed supersession.

| Policy | Precision | Recall | Mean context bytes | Mean estimated tokens | Latency p50 / p95 | Stale selections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Literal keywords | 4/12 (33.3%) | 4/10 (40%) | 492.3 | 164.5 | 0.96 / 1.01 ms | 0 |
| Fixed project glossary | 9/17 (52.9%) | 9/10 (90%) | 612.8 | 204.6 | 1.06 / 1.16 ms | 0 |

Latencies measure seven in-process builds per query for each policy, including file reads, digest checks, ephemeral indexing, and rendering. The small synthetic vault fits in filesystem cache. Timings are local and exclude CLI startup, network access, and model inference. Token counts are UTF-8 bytes divided by three, rounded up per context.

The glossary recovered “confidence agreement,” “mutual exclusion,” and “derived cache” by adding familiar technical terms. Both policies missed “tag ceremony and rollout memo” because neither the corpus nor the glossary contained enough release-specific terminology. Common words in “chart palette and axes” also admitted unrelated research notes. Expansion improved overall precision on these fixtures while still adding irrelevant records on several queries. Section-level approval and digest pinning delimit evidence, and they cannot tell whether an approved, unchanged claim has become obsolete.

The original six-task [Phase 1 benchmark](EVALUATION.md) retained its selection scores. The original [Phase 1.5 pilot](PHASE_1_5_VALIDATION.md) retained 42.9% precision, 69.2% recall, 264.3 mean estimated tokens, and zero stale selections for active, domain-scoped FTS5. Those corpora, gold sets, and filters differ from this experiment. All three are deterministic retrieval studies. They made zero model calls. No LLM task or human review performance is measured.

Run `.venv/bin/python -m pytest`, `.venv/bin/python benchmarks/run.py`, `.venv/bin/python benchmarks/phase15.py`, and `.venv/bin/python benchmarks/legacy_run.py`.
