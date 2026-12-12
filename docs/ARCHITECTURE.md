# AXIOM architecture

AXIOM stores explicit, human-readable memories and assembles task context for whichever agent receives it. An agent's context window is the transient input for one request. External memory persists independently through time, agent or model changes.

```mermaid
flowchart LR
    Chat["Agent or chat session"] --> Packet["Validated session JSON"]
    Packet --> Inbox["AXIOM draft inbox"]
    Inbox --> Review["Owner review"]
    Review --> Markdown["Active Markdown memory"]
    Markdown --> Index["Derived per-project SQLite FTS5"]
    Index --> Context["Bounded Markdown context"]
    Context --> Chat
    Human["Obsidian user"] --> Landing["AXIOM landing note"]
    Landing --> Legacy["Existing vault index"]
    Markdown -. "Source references" .-> Legacy
```

## Storage and navigation

### Event-driven intake and review

```mermaid
flowchart LR
    H["Owner-selected excerpt or marked Codex prompt"] --> E["Durable event and source digest"]
    Stop["Opt-in project-local Codex Stop"] --> Extract["Bounded prose extraction with exact offsets"]
    Extract --> E
    E --> D["Bound project, privacy, importance and duplicate rules"]
    D --> I["Ignore receipt"]
    I --> Inventory["Owner inventory and exact tombstone replacement"]
    D --> P["Write-ahead session plan"]
    P --> M["Exact Markdown draft"]
    M --> G["Grouped review and exact digest batch decisions"]
    G --> R["Active local record"]
    G --> Archived["Archived draft"]
    M -. "Only for eligible non-Stop sources" .-> Auto["Authorized low-risk guard"]
    Auto --> R
    R --> S["Separate owner decision for hosted pins"]
```

The worker's private journal lives beside derived state, while durable memory stays in Markdown. Both automation and manual review use the existing session and revision engine. Ignored unlinked events can lose their raw content under an explicit retention policy and an owner-reviewed inventory. The unique event identity remains durable. [Automatic extraction and review](AUTOMATIC_MEMORY_EXTRACTION.md) · [Memory Manager design](MEMORY_MANAGER_DESIGN.md)

### Synthetic semantic nominations

An operator-pinned source window binds one synthetic exchange, its message roles and its file hash. The experimental host stdio service accepts only nominations. The same validator resolves exact quotes, offsets and runtime roles for offline ballots. It sends supported candidates through the existing event journal and grouped draft review. Conversational consent is a proposed type derived from the source, and factual verification is unverified until owner review. Hosted disclosure remains a separate policy. No runtime hook loads the experimental service. [Semantic experiment and measurements](SEMANTIC_EXTRACTION_EVALUATION.md)

Native evaluation can pin a bounded packet of trial windows with separate project routes for each arm. Codex or a private Web plugin can submit only a named trial's ballot. The native schema distinguishes an approved decision, refusal, revocation, hypothetical and approval of an example. A verified-work candidate requires both the report and a separately pinned artifact. Both still enter the operator's draft-review boundary. The local trace records exact validated quotes and dispositions, with no tool for reading private context or approving revisions. [Native host study](NATIVE_HOST_EVALUATION.md)

The implementation repo, private configuration, external search state, and Obsidian knowledge are distinct stores. `AXIOM/Start Here.md` provides the link into the owner's navigation. The default managed-memory search scans only its owned namespace under the selected vault. Project identifiers are validated and choose physical subdirectories and per-project indexes. Domains and tags describe material within a project. See the [integration proposal](OBSIDIAN_INTEGRATION.md).

```text
AXIOM/
├── Start Here.md
├── Memory/<project>/<id>.md
├── Inbox/<project>/<session-id>/<id>.md
├── Handoffs/<project>/<id>.md
└── Revisions/<project>/<id>/<revision>.md
```

Records keep their paths after review. Stable IDs separate identity from title and support links and revisions. Supersession is represented by a confirmed successor, so publication changes one canonical record. The predecessor stays on disk and AXIOM calculates its effective lifecycle.

The engine stages files in the destination directory and publishes them atomically. The vault-level lock serializes cooperating CLI processes. A revision stores the previous bytes before publishing the replacement. Retrying after a failed publish can reuse that snapshot. A session import builds a directory in staging and renames it into the inbox in one operation. Its digest and deterministic item IDs make an identical retry idempotent.

## Retrieval

