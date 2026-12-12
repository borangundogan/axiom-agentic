# v0.6.1 real-world memory pilot

The later [v0.6.2 extraction runbook](AUTOMATIC_MEMORY_EXTRACTION.md) documents the implemented Stop adapter, owner batch review, and compactor. The results below describe the v0.6.1 baseline.

## Owner-reviewed reference

The pilot used one public AXIOM design sentence about unverified machine saves and separate hosted disclosure. The source was pinned by repository commit and line. The journal preserved its locator, source and receipt times, and intake digest. A separate local evidence file retained the exact excerpt and SHA-256 of both the excerpt and the original source file. The Markdown record retained the immutable GitHub source link. The pilot used its own vault, state, and explicitly selected project. [Original AXIOM design source](https://github.com/borangundogan/axiom-agentic/blob/07c7a368f8fb2efab34304f973192862d33f5108/docs/MEMORY_MANAGER_DESIGN.md#L34)

The owner made **two decisions**. The first authorized intake of the exact source excerpt. The second authorized activation of the displayed revision 1 by SHA-256. AXIOM classified it as a reference and queued it for review. A fresh CLI process excluded the draft before approval and returned revision 2 afterward. Replaying the same event returned the original receipt and left one canonical record. The hosted retrieval path with empty disclosure scope withheld the note. The owner supplied neither a marker nor a JSON file. The queue is paused and its real route was disabled after the pilot.

| Actual pilot measure | Result |
| --- | ---: |
| Enqueue wall / child CPU | 135.5 / 123.6 ms |
| Process and persist draft wall / child CPU | 122.5 / 118.9 ms |
| Inspect event wall / child CPU | 121.6 / 117.7 ms |
| Preview exact draft wall / child CPU | 144.0 / 124.7 ms |
| Fresh-process retrieval wall, five repeated queries | 119.6–136.1 ms |
| Peak child RSS during retrieval and replay | 34.5 MiB |
| Owner decisions / model calls / model tokens | 2 / 0 / 0 |

The CLI timings include Python startup. The approval receipt was saved, but the timing sample for activation was lost when the first evaluation stopped on an unexpected false positive. Reviewer deliberation time was not measured. The fixed, single-note retrieval check returned exact evidence on two of three relevant questions and one of two unrelated questions. An exact query and a wording-overlap question succeeded. A paraphrase using “remote access” missed the note. The unrelated question “temperature of the Sun” retrieved it through a shared common word. A disjoint astronomy query returned no result. This is a retrieval check with hand-labeled questions, with no downstream answer generation or broad quality claims. The existing BM25 behavior stayed as the baseline.

## Review-only stress cases and local extraction

`benchmarks/memory_pilot_run.py` runs eight pre-labeled events in a disposable vault. Exact duplicate, conflict, older same-topic evidence, outdated standalone evidence, and a successor were recognized. A true paraphrase with a different title was sent to generic review without a relationship suggestion, giving seven of eight expected dispositions. The test held the incumbent active until a simulated owner confirmed the successor, then verified only the successor was active and in context. A conflict draft can suggest a successor when newer evidence is present. The owner still verifies it before supersession. No candidate from this trial entered the real pilot.

The same runner tests a small model-free heuristic on 12 prose blocks. Whole-block selection preserves nearby qualifications and source wording. It selected five of six important blocks and three irrelevant blocks, for **62.5% precision and 83.3% recall**. It missed a durable completion without a cue. It also selected hypothetical completion, pending tests, and an unapproved illustrative decision. This ruleset is useful as a cheap shortlist for a reviewer. It cannot certify work or owner intent. The fixtures are small and author-labeled.

```sh
.venv/bin/python benchmarks/memory_pilot_run.py
.venv/bin/python benchmarks/codex_event_demo.py --probe-stop .local/codex-stop-check
```

The Stop probe ran two actual Codex CLI 0.163.0 turns on a disposable project and loopback fixture. Both Stop invocations supplied session and turn IDs and the expected final assistant text. The probe saved booleans about field availability, opened zero transcripts, and queued zero assistant messages. The original marked-input hook remained the only source of the synthetic memory in that run.

## Moving beyond marked prompts

| Surface | Available capability | Proposed narrow use |
| --- | --- | --- |
| Codex local hooks | `UserPromptSubmit` can select an explicit excerpt. `Stop` can receive the latest assistant message and turn ID. `SessionEnd` is advisory at actual session end and may run much later than a task completes. `PostToolUse` covers particular tools. | Start with a trusted project-local `Stop` rule in a separately approved trial. Use its bounded final message, ignore continuation and interruption, and queue only candidates that warrant review. Reserve `SessionEnd` for a short flush or audit. [Codex hooks](https://learn.chatgpt.com/docs/hooks) |
| Codex App Server | A connected client receives item completions and final turn status through the documented protocol. These belong to the threads the client drives or subscribes to. A completed turn confirms the protocol lifecycle and can still contain unsupported claims. | Consider a dedicated opt-in client only when integration needs structured status and artifacts. Require the correct thread/turn and completed status, then verify recorded work against approved test output or a commit. [App Server](https://learn.chatgpt.com/docs/app-server) |
| ChatGPT Web | A custom MCP tool can receive an agent-triggered, scoped draft proposal, subject to app and workspace permissions. | Continue the existing proposal path for chat-selected knowledge. This supplies individual tool inputs. Ambient conversation lifecycle capture has not been demonstrated. [Custom MCP server](https://developers.openai.com/api/docs/guides/custom-mcp-server) |
| Claude Code | The documented local hooks include `Stop`, `StopFailure`, `TaskCompleted`, and `SessionEnd`. | Consider a project-local analogue later, with event schema verification and review-only intake. No hook was installed or invoked for this milestone. [Claude Code hooks](https://code.claude.com/docs/en/hooks) |

An initial extractor would discard routine text locally, nominate exact paragraphs for decisions, completed work and durable references, and bind each to project, session, turn, source digest, and offsets. Preserve numbers, negation, dates and qualifications in the selected span. Check references against the approved scope and leave unsupported completion claims unverified. Run lexical duplicate checks first, with optional existing E5 only for a small approved shortlist. Require a human decision for each proposed revision. No continuous model calls are needed. A broader local classifier would need labeled natural text, a privacy and latency review, and demonstrable gains over the simpler rules. The production hook installation and capture policy remain unchanged in v0.6.1.

## Ignored-event retention

The trial verified that both ignored events still retain their original payload. In v0.6.0 the receipt marks work complete, while the original envelope provides event identity and replay checks. Manual removal of just the JSON envelope could discard the stable replay binding and leave incompatible receipt state.

The proposed compactor would act under the queue lock on a completed `ignore` receipt with no plan bundle, record, or dependent reference. It would start with an owner-reviewed inventory and policy-defined retention period, then durably replace the input envelope with a minimal tombstone before removing content. That tombstone must retain the event ID, project, digest and disposition, and distinguish same-payload replay from altered reuse. Digest values can reveal guessable text through comparison. Keep them operator-only and consider a keyed digest for private content. Pending, reviewed and canonical-linked entries retain provenance until an explicit policy covers them. The next implementation should test interruption between writes and removal, repeat delivery, changed-payload reuse, referenced-entry protection, and backup retention. Disk deletion alone provides no assurance about synced copies or backups. This milestone removed no payloads.
