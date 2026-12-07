# Phase 1 evaluation

Run `.venv/bin/python -m pytest` for functional tests and `.venv/bin/python benchmarks/run.py` for synthetic retrieval. The benchmark builds a disposable vault from `benchmarks/fixtures.json`. It evaluates six labeled tasks across two queried projects, plus a distractor project. Fixtures include engineering decisions, product positioning, an outreach template, hypotheses, stale conflicts, a pending draft, and unrelated notes.

| Variant | Selection | Macro precision | Macro recall | Stale record selections | Mean estimated tokens |
| --- | --- | ---: | ---: | ---: | ---: |
| B0 | No external memory | — | 0% | 0 | 0 |
| B1 | Full project memory, excluding pending drafts | 28.6% | 100% | 6 | 533.5 |
| B2 | FTS5 with domain and active-lifecycle filters, top four | 100% | 100% | 0 | 186.5 |
| B3 | Semantic or adaptive retrieval | Pending | Pending | Pending | Pending |

Precision averages the fraction of selected records in the gold set over tasks with selections. Recall averages the fraction of the gold set recovered across all tasks. Stale selections count archived and superseded record hits, including repeated hits across tasks. Estimated tokens measure the rendered package using UTF-8 bytes divided by three. Results describe this small, curated corpus and confound keyword ranking with domain and lifecycle filters. The benchmark made no model calls.

Next evaluation work should add paraphrases, ambiguous topics, longer projects, and unlabeled distractors. Compare no filters, domain filtering, lifecycle filtering, and trust ranking as separate ablations. Measure cold and warm latency and use model-specific token counts in any model study. For downstream experiments define scoring rubrics for task success, consistency, stale knowledge usage, review or intervention rate, research quality, code correctness, and cross-agent continuity. Keep retrieval and downstream results separate.

See [Phase 1.5 validation](PHASE_1_5_VALIDATION.md) for a larger, realistic synthetic query mix, emitted-context scoring, warm and first-call latency, and observed approval steps.
