# AXIOM codebase guide

This walkthrough describes the v0.6.4 candidate. The CLI handles managed and legacy context and digest-bound review. The MCP entry point uses the same engine for explicitly approved context. The separate `axiom-semantic-experiment` launcher accepts exact evidence nominations for pinned synthetic windows or native trial packets. `axiom-events` provides the existing intake, review, and retention workflow. [Native host evaluation](NATIVE_HOST_EVALUATION.md)

## Repository tree

```text
.
├── .github/
│   └── workflows/
│       └── regression.yml
├── .gitignore
├── AGENTS.md
├── CHANGELOG.md
├── README.md
├── benchmarks/
│   ├── fixtures.json
│   ├── codex_event_demo.py
│   ├── contextual_fixture.py
│   ├── contextual_run.py
│   ├── contextual_summary.py
│   ├── gte_reranker.py
│   ├── intelligent_holdout.json
│   ├── intelligent_run.py
│   ├── legacy_holdout.json
│   ├── legacy_run.py
│   ├── memory_manager_run.py
│   ├── memory_extraction_holdout.json
│   ├── memory_extraction_run.py
│   ├── memory_pilot_run.py
│   ├── native_host_pilot.py
│   ├── phase15.json
│   ├── phase15.py
│   ├── reliable_holdout.json
│   ├── reliable_run.py
│   ├── reranking_prose.json
│   ├── reranking_run.py
│   ├── run.py
│   ├── semantic_cases.py
│   ├── semantic_experiment_run.py
│   ├── session.example.json
│   └── web_pilot.py
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ADVANCED_RETRIEVAL_REVIEW.md
│   ├── AUTOMATIC_MEMORY_EXTRACTION.md
│   ├── CHATGPT_BRIDGE.md
│   ├── CHATGPT_WEB_FEASIBILITY.md
│   ├── CODEBASE_GUIDE.md
│   ├── CONTEXTUAL_EVALUATION.md
│   ├── CROSS_AGENT.md
│   ├── DECISIONS.md
│   ├── DEPLOYMENT.md
│   ├── DEVELOPMENT_LOG.md
│   ├── EVALUATION.md
│   ├── HANDOFF.md
│   ├── INTELLIGENT_RETRIEVAL.md
│   ├── LEARNING_JOURNAL.md
│   ├── LEGACY_EVALUATION.md
│   ├── MCP_LOCAL.md
│   ├── MCP_PERMISSIONS.md
│   ├── MEMORY_MANAGER_DESIGN.md
│   ├── MEMORY_MANAGER_EVALUATION.md
│   ├── MEMORY_MANAGER_PILOT.md
│   ├── MEMORY_PILOT_REVIEW.md
│   ├── MEMORY_SCHEMA.md
│   ├── NATIVE_HOST_EVALUATION.md
│   ├── OBSIDIAN_INTEGRATION.md
│   ├── PHASE_1_5_VALIDATION.md
│   ├── PILOT_PROTOCOL.md
│   ├── RELIABLE_RETRIEVAL.md
│   ├── RELEASE_REVIEW.md
│   ├── RERANKING_EVALUATION.md
│   ├── RETRIEVAL_RESEARCH.md
│   ├── ROADMAP.md
│   ├── SECURITY.md
│   ├── SEMANTIC_EXTRACTION_EVALUATION.md
│   └── SEMANTIC_EXTRACTION_RESEARCH.md
├── pyproject.toml
├── src/
│   └── axiom/
│       ├── __init__.py
│       ├── chunks.py
│       ├── cli.py
│       ├── context.py
│       ├── engine.py
│       ├── evidence.py
│       ├── legacy.py
│       ├── mcp_owner.py
│       ├── mcp_server.py
│       ├── memory_events.py
│       ├── memory_extraction.py
│       ├── memory_intake.py
│       ├── memory_manager.py
│       ├── memory_retention.py
│       ├── memory_review.py
│       ├── models.py
│       ├── passages.py
│       ├── relevance.py
│       ├── retrieval.py
│       ├── semantic.py
│       ├── semantic_experiment.py
│       ├── semantic_host.py
│       └── storage.py
├── tests/
│   ├── conftest.py
│   ├── test_bridge_cli.py
│   ├── test_contextual.py
│   ├── test_legacy.py
│   ├── test_mcp.py
│   ├── test_mcp_owner.py
│   ├── test_memory.py
│   ├── test_memory_extraction.py
│   ├── test_memory_manager.py
│   ├── test_reliable_context.py
│   ├── test_semantic.py
│   └── test_semantic_experiment.py
└── uv.lock
```