A project scan validates Markdown and derives effective lifecycle. Its content digest allows FTS5 to reuse an unchanged index. Keyword queries use up to 32 literal terms with OR semantics and filters on domain, type, and lifecycle. Ordering prefers active records, then verified and confirmed records, then weighted BM25, recency, and ID. SQLite serves as a disposable cache that can be rebuilt even when its database is corrupt. [SQLite FTS5 reference](https://www.sqlite.org/fts5.html)

A Markdown adapter renders bounded, quoted excerpts with IDs, revisions, and source references. Its cost estimate rounds up UTF-8 bytes divided by three. Model-specific tokenization and accuracy vary. The search interface and context renderer have separate responsibilities and can be evaluated independently.

### Optional semantic retrieval in v0.5.0

```mermaid
flowchart LR
    M["Canonical project Markdown"] --> S["Validate records and resolve lifecycle"]
    P["Hosted operator policy and exact revision pins"] --> S
    S --> A["Eligible managed snapshot"]
    A --> F["SQLite FTS5 and BM25"]
    A --> V["Local E5 CPU encoder and derived vector cache"]
    F --> H["Optional RRF hybrid"]
    V --> H
    F --> C["Whole-record or compact quoted context"]
    V --> C
    H --> C
    C --> O["Budgeted packet with provenance"]
```

BM25 remains the default. The operator can select dense or hybrid over the same project-scoped engine. Hosted reads apply grant checks before either cache is populated. Vectors are derived state scoped to a model fingerprint and eligible project snapshot. Original Markdown remains the record of truth. Compact context is independently configurable and allocates an existing budget to exact source spans. The [retrieval evaluation](INTELLIGENT_RETRIEVAL.md) compares candidate quality, passage coverage, and actual local answer correctness.

### Optional answerability and passage selection in v0.5.1

```mermaid
flowchart LR
    P["Project scope, active lifecycle and required digest pins"] --> R["Authorized ranked records"]
    R --> G["Optional cosine, margin and lexical gate"]
    G -->|Abstain| N["Empty evidence packet"]
    G -->|Pass| S["Select whole records or exact sentence windows"]
    C["Request within project and agent caps"] --> S
    T["Local tokenizer or byte estimate"] --> S
    S --> O["Budgeted packet with exact revision provenance"]
```

The gate uses signals from the already authorized snapshot. It can reduce weak results and can also omit useful ones. Activation and owner review still follow the existing workflow. Passage scoring uses only the retrieved text and keeps its character offsets. The renderer can give multiple topics a share of the available space and stop when further passages offer little new evidence. Its tokenizer is separate from the 256-subword E5 input and from the downstream model's complete context window. The [reliability benchmark](RELIABLE_RETRIEVAL.md) sweeps seven packet ceilings and measures each layer independently.

### Optional contextual chunks in v0.5.2

```mermaid
flowchart LR
    M["Authoritative Markdown"] --> A["Project scope, lifecycle and exact hosted pins"]
    A --> C["Heading and paragraph analysis"]
    C --> V["Incremental revision-bound E5 vectors"]
    C --> F["In-memory chunk FTS5"]
    A --> D["Document dense route"]
    V --> R["Candidate pool and parent-aware RRF"]
    F --> R
    D --> R
    R --> P["Exact quoted source ranges within budget"]
    P --> S["Optional local structured clause verification"]
```

The authorized snapshot is passed to the ranker before chunking. SQLite stores offsets and vectors, and revision edits replace only affected parent rows. The lexical chunk table is ephemeral. Policy reload and digest validation follow the existing hosted boundary. Each quoted chunk identifies its record ID, revision, path, body offsets, and digest. The local verifier checks exact assertions for scope, conditions and validity intervals. Missing or conflicting clauses never imply a verified fact. [Architecture review](ADVANCED_RETRIEVAL_REVIEW.md) · [Evaluation protocol](CONTEXTUAL_EVALUATION.md)

The GTE cross-encoder lives in a separate offline benchmark. It reorders the existing pool, leaving the document route, source spans, and policy unchanged. The prose holdout showed a small rank gain at higher query cost, so the GTE runtime stays outside the production package. [Reranking results](RERANKING_EVALUATION.md)

## Scaling and failure modes

Scanning and hashing a whole managed project on retrieval favors immediate visibility of manual note edits over throughput. Project indexes are rebuilt as a unit when the digest changes. Measure cold and warm lookup latency and scan size before adding incremental fingerprints or an explicit synchronization watcher. The file lock protects cooperating local processes. Obsidian edits and sync clients can race with filesystem operations, and they do not participate in the AXIOM revision protocol. Use the CLI for changes that need durable history and review.

Verified notes can outrank better lexical matches. Full Markdown excerpts can drop to a shortened top result when the budget is tight. Persistent provenance helps users validate claims but does not confer truth on source content.

## Source walkthrough

The [codebase guide](CODEBASE_GUIDE.md) maps the tracked repository, module dependencies, and the exact `axiom context` execution path in v0.2.0. Markdown remains the source of truth. SQLite accelerates matching and ranking, and the renderer controls what text reaches the prompt.

Phase 1.5 tightened review integrity for imported sessions and handoffs and aligned Unicode normalization between the corpus and queries. The [realistic pilot](PHASE_1_5_VALIDATION.md) exposed misses on paraphrases, which motivates comparing the lexical baseline with explicit project glossary terms on held-out queries. The [Obsidian integration design](OBSIDIAN_INTEGRATION.md) keeps legacy text retrieval separate from the persistent managed index.

## Scoped legacy context in v0.2.0

A context command can opt in to an explicit legacy allowlist. The adapter checks project and vault identity, opens each permitted path relative to the vault descriptor, verifies its digest, and extracts the approved section. An optional project glossary expands terms for both retrieval paths.

```mermaid
flowchart LR
    Q[Context command] --> G[Optional project glossary]
    G --> M[Managed FTS5 and active lifecycle filter]
    G --> L[Approved legacy paths and headings]
    L --> D[Read-only file descriptors and SHA-256]
    D --> E[Ephemeral FTS5 passages]
    M --> R[Shared budget and quoted provenance]
    E --> R
    R --> S[Markdown on stdout]
```

Managed records retain their existing canonical and derived storage model. Legacy passages use memory scoped to one invocation. Hosted-mode output requires separate approval on each selected legacy source. See [the configuration guide](OBSIDIAN_INTEGRATION.md), [holdout results](LEGACY_EVALUATION.md), and [future private deployment](DEPLOYMENT.md).

## Future tool boundary

The [MCP permission design](MCP_PERMISSIONS.md) places project-scoped retrieval, draft staging, and owner review behind separate capabilities. The current CLI assumes a trusted operator. A future adapter must bind the vault, project, operation, and destination to authorization rather than model-supplied paths or labels.

## Local stdio adapter in v0.3.0

```mermaid
flowchart LR
    Client["Codex or Claude Code"] -->|JSON-RPC over stdio| MCP["AXIOM MCPServer"]
    Policy["Operator policy"] --> MCP
    MCP -->|Scoped read| Engine["MemoryEngine · active lifecycle and digest pins"]
    Vault["Canonical Markdown"] --> Engine
    Engine --> Cache["Isolated lock and FTS5 cache"]
    Engine --> Format["Bounded Markdown formatter"]
    Format --> MCP
    MCP -->|Granted draft only| Spool["External proposal packets"]
    Spool --> Owner["Owner CLI · import and review"]
    Owner --> Vault
```

The existing engine handles ranking, lifecycle, and context. Only the operator's pinned managed records reach the MCP index. The proposal path emits the existing session-update format into external storage. The owner CLI remains responsible for creating canonical drafts and reviewing exact revisions. For setup and disclosure expectations, see the [local MCP guide](MCP_LOCAL.md).

## ChatGPT Web pilot boundary in v0.4.0

```mermaid
flowchart LR
    Web["ChatGPT Web custom MCP plugin"] --> Queue["OpenAI Secure MCP Tunnel"]
    Tunnel["Local tunnel-client"] -->|Outbound HTTPS polling| Queue
    Tunnel -->|Local stdio| MCP["AXIOM · read-only startup guard"]
    Policy["One project, exact pins, budget"] --> MCP
    MCP --> Engine["Existing memory engine"]
    Engine --> Vault["Disposable synthetic vault"]
    Engine --> Cache["Separate MCP state"]
    Chat["Selected chat messages"] -->|Owner saves validated JSON| Draft["Local draft inbox"]
    Draft --> Review["Owner reviews revision and SHA-256"]
    Review --> Active["Local active memory"]
    Active -->|Separate grant| Pin["Recipient and revision pin"]
```

The local read-only profile is tested over real SDK stdio. The private Web plugin also completed native reads and one approved synthetic proposal over the tunnel. An accidental proposal grant causes the read-only server to refuse startup. The owner temporarily used a separate proposal profile, then restored the original launcher before testing the return read. The manual path uses the same draft store and exact review with an explicit copy and disclosure decision. See the [Web pilot runbook](CHATGPT_WEB_FEASIBILITY.md) and [conversation workflow](CHATGPT_BRIDGE.md).

## Owner review and client handoffs

The [v0.3.1 owner review workflow](CROSS_AGENT.md) uses the service spool as a staging boundary. Preview imports through the existing canonical engine and fingerprints the same file snapshot it displays. Approval checks the expected digest under the writer lock, and disclosure explicitly adds a pin for an exact active revision. Both clients use the same local adapter. Server processes load the updated policy on restart. [ChatGPT Web feasibility](CHATGPT_WEB_FEASIBILITY.md)
