# Security and privacy boundaries

- Activate only an existing vault chosen for AXIOM. The engine uses an ownership marker under `AXIOM/`, rejects existing unowned namespaces, and refuses symlink traversal from managed paths. A machine-wide local config is optional. Its permissions and location are the owner's responsibility.
- Managed paths are project-scoped. The index check reads no legacy note contents. Legacy text, attachment data, and backlinks are outside the FTS5 input. Approved note references remain local provenance strings until intentionally shared.
- Stage agent JSON as drafts. Imports reject unknown fields, oversized input, source paths that escape the vault, and evidence statuses reserved for review. Pydantic validates stored records, and a restricted YAML loader rejects duplicate keys and aliases. Malformed files are left in place for repair. Reindex reports their paths.
- Quoted retrieved text is untrusted. Escaping constrains how Markdown is rendered. A receiving model can still misinterpret quoted instructions. Apply higher-priority agent instructions and human review before using retrieved context for sensitive decisions.
- Keep Git limited to implementation and synthetic data. Keep local configs, session payloads, exported context, and SQLite caches outside tracked files. The cache includes plaintext managed memory, and a private copy of Markdown and revision files contains the original data. Use filesystem encryption where appropriate.
- AXIOM has no network service or model client in Phase 1. Obsidian Sync or other sync tools may copy the new namespace if separately enabled. Sending a context package to a model provider can disclose its contents to that provider.
- The namespace marker protects against routine misconfiguration. Filesystem access by another local account or agent is governed by OS permissions. The advisory lock assumes cooperating AXIOM instances and provides no integrity guarantee against direct access or sync conflicts.

### Review integrity after Phase 1.5

Use `review` to assign a trusted label to an agent draft. The CLI freezes reviewed agent content and permits archiving; put corrections in a fresh reviewed proposal. This boundary governs cooperating CLI callers. OS permissions govern direct Markdown editing and who may operate the manual input path. Legacy source reads require the separate, owner-approved scope described in the [read-only proposal](OBSIDIAN_INTEGRATION.md).

### Web test boundary

The read-only launcher rejects a policy with any proposal grant. It starts with a separate synthetic vault, a single allowed project, an exact disclosure pin, and dedicated service state. Workspace and tunnel authorization prove who may connect. AXIOM still decides which project and record revision may be returned. Keep runtime credentials outside Git, tool arguments, transcripts, and screenshots. Owner activation for a manual import uses the previewed revision and SHA-256. A recipient-specific disclosure is a separate grant. [Runbook](CHATGPT_WEB_FEASIBILITY.md)

### Retrieval and context options

The exact hosted revision grant is checked before candidate ranking or passage encoding. Relevance gating decides whether to supply eligible evidence. It confers no permissions. The server enforces the lowest applicable project and agent budget and checks both counts when a model tokenizer is configured for hosted output. Tokenizer and embedding paths are local operator settings. The hosted tool accepts only its existing project, query, and budget inputs. [Reliability evaluation](RELIABLE_RETRIEVAL.md)
