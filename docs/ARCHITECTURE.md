# Phase 1 architecture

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

The implementation repo, private configuration, external search state, and Obsidian knowledge are distinct stores. `AXIOM/Start Here.md` provides the link into the owner's navigation. The only paths the engine reads for memory are its owned namespace under the selected vault. Project identifiers are validated and choose physical subdirectories and per-project indexes. Domains and tags describe material within a project. See the [integration proposal](OBSIDIAN_INTEGRATION.md).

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

A Markdown adapter renders bounded, quoted excerpts with IDs, revisions, and source references. Its cost estimate rounds up UTF-8 bytes divided by three. Model-specific tokenization and accuracy vary. The search interface and context renderer have separate responsibilities so a future keyword, semantic, or hybrid retriever can supply the same record structure.

## Scaling and failure modes

Scanning and hashing a whole managed project on retrieval favors immediate visibility of manual note edits over throughput. Project indexes are rebuilt as a unit when the digest changes. Measure cold and warm lookup latency and scan size before adding incremental fingerprints or an explicit synchronization watcher. The file lock protects cooperating local processes. Obsidian edits and sync clients can race with filesystem operations, and they do not participate in the AXIOM revision protocol. Use the CLI for changes that need durable history and review.

Verified notes can outrank better lexical matches. Full Markdown excerpts can drop to a shortened top result when the budget is tight. Persistent provenance helps users validate claims but does not confer truth on source content.
