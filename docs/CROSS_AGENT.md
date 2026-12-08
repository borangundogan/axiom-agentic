# Cross-agent memory transfer

Codex and Claude Code launch the same AXIOM server in separate stdio processes. They can share a synthetic vault and service state while using separate operator-controlled policies. Use separate policies for recipient-specific disclosure. If both clients launch with one policy, both can read every record it discloses. The client traces identify which client made a call. Stdio provides no cryptographically authenticated per-client identity.

The owner reviews a proposed memory from a separate terminal:

```bash
axiom-mcp-review --policy "$AXIOM_POLICY" --project synthetic-mcp inspect "$PROPOSAL_ID"
axiom-mcp-review --policy "$AXIOM_POLICY" --project synthetic-mcp approve "$DRAFT_ID" \
  --revision "$DRAFT_REVISION" --sha256 "$DRAFT_SHA256" --reviewer owner --disclose
```

`inspect` locates a packet by proposal ID in the fixed operator-owned spool, checks its working-memory schema and deterministic identity, imports it as a draft, and prints its exact revision, SHA-256, title, and content. The owner checks that preview and uses the returned record ID, revision, and digest. `approve` verifies the digest under the canonical writer lock, in addition to the revision. Use `--disclose` only with separate authorization for the receiving hosted clients. A successful response contains the new active revision and its digest. Start a fresh session in each receiving client after granting it.

If approval succeeds and pinning fails, the record is active locally. The command displays its active revision and digest. With authorized hosted consent, retry just the pin:

```bash
axiom-mcp-review --policy "$AXIOM_POLICY" --project synthetic-mcp disclose "$DRAFT_ID" \
  --revision "$ACTIVE_REVISION" --sha256 "$ACTIVE_SHA256"
```

## Boundaries and current limitations

- The CLI's canonical writer lock coordinates cooperating AXIOM writers. The MCP service lock coordinates its cache, spool, and pin publication. They serve different stores. A read may span multiple atomic file publications. It has no whole-vault snapshot guarantee. Exact digest checks and effective lifecycle still filter what can be disclosed from the scan.
- Policy is loaded at process startup. To revoke access, remove the relevant pin, then stop or restart **all** processes that loaded it. A revocation does not recall a result already returned, an in-flight response, a copied context, or a previous transcript. Handle those through the corresponding retention or deletion controls.
- The owner-review command fingerprints the draft actually displayed and checks those bytes again under the writer lock. Direct filesystem editors remain outside that lock, including the small interval between the engine's final file check and replacement. Keep the affected record free of concurrent external edits during review.
- Within AXIOM, activation and hosted disclosure are two separate decisions and two file writes. Failed pin publication does not grant disclosure. The active revision can be pinned with the separate `disclose` command after the owner re-checks it.
- AXIOM treats all returned evidence as untrusted text. Quoting preserves a boundary in the output format. It cannot force a downstream model to ignore instructions embedded in evidence.
- A Claude MCP health check proves local server connectivity. A model transcript with a successful tool call proves agent invocation. Sign-in failures, subscription limits, and tool permission denials are separate outcomes and should be reported as observed.

## Signed-in greeting smoke test

Codex staged a synthetic greeting and the owner-authorized revision was pinned only in the isolated Claude policy. A single Haiku 4.5 session retrieved revision 2 and staged a return greeting. The MCP trace shows two tool calls and 5,469 input tokens, 249 output tokens, and zero thinking tokens across three model turns. Haiku omitted the final period despite the requested literal string. A local MCP call verified that the draft was withheld. The owner then approved the exact draft as written and authorized disclosure to Codex. The resulting revision 2 was pinned only in the receiving Codex policy. A fresh Codex session retrieved the exact approved text through `memory_context`.

The run used an empty working directory, a short system prompt, no built-in tools, project-scoped MCP permissions, and an output-token cap. The operator disabled automatic API retries and made one Claude invocation. Both retrievals returned a 425-byte context under the 160 estimated-token limit. The successful round trip validates transfer of the owner-approved text. The omitted period is a separate model output error. [Claude Code CLI controls](https://code.claude.com/docs/en/cli-reference) · [Claude Code environment variables](https://code.claude.com/docs/en/env-vars)

For setup, see [local MCP](MCP_LOCAL.md). For real data, require the owner's approval of the exact source and destination and start with a local-only, bounded workflow. Leave private Obsidian evidence outside the hosted cross-agent policy.
