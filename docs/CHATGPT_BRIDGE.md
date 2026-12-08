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

## v0.4.1 isolated pilot

Use a private `axiom-real` vault, a ChatGPT intake policy, and a separate Codex receiving policy. Both policies start with empty disclosure maps. The ChatGPT policy sets `propose: true` and `proposal_ids: []`. An empty list hides the proposal tool. A populated list permits only the listed deterministic proposal IDs, which bind the vault, project, title, and exact normalized content. Compute an ID locally with `proposal_session(vault_id, project, title, body).session_id` after validating title and body against the tool schema. Restart the server after changing the list. Existing policies that omit `proposal_ids` retain their existing behavior. Keep the real vault off the synthetic tunnel. A live real ChatGPT intake requires its own authenticated connection and verification of the allowed caller.

For each selected message, the private provenance ledger records its conversation locator, heading or message anchor, source time when visible, UTC capture time, corroborating sources, and the draft ID, revision, and digest. Put an opaque reference in the draft body so a later exact disclosure can omit the private conversation URL. Preserve a plan as a plan. Resolve old release claims against signed-off repository evidence before drafting. Check exact duplicates and compare candidates with current records for paraphrases, changed decisions, and unsupported assertions. Keep unresolved material in draft. Review each exact revision locally before considering a separate destination-specific disclosure.

### Evaluation protocol

Freeze a small question set and expected record IDs before running retrieval. Include a cross-topic question and an out-of-scope question. Compute precision from relevant delivered records divided by delivered records, and recall from relevant delivered records divided by required records. Report the no-result case separately. Score answer correctness against a checklist of source-backed claims and check that unsupported questions get an abstention. Report the returned packet's UTF-8 bytes and AXIOM's token estimate separately from the fresh Codex session's actual token counters. Measure local MCP round-trip latency and hosted answer latency separately. Use only a newly started recipient session with individually authorized active revision digests. Keep the rubric, answers, and usage evidence outside Git.
