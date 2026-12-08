# Future retrieval research

AXIOM's current experiments concern one scoped retrieval request and one bounded packet. Future work can start with an offline pilot that asks whether the additional architecture solves a measured failure.

| Direction | Question for AXIOM | Proposed evaluation |
| --- | --- | --- |
| Adaptive RAG | Can query complexity select an appropriate retrieval method, depth and context allotment? The v0.5.1 allocator adapts packing within one search. A future router could choose between no search, one search, or an explicitly bounded second lookup. [Adaptive-RAG](https://aclanthology.org/2024.naacl-long.389/) | Compare correct answers per token with a fixed one-pass baseline and score incorrect abstentions. |
| Agentic RAG | Can a model reformulate a genuinely multi-hop question and issue a second scoped read? Keep the query budget, tool scope and stopping condition outside model control. [Interleaved retrieval](https://aclanthology.org/2023.acl-long.557/) | Use held-out multi-hop questions. Count extra calls, failure loops and ungrounded claims. |
| Temporal RAG | Can an explicit as-of date locate the valid decision at that time? Record effective intervals separately from record creation or review dates. [Temporal reasoning with retrieval](https://doi.org/10.1145/3746252.3761425) | Use dated policy transitions and evaluate active, historical and ambiguous requests separately. |
| GraphRAG | Do owner-reviewed links between decisions, research and projects improve query-focused synthesis within an authorized scope? Graph-derived summaries need source revision bindings. [GraphRAG paper](https://arxiv.org/abs/2404.16130) | Compare a split of global synthesis questions and ordinary factual questions. Include index cost and tests for edge-induced leaks. |
| HippoRAG-inspired associative memory | Do seeded, weighted walks over approved links recover relevant evidence when the query shares few literal words with it? Build and traverse only within the authorized view. [HippoRAG](https://arxiv.org/abs/2405.14831) | Label supporting paths, compare against flat dense and hybrid search, and test that revoked nodes cannot affect ranked results. |

For each trial, preserve authoritative Markdown and rebuildable derived state. A graph, rewrite cache or temporal index would require the same project and exact hosted-disclosure boundary as the existing indexes. Activation and owner disclosure stay separate. Data quality, dated provenance and operator review remain prerequisites for testing against real knowledge.