The tree includes this documentation update. The virtual environment, Git internals, machine configuration, databases, and generated files are excluded.

## Codebase counts

| Scope | Python files | Physical lines | Function definitions | Classes |
| --- | ---: | ---: | ---: | ---: |
| Package in `src/axiom` | 23 | 4,066 | 190 | 69 |
| Tests and fixtures | 12 | 1,847 | 116 | 3 |
| Benchmark scripts | 18 | 2,798 | 95 | 3 |
| Total | 53 | 8,711 | 401 | 75 |

There are 23 package modules including the initializer, eleven test modules, one shared fixture module, and 75 collected pytest cases with the MCP and semantic extras installed. Physical lines include comments and blank lines. Function counts include methods and nested definitions. The counts come from the tracked Python files, Python's `ast` parser, and `pytest --collect-only`. Native evaluation adds no package dependency.

## What to open in Visual Studio Code

| File | Responsibility |
| --- | --- |
| [pyproject.toml](../pyproject.toml#L13) and [uv.lock](../uv.lock) | Package metadata, executable entry point, dependencies, and resolved package versions. Pydantic and PyYAML support the base runtime. The optional MCP extra installs the official Python SDK v2. The lock pins the tested SDK to 2.3.0. SQLite FTS5 comes from Python's SQLite build. |
| [cli.py](../src/axiom/cli.py#L51) | Defines commands and arguments, loads local configuration, builds filters, dispatches methods, and prints results or concise errors. |
| [models.py](../src/axiom/models.py#L56) | Validates project slugs, paths, memory bodies, source references, lifecycle, session packets, configuration, and filters. |
| [engine.py](../src/axiom/engine.py#L51) | Owns memory operations and transitions, project scans, revision history, batch import, effective lifecycle, and search coordination. |
| [storage.py](../src/axiom/storage.py#L24) | Handles file checks, size-limited reads, Markdown and YAML serialization, ownership markers, atomic writes, and the cooperating vault lock. |
| [retrieval.py](../src/axiom/retrieval.py#L17) | Creates and refreshes the derived per-project SQLite index, compiles literal keyword queries, filters records, and ranks candidates. |
| [semantic.py](../src/axiom/semantic.py#L30) | Loads the optional local E5 ONNX model, manages rebuildable project vectors, ranks with cosine, and fuses lexical and dense ranks. The semantic extra uses NumPy, ONNX Runtime, and Hugging Face Tokenizers. |
| [relevance.py](../src/axiom/relevance.py#L45) | Measures cosine strength, the score margin and literal corroboration. Applies the optional answerability gate. |
| [chunks.py](../src/axiom/chunks.py#L88) | Builds heading-aware chunks, updates parent-specific derived vectors, and fuses lexical, dense and document candidates with offset provenance. |
| [evidence.py](../src/axiom/evidence.py#L34) | Checks retrieved source text against explicit scoped clauses using literal assertions and optional validity intervals. |
| [passages.py](../src/axiom/passages.py#L75) | Builds exact sentence or adjacent-sentence offsets and selects passages that fit, prioritizing mixed-topic coverage. |
| [context.py](../src/axiom/context.py#L171) | Renders whole records or exact spans with provenance under either a local tokenizer count or the byte estimate. |
| [legacy.py](../src/axiom/legacy.py#L183) | Validates project and vault approvals, reads pinned sections through read-only file descriptors, builds an ephemeral index, and expands queries using an optional glossary. |
| [mcp_owner.py](../src/axiom/mcp_owner.py#L73) | Runs operator-only proposal inspection, same-digest approval, and explicit policy pinning. |
| [mcp_server.py](../src/axiom/mcp_server.py#L101) | Loads a fixed operator policy, publishes typed stdio tools, and refuses proposal grants in a read-only launch. |
| [memory_events.py](../src/axiom/memory_events.py#L39) | Validates event and policy schemas. Classifies selected excerpts and proposes duplicate, conflict, and recency dispositions. |
| [memory_extraction.py](../src/axiom/memory_extraction.py#L98) | Selects exact blocks from bounded final messages, classifies them, and attaches Stop provenance. |
| [memory_intake.py](../src/axiom/memory_intake.py) | Routes explicit prompt and automatic Stop input, scoped owner CLI commands, and optional existing E5. |
| [memory_manager.py](../src/axiom/memory_manager.py#L34) | Persists event, plan, and receipt journals and resumes interrupted processing with stable canonical record IDs. |
| [memory_retention.py](../src/axiom/memory_retention.py#L40) | Lists expired ignored envelopes and replaces approved, unreferenced inputs with durable tombstones. |
| [memory_review.py](../src/axiom/memory_review.py#L20) | Groups pending drafts and compares the current record with its event, relationships and canonical history. |
| [semantic_experiment.py](../src/axiom/semantic_experiment.py) | Defines bounded windows, verifies exact spans and independent synthetic artifact provenance, and stages review-only events. |
| [semantic_host.py](../src/axiom/semantic_host.py) | Loads an operator-pinned window or named trial packet, routes the proposal through the same validator, and records scoped native call traces. |
| [__init__.py](../src/axiom/__init__.py) | Marks the Python package. |
| [tests/](../tests) | Verifies persistence, review, retrieval, and the installed CLI. [test_mcp.py](../tests/test_mcp.py#L32) launches a real stdio server with the SDK client. |
| [benchmarks/](../benchmarks) | Contains reproducible synthetic inputs, evaluation scripts, and a sample session packet. [web_pilot.py](../benchmarks/web_pilot.py) prepares a disposable read-only profile and measures real local MCP calls without a model. |
| [reranking_run.py](../benchmarks/reranking_run.py) | Compares the same pool-10 hits with and without the offline, benchmark-only GTE adapter. Measures packed evidence and scores answers in a separate Ollama loopback pass. |
| [README.md](../README.md) and [AGENTS.md](../AGENTS.md) | Explain installation and usage, plus workspace rules for memory scope, review, and handoffs. |
| [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md), [SECURITY.md](SECURITY.md), and [MEMORY_SCHEMA.md](MEMORY_SCHEMA.md) | Explain the architecture, rationale, trust boundaries, and stored record format. |
| [OBSIDIAN_INTEGRATION.md](OBSIDIAN_INTEGRATION.md) and [CHATGPT_BRIDGE.md](CHATGPT_BRIDGE.md) | Explain navigation, the proposed legacy-content boundary, and reviewed exchange with chat sessions. |
| [EVALUATION.md](EVALUATION.md), [PHASE_1_5_VALIDATION.md](PHASE_1_5_VALIDATION.md), and [LEARNING_JOURNAL.md](LEARNING_JOURNAL.md) | Record benchmark methods, pilot evidence, limitations, and worked architecture examples. |
| [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md), [CHANGELOG.md](../CHANGELOG.md), [ROADMAP.md](ROADMAP.md), and [HANDOFF.md](HANDOFF.md) | Track implementation, releases, future scope, and the current research handoff. |

## Module dependencies

The arrows point from a caller or importer to its dependency. `context.py`'s reference to the search result type is enabled only during type checking.

```mermaid
flowchart LR
    entry["pyproject.toml · axiom executable"] --> cli["cli.py"]
    mcp["axiom-mcp · mcp_server.py"] --> engine
    mcp --> models
    mcp --> storage
    mcp --> sdk["Official MCP Python SDK"]
    owner["axiom-mcp-review · mcp_owner.py"] --> engine
    owner --> mcp
    owner --> storage
    events["axiom-events · memory_intake.py"] --> worker["memory_manager.py"]
    events --> extract["memory_extraction.py"]
    extract --> rules
    events --> review["memory_review.py"]
    review --> worker
    review --> engine
    events --> retention["memory_retention.py"]
    retention --> worker
    events --> semantic
    worker --> rules["memory_events.py"]
    worker --> engine
    worker --> storage
    rules --> models
    cli --> engine["engine.py"]
    cli --> models["models.py"]
    cli --> storage["storage.py"]
    engine --> models
    engine --> storage
    engine --> retrieval["retrieval.py"]
    cli --> semantic["semantic.py · optional"]
    mcp --> semantic
    engine --> semantic
    semantic --> retrieval
    semantic --> onnx["ONNX Runtime, NumPy, Tokenizers"]
    semantic --> relevance["relevance.py"]
    engine --> legacy["legacy.py"]
    legacy --> retrieval
    legacy --> storage
    legacy --> models
    legacy --> sqlite
    engine --> context["context.py"]
    context --> passages["passages.py"]
    context --> evidence["evidence.py"]
    engine --> chunks["chunks.py"]
    chunks --> semantic
    chunks --> retrieval
    passages --> relevance
    retrieval --> storage
    retrieval --> models
    retrieval --> sqlite["SQLite FTS5"]
    storage --> models
    storage --> yaml["PyYAML"]
    models --> pydantic["Pydantic"]
    context -. "SearchHit type only" .-> engine
```

## Follow a real command

`axiom context --task "explainable AI"` requires a local config with a default project. With a config that has no default, add `--project research-pilot`. `python -m axiom.cli` leads to the same entry point as the packaged executable.

1. [`main()` in cli.py](../src/axiom/cli.py#L295) parses the command and prints the return value of [`_run()`](../src/axiom/cli.py#L181). [`_config_path()`](../src/axiom/cli.py#L145) resolves `--config`, then `AXIOM_CONFIG`, then the default config path. [`load_settings()`](../src/axiom/storage.py#L170) reads and validates the config. The [engine constructor](../src/axiom/engine.py#L53) checks the selected vault's ownership marker.
2. [The context branch](../src/axiom/cli.py#L224) builds `Filters` for one project, an active lifecycle, and the requested or configured limit. [`build_context()`](../src/axiom/engine.py#L412) validates the budget, keeps the active lifecycle filter, and calls [`search_memory()`](../src/axiom/engine.py#L386).
3. Under the [vault lock](../src/axiom/storage.py#L178), [`_indexed()`](../src/axiom/engine.py#L363) calls [`_scan()`](../src/axiom/engine.py#L70) for the project's managed records. [`decode_memory()`](../src/axiom/storage.py#L97) validates YAML and body text. [`_effective()`](../src/axiom/engine.py#L120) applies accepted supersession relationships. The engine hashes the accepted records and passes the resulting snapshot digest to SQLite.
4. [`query_index()`](../src/axiom/retrieval.py#L56) reuses the derived index if the snapshot matches and refreshes it otherwise. In [query construction](../src/axiom/retrieval.py#L75), the text becomes a literal `"explainable" OR "AI"` FTS expression. The query [filters and ranks](../src/axiom/retrieval.py#L81) by lifecycle, verification tier, title/body/tag-weighted BM25, recency, and ID, then applies the limit.
5. [`_indexed()`](../src/axiom/engine.py#L380) joins ranked IDs to validated memory records and relative paths. [`render_context()`](../src/axiom/context.py#L171) quotes source material, adds the record ID, revision, path, and optional source references, and checks its configured budget before each excerpt. The caller receives Markdown.

```mermaid
sequenceDiagram
    participant U as User
    participant C as cli.main / _run
    participant E as MemoryEngine
    participant M as Managed Markdown
    participant F as SQLite FTS5
    participant R as render_context
    U->>C: axiom context --task "explainable AI"
    C->>E: settings, active project filters, query, budget
    E->>M: lock, scan and validate project records
    M-->>E: Markdown bodies and metadata
    E->>F: effective lifecycle, snapshot digest and literal terms
    F-->>E: filtered and ranked IDs
    E->>R: hits with paths and revisions
    R-->>U: bounded, quoted Markdown
```

## Design patterns and trade-offs

- **Authoritative Markdown and a derived index.** People can read the durable records in Obsidian. Rebuilding SQLite recovers search state from those files. Current reads scan and parse a whole managed project before SQLite decides whether to refresh the index.
- **Validated data and thin adapters.** Pydantic defines the data contract. The CLI and renderer handle input and output while `MemoryEngine` owns behavior. This makes the rules usable from tests and alternative entry points.
- **Versioned records and explicit review.** Stable IDs, revision snapshots, and supersession preserve history. Imported drafts need review before retrieval. Direct filesystem writes and session authorization still rely on local operating-system permissions and trusted operator access.
- **Deterministic lexical selection.** FTS5 offers fast term matching and inspectable ranking. It misses unseen synonyms. Trust-first ranking can also put a broad confirmed result before a closer unverified one.
- **Separate navigation and retrieval.** Obsidian's index supports human navigation. The default command searches AXIOM-managed records. Explicit owner approval can add excerpts from legacy notes without adding those bodies to the managed index.

With `--glossary`, [`expand_query()`](../src/axiom/legacy.py#L70) adds project-specific alternatives before either lookup. With `--legacy-manifest`, [`legacy_search()`](../src/axiom/legacy.py#L183) validates vault identity, project, section, and digest, then searches a temporary index. The renderer gives managed records first use of the shared budget. See the [security boundary and usage](OBSIDIAN_INTEGRATION.md#v020-local-legacy-context).


## Follow an MCP request

The installed `axiom-mcp` executable runs [`main()`](../src/axiom/mcp_server.py#L155), which calls [`load_server()`](../src/axiom/mcp_server.py#L53) to match vault identity and select external service state. [`make_server()`](../src/axiom/mcp_server.py#L101) registers tool schemas and the SDK handles discovery and JSON-RPC.

For a read, [`memory_context()`](../src/axiom/mcp_server.py#L121) checks the project and limit before calling [`build_disclosed_context()`](../src/axiom/engine.py#L438). The [service lock](../src/axiom/storage.py#L198) protects the external cache. [`_indexed()`](../src/axiom/engine.py#L363) computes active lifecycle and drops any record missing an exact disclosure pin before passing data to lexical or semantic ranking. The renderer bounds the quoted Markdown. The structured reply contains project, token cap, and context.

The semantic launch option constructs an [`E5Encoder`](../src/axiom/semantic.py#L30) and an operator-selected [`SemanticRanker`](../src/axiom/semantic.py#L96). The ranker receives only eligible managed records and caches their vectors in scoped derived state. When enabled, the gate can abstain before passage scoring. An MCP request must fit the applicable agent policy and project caps. The [reliability runner](../benchmarks/reliable_run.py) scores search, packing, and local generation separately. [Setup and benchmark results](RELIABLE_RETRIEVAL.md)

When granted, [`propose_memory()`](../src/axiom/mcp_server.py#L142) delegates to [`stage_proposal()`](../src/axiom/mcp_server.py#L79). It constructs a `SessionUpdate`, derives a stable ID from content and project, and writes once to external state. Existing [CLI import](../src/axiom/engine.py#L280) and [owner review](../src/axiom/engine.py#L328) handle transitions into canonical memory. A fresh client uses the operator's updated disclosure policy. See [running the local adapter](MCP_LOCAL.md).


## Follow the owner decision

[`inspect_proposal()`](../src/axiom/mcp_owner.py#L21) reads the proposal from the operator-owned spool and checks its deterministic session ID. It calls the existing import and presents a canonical [review snapshot](../src/axiom/engine.py#L197) with an exact SHA-256. The owner command passes the viewed revision and digest to engine review. [`disclose_revision()`](../src/axiom/mcp_owner.py#L46) checks the exact active revision before adding a policy pin, with a retry path for a separate disclosure write. No dependency was added for this owner flow. [Cross-agent commands](CROSS_AGENT.md)

## Follow a local event

[`codex_event()`](../src/axiom/memory_intake.py#L75) turns an explicitly marked prompt excerpt into a stable event. [`stop_events()`](../src/axiom/memory_extraction.py#L113) selects exact passages from an opted-in project-local Stop response and attaches a message hash and offsets. [`enqueue()`](../src/axiom/memory_manager.py) checks the route and persists the payload digest. [`_process_one()`](../src/axiom/memory_manager.py#L167) recovers a plan or classifies the event against project records, imports a draft if applicable, and writes the receipt. [`review_batch()`](../src/axiom/engine.py#L377) verifies all decisions and their exact digests under the vault lock before per-record writes. Stop intake stays review-only. Local activation leaves hosted disclosure under its original separate authorization. [Pilot instructions](AUTOMATIC_MEMORY_EXTRACTION.md)
