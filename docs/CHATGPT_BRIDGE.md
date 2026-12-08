# Owner-triggered conversation transfer

Ask a chat agent to return a versioned JSON session when a conversation produces durable knowledge. The format is provider-independent and supports multiple memory items in one session. See the [synthetic example](../benchmarks/session.example.json).

Give the agent the project slug, a new UUID for `session_id`, and its label as `originating_agent`. Ask it to summarize results concisely and store each distinct decision, hypothesis, workflow, or open question as an item with `title`, `content`, `memory_type`, and `domain`. Optional fields include `tags`, `source_references`, `related_memory_ids`, and `supersedes`. The item may use `unverified`, `hypothesis`, or `suggestion` as its verification state. Carry source references forward, state unresolved questions, and omit private material outside the authorized project.

1. Save the JSON in a private local file.
2. Run `axiom import session.json --project <slug>`.
3. Inspect drafts using `axiom review --project <slug>` and `axiom get <id> --project <slug> --with-sha256`.
4. Run `axiom review <id> --project <slug> --approve --revision <n> --sha256 <digest>` or select `--reject`. Use the revision and digest returned with the preview. Add `--verification confirmed` or `--verification verified` when the supporting review justifies it. Activation does not grant hosted disclosure.
5. For the reverse direction, run `axiom context --project <slug> --task "<keywords>"` and review the resulting Markdown before copying it into a chat.

An identical re-import of the same bundle returns the existing records. A changed bundle needs a new session UUID. New knowledge should cite the previous memory ID if it revises a decision. A JSON project export is a snapshot for inspection and backup workflows. The session importer accepts the session-update shape shown in the example. The canonical files and revision snapshots remain the complete backup.

This manual bridge tests selectivity and review with minimal vendor coupling. Later work can explore consent-based selective capture, synchronization, and context injection.

## Prepare one selected conversation

Start with an owner-chosen conversation and project, and work from selected messages. Exclude credentials, identifiers, private notes, unrelated projects, and full transcripts unless their inclusion was explicitly requested. Do one preview at a time. Store JSON and provenance in a private local folder outside Git. Keep any source links private. A private conversation link can be recorded as provenance without creating a shared link.

| Candidate | Existing AXIOM shape |
| --- | --- |
| Conversation summary | `episodic`, limited to the work and outcome the owner wants to retain |
| Technical decision | `decision`, including rationale, rejected assumptions, and the previous record ID when appropriate |
| Research finding | `semantic`, with citations and the confidence supported by the selected material |
| Project knowledge | `semantic` for a fact or `procedural` for a repeatable workflow |
| Personal note | `working` or `episodic`, routed to the owner's approved local-only project |
| Unresolved question or next action | `working`, labeled `open-question` or `next-action` with any named owner and due date actually stated |

Use the existing `source_references` array for approved URLs or vault-relative note references. Use `fragment` for a message ID, section, or other stable locator when known. In the memory body, record `Source message time: <RFC 3339 timestamp with offset>` and `Captured at: <RFC 3339 timestamp with offset>` when those times are known. Use `unknown` when the source lacks a timestamp. AXIOM's canonical `created_at` records import time. It does not stand in for the time a decision was made. Verify every cited source and timestamp during the preview. [Session schema](MEMORY_SCHEMA.md)

An operator can ask a fresh synthetic chat to produce one `SessionUpdate` item, import it, inspect it by revision and SHA-256, and confirm a draft stays out of normal context. After owner approval, retrieve it in a fresh Codex session through a disclosure pin if MCP is involved. For a manual return, the owner checks the exact excerpt and pastes it into the synthetic chat. This validates the manual exchange path and leaves automatic conversation imports for a later explicitly authorized run.
