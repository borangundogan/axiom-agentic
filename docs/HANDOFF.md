# AXIOM Phase 1 handoff

The local CLI implements shared persistent memory using Pydantic, human-readable Markdown with YAML, and per-project SQLite FTS5. It supports add, get, revision history, search, context export, session import, explicit review, draft handoffs, and index recovery.

The owner approved an AXIOM-owned landing note linking to the existing index. The landing link resolves, and the sampled navigation files match their pre-activation hashes. The linked-note backlink can be checked in Obsidian during the first workflow pilot. The development workflow uses a disposable synthetic vault. The private GitHub remote remains pending until the owner's identity can be verified.

On six synthetic retrieval tasks, B2 returned 100% macro precision and recall, with zero stale selections and 186.5 mean estimated tokens. B1 reached 28.6% precision and 100% recall, with six stale selections. Treat the results as deterministic retrieval measurements on a small fixture. Reproduce with `.venv/bin/python -m pytest` and `.venv/bin/python benchmarks/run.py`.

Research next: review the navigation pilot, agree on sensitive-data boundaries for cross-agent context, and define queries that test lexical mismatch, stale decisions, and ambiguous scope. Measure cross-agent continuity with blinded downstream tasks before choosing a semantic retriever or adding a protocol server.
