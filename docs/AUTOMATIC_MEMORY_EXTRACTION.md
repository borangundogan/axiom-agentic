# Automatic memory extraction

## Project-local Stop capture

The opt-in adapter reads the latest assistant message in one Codex `Stop` envelope. It binds capture to an explicit project working directory, vault, route, and scope. It skips unrelated events, continued stops, oversized messages, quoted examples, fenced blocks, and interrupted reports. It does not open the transcript path. Each proposal preserves an exact prose block, Unicode code-point offsets, a message SHA-256, session and turn IDs, and the journal receipt time. The documented native payload has no message timestamp. The source time stays unset. [Codex hook payload](https://learn.chatgpt.com/docs/hooks#stop)

The rules look for durable decisions, evidence-bearing findings, completed work, durable references, and handoffs. A claimed test result or commit is evidence for prioritizing review. The owner's independent check is what establishes verification. The Memory Manager uses the source event ID to create a stable draft, records duplicate and conflict signals, and deduplicates replay. Stop proposals remain review-only even where the route permits automatic storage from another source. Hosted disclosure requires its existing separate authorization. [Event journal design](MEMORY_MANAGER_DESIGN.md)

## Run the synthetic pilot

```sh
.venv/bin/python benchmarks/codex_event_demo.py --automatic .local/codex-stop-pilot
```

The script uses two actual Codex CLI turns on a disposable project and a loopback response fixture. The ordinary task creates a decision draft and a completed-work draft. A routine acknowledgement creates nothing. Neither prompt uses an `AXIOM SAVE` marker. The pilot leaves both drafts unverified and no records active. The temporary trust override is limited to the fixture after the harness checks other hook locations. Real-data capture stays disabled.

For a future separately approved project, initialize or select an isolated AXIOM config and start from `axiom-events --config "$AXIOM_CONFIG" policy-template`. In an owner-only policy file, set the selected route's `project`, `domain`, `enabled`, `origins: ["codex-stop"]`, and `stop_workspace` to the canonical absolute path of the approved project. Keep `automatic: []`. Use the default `scope: "synthetic"` and leave `real_data_enabled: false` for rehearsal. Use real scope and the real-data switch only after explicit approval.

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" \
  hook-config --event stop --route axiom --cwd "$PWD" --scope synthetic
```

Review the generated entry and merge only it into the target project's `.codex/hooks.json`. Review and trust that entry with Codex `/hooks`. Avoid other Stop hooks that can restart the turn during the trial. To disable intake, run `axiom-events ... pause` with the same config and policy, disable the route, and remove or disable that project hook. A revoked queued event cannot create a new draft. Existing drafts remain available to the owner for review or rejection.

## Review a group

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" review-list --project "$AXIOM_PROJECT"
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" review-show --project "$AXIOM_PROJECT" "$RECORD_ID"
```

Pending drafts group by a related record, originating turn, or normalized topic. The detail view shows the exact draft revision and digest, copied source passage and offsets, whether the draft still matches intake, proposed links and triage reasons, and canonical revision history. Reopen any trusted source cited in the passage independently. Ignored duplicates have no pending draft. Their receipt and matching record ID remain accessible with `inspect <event-id>`.

For a batch, copy the vault ID, project, and the reviewed `id`, `revision`, and `sha256` for each selected draft into a private JSON file. Set `action` individually to `approve` or `reject`. A verified or confirmed label requires checking the evidence and setting `verification` explicitly. This example shows the decision file shape.

```json
{
  "vault_id": "11111111-1111-4111-8111-111111111111",
  "project": "axiom-review",
  "decisions": [{"id": "22222222-2222-4222-8222-222222222222", "revision": 1,
                 "sha256": "0000000000000000000000000000000000000000000000000000000000000000", "action": "approve"}]
}
```

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" \
  review-batch --project "$AXIOM_PROJECT" "$DECISION_FILE" --reviewer owner
```

The batch validates every entry and checks interacting supersessions under the writer lock before it starts writing Markdown. Each record update is atomic. If the machine stops during the writes, list pending drafts again and rebuild the batch for remaining entries. Inspect completed revisions before deciding whether any further action is needed. The batch interface runs locally and is absent from hosted MCP tools.

## Inventory ignored events

Set an explicit `ignored_retention_days` in the matching route. It defaults to disabled. The inventory includes at most 1,000 expired events that have an ignore receipt, no draft bundle, and no canonical record pointing to the event.

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" \
  retention --project "$AXIOM_PROJECT" > "$PRIVATE_INVENTORY"
```

The inventory contains only the vault, project, event IDs, and digests. Save it with owner-only permissions and review it first. To apply only that exact inventory, pass `--apply "$PRIVATE_INVENTORY"` with the same command. AXIOM rechecks policy, scope, age and live dependencies before writing. It atomically replaces each eligible envelope with a tombstone in the same journal location, retaining the event ID, project and digest. An interrupted application can be retried with the same inventory. Receipt and deduplication semantics remain intact. Linked and unresolved events retain their original evidence. Tombstones and original backups are local sensitive artifacts and may still reveal information through digest comparison or copies.

## Frozen evaluation

The holdout contains 40 natural synthetic assistant completions with 27 labeled passages. Labels use the scenario facts and exact span rubric, separate from the extraction code. The fixture was frozen before either arm ran. The same agent authored the synthetic cases and implemented the extractor. The labels have no independent human audit. One Turkish and one German case test the limits of the English rules. [Labeled fixture](../benchmarks/memory_extraction_holdout.json)

| Measure | v0.6.1 cue rule | v0.6.2 context-aware rules |
| --- | ---: | ---: |
| Exact passage precision | 33.3% | 95.5% |
| Exact passage recall | 18.5% | 77.8% |
| Category accuracy on exact matches | 5/5 | 21/21 |
| Incorrect completion or finding selections | 7 | 1 |
| Drafts to consider / irrelevant drafts | 15 / 10 | 22 / 1 |
| Extraction p50 / p95 | 0.75 / 2.22 µs | 21.90 / 55.08 µs |
| Extraction CPU across 40 cases | 0.044 ms | 1.033 ms |
| Peak process RSS | 35.0 MiB | 33.9 MiB |
| Model calls / tokens | 0 / 0 | 0 / 0 |

The contextual rules missed six passages, including two non-English cases, a terse completed action without evidence cues, an indirect reference, an implied handoff, and a decision next to pending work. They selected one hedged completion backed by a test from a different configuration. Keep review-only operation. Extra model classification has no measured advantage here. Total review candidates increased as recall improved, while irrelevant review candidates fell by nine. Reviewer deliberation time was not measured.

On the separate five-event duplicate trial, one exact repeat was ignored, a near-repeat was grouped for review, and a distant paraphrase was missed. Duplicate precision was 100% and recall 66.7% across three labeled duplicate opportunities. Queue time was 3.1–8.1 ms per event. In a separate native fixture, two drafts were grouped and inspected in two previews, then a single batch applied two simulated decisions. Batch wall time was about 130 ms with 126 ms child CPU and 34.4 MiB peak child RSS across the operator commands. Fresh retrieval recovered the approved note, and the rejected note stayed archived. Models were never called.

```sh
.venv/bin/python benchmarks/memory_extraction_run.py baseline
.venv/bin/python benchmarks/memory_extraction_run.py improved
.venv/bin/python benchmarks/memory_extraction_run.py duplicates
```
