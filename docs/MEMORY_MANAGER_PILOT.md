# Owner-controlled memory pilot

The initial real pilot is one low-risk AXIOM development reference in an isolated AXIOM project. Keep the route review-only for the first batch and choose one private local markdown reference or source locator you have already approved. Phase 1–5 retrieval, other agent configurations, and the original Obsidian vault are independent of this pilot. Real-data settings are still disabled.

The v0.6.1 walkthrough completed these steps on one revision-pinned public development reference and disabled intake afterward. [Measured results and next proposals](MEMORY_PILOT_REVIEW.md)

## Set up the disposable synthetic demo

```sh
uv sync --locked --extra mcp --extra semantic
.venv/bin/python benchmarks/codex_event_demo.py .local/codex-event-demo
```

The demo requires the local Codex CLI, a fresh destination, and an available loopback port. It creates a disposable policy, workspace, vault, and native hook. It vets the hook sources, disables configured MCP servers, apps, plugins and model memories for that process, and uses the CLI's explicit hook-trust override solely for this vetted test. The loopback fixture returns scripted text. Two successful synthetic turns demonstrate that the unmarked prompt creates no event and the marked prompt yields a local active record. The demo retains the original event, plan, receipt, Markdown, and local CLI transcript under the destination.

## Enable a real route after owner approval

1. Select the isolated AXIOM config and record the `vault_id`. Create a local policy JSON outside Git, with file mode 0600. Start with `axiom-events --config "$AXIOM_CONFIG" policy-template`. Select one route, set its project slug to the approved pilot project, and set its `enabled` to true, its `scope` to `real`, and the root `real_data_enabled` to true. Start with `automatic: []`. Set `origins` to one approved source. The policy checks the vault ID and pins the destination on intake.
2. Prefer `owner-selection` for the first private excerpt. Intake through the local `enqueue` command and a file you select. A Codex hook requires `origins: ["codex-prompt"]` and an already approved Codex prompt. Prompt content still goes through that Codex session's configured model provider. Keep private vault text out of hosted prompts.
3. If you want native intake, generate a reviewed hook entry with the command below. Merge only that entry into the explicitly selected project's existing `.codex/hooks.json`. Use Codex `/hooks` to review and trust the exact command, then use a new session in that working directory. Preserve other hooks in the file. The handler ignores ordinary prompts and inputs from other working directories. [Official Codex hook configuration](https://learn.chatgpt.com/docs/hooks)
4. Inspect the first receipt and draft using the commands below. Check its exact source, timestamp, full scoped text, conflicts, and digest. Use the existing owner review command to activate or reject it. For subsequent low-risk automatic activation, set `automatic` to `["reference"]` or `["procedure"]` as approved, set `automatic_topics` to the exact approved topic titles without their category prefix, and start with `daily_auto_limit: 1`. Record explicit consent for this profile. Start with deterministic triage and review uncertain inputs.

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" \
  hook-config --route axiom --cwd "$PWD" --scope real

axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" status
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" inspect "$EVENT_ID"
axiom --config "$AXIOM_CONFIG" get --project "$AXIOM_PROJECT" "$RECORD_ID" --with-sha256
axiom --config "$AXIOM_CONFIG" review --project "$AXIOM_PROJECT" "$RECORD_ID" \
  --revision "$DRAFT_REVISION" --sha256 "$DRAFT_SHA256" --approve --reviewer owner
```

The marker is exactly `AXIOM SAVE Reference: Approved topic` on the first line, followed by the selected excerpt on a new line. `inspect` shows the original event, its source locator, source and receipt times, hash, and publication receipt. For a successor choose `--verification confirmed` or `verified` only after verifying the supporting evidence. Review activation and hosted disclosure are separate owner operations. Keep receipts, raw event content and policies outside Git.

For `owner-selection`, create a mode-0600 JSON file outside Git with the fields below. The example uses placeholder text. Use a fresh UUID for each new selection, preserve it when retrying, and use the exact source timestamp when available. Choose a locator you can reopen locally and include a section or line range when available.

```json
{
  "id": "ebb2c6e7-08ae-47e1-a17e-eae7e5f91a4c",
  "route": "axiom",
  "origin": "owner-selection",
  "scope": "real",
  "locator": "local:approved-development-note.md#Pilot-boundary",
  "source_at": null,
  "title": "Reference: Pilot boundary",
  "content": "Replace with the exact owner-selected excerpt."
}
```

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" enqueue "$EVENT_FILE"
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" process --id "$EVENT_ID"
```

Copy the `event_id` returned by `enqueue` into `EVENT_ID`. The process receipt gives the `record_id` used for `get` and `review`. Open the source identified by `locator` locally and compare it with the event before approving.

## Pause and recover

```sh
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" pause
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" resume
axiom-events --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" process --limit 20
```

`pause` takes the journal lock and prevents new intake and processing once it returns. Disable the route and set `real_data_enabled` false for revocation. Remove the AXIOM hook entry or disable it from `/hooks` to stop new invocations. Use `resume` only after reviewing the active policy. A revoked queued event remains inspectable and receives a review receipt without a new draft. Use `process --id "$EVENT_ID"` to resume a specific retained event. The next invocation can replay an incomplete plan against the same canonical record. Archive any existing records that should leave active memory separately. Previously granted hosted pins remain governed by their recipient-specific policy.

## Cross-agent boundaries

| Surface | Intake path | Validation |
| --- | --- | --- |
| Codex CLI | Native local `UserPromptSubmit` receives the current prompt. AXIOM accepts an explicitly marked excerpt under the bound project, source and scope. The handler uses session and turn IDs and leaves the transcript path unopened. | Tested on Codex CLI 0.163.0 with a scripted loopback provider. A compatible app-server client could implement a separate event adapter after approval. [Hooks](https://learn.chatgpt.com/docs/hooks) · [App Server](https://learn.chatgpt.com/docs/app-server) |
| ChatGPT Web | Existing private MCP plugin can submit a selected agent-triggered proposal. Manual import supports owner-selected excerpts through the earlier bridge. | Prior native MCP milestone verified individual calls. A tool call does not provide ambient chat events or a general conversation-history feed. [Custom MCP server](https://developers.openai.com/api/docs/guides/custom-mcp-server) · [AXIOM bridge](CHATGPT_BRIDGE.md) |
| Claude Code | Official local lifecycle hooks include `UserPromptSubmit` and `PostToolUse`. Existing AXIOM MCP proposals are agent-triggered. | Official documentation reviewed. No Claude run, hook install, or new capture was performed. [Claude Code hooks](https://code.claude.com/docs/en/hooks) |

The worker maintains no chat transcript, remote watcher, or background polling loop. A repeatable source event plus a durable queue provides recovery across process restarts. A local operator command or explicitly configured hook starts each processing pass.
