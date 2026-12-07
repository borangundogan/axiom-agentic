# Memory schema and lifecycle

A memory consists of YAML frontmatter and a UTF-8 Markdown body. Fields are validated by the Pydantic models in the implementation.

| Fields | Meaning |
| --- | --- |
| `schema_version`, `id`, `title`, body | Version 1 record and stable UUID, display title, and content |
| `project`, `domain`, `tags`, `memory_type` | Lowercase project and domain scopes, optional tags, and category |
| `source`, `source_session`, `originating_agent` | Manual, session, or handoff origin, plus the importing session UUID when applicable |
| `source_references`, `related_memory_ids` | Vault-relative note paths with optional fragments, HTTP(S) URLs, and IDs in the same project |
| `created_at`, `updated_at`, `revision` | Timezone-aware timestamps and positive revision number |
| `verification`, `lifecycle` | Evidence assessment and workflow state |
| `reviewed_at`, `reviewed_by` | Operator review metadata for approved or rejected drafts |
| `supersedes`, `supersession_committed` | Proposed predecessor and recorded activation of an accepted successor |

**Memory types.** Semantic holds facts or hypotheses. Episodic records events and conversations. Procedural captures workflows and preferences. Working holds tasks, open questions, and handoffs. Decision records explicit choices with evidence and trade-offs.

**Verification.** `verified` indicates evidence checked by the owner. `confirmed` indicates a choice accepted by the owner. `hypothesis`, `suggestion`, and `unverified` preserve differences in epistemic status. An active hypothesis remains a hypothesis.

**Lifecycle.** Imported sessions and handoffs begin in `draft`. Owner review with the current revision approves them into `active` or rejects them into `archived`. An accepted `confirmed` or `verified` successor causes the predecessor to appear as `superseded`. Archiving an accepted successor preserves this relationship. Snapshots preserve earlier byte content and metadata.

Duplicate detection uses the memory type, case-folded Unicode-normalized title, and whitespace-normalized content within a project. Similar paraphrases and collisions of factual meaning need human review.
