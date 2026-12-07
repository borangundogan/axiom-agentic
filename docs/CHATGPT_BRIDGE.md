# Temporary provider-independent bridge

Ask a chat agent to return a versioned JSON session when a conversation produces durable knowledge. The format is provider-independent and supports multiple memory items in one session. See the [synthetic example](../benchmarks/session.example.json).

Give the agent the project slug, a new UUID for `session_id`, and its label as `originating_agent`. Ask it to summarize results concisely and store each distinct decision, hypothesis, workflow, or open question as an item with `title`, `content`, `memory_type`, and `domain`. Optional fields include `tags`, `source_references`, `related_memory_ids`, and `supersedes`. The item may use `unverified`, `hypothesis`, or `suggestion` as its verification state. Carry source references forward, state unresolved questions, and omit private material outside the authorized project.

1. Save the JSON in a private local file.
2. Run `axiom import session.json --project <slug>`.
3. Inspect drafts using `axiom review --project <slug>` and `axiom get <id> --project <slug>`.
4. Run `axiom review <id> --project <slug> --approve --revision <n>` or select `--reject`. Add `--verification confirmed` or `--verification verified` when the supporting review justifies it.
5. For the reverse direction, run `axiom context --project <slug> --task "<keywords>"` and review the resulting Markdown before copying it into a chat.

An identical re-import of the same bundle returns the existing records. A changed bundle needs a new session UUID. New knowledge should cite the previous memory ID if it revises a decision. A JSON project export is a snapshot for inspection and backup workflows. The session importer accepts the session-update shape shown in the example. The canonical files and revision snapshots remain the complete backup.

This manual bridge tests selectivity and review with minimal vendor coupling. Later work can explore consent-based selective capture, synchronization, and context injection.
