# Cross-agent memory transfer

Use one synthetic AXIOM policy with the local Codex and Claude Code clients. The clients launch separate stdio processes that share the same configured vault, policy, and private service state. Sharing a policy means both registered clients can read any record that policy explicitly discloses. The client names in test traces establish which client made a call. Stdio provides no cryptographically authenticated per-client identity.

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

For setup, see [local MCP](MCP_LOCAL.md). For real data, require the owner's approval of the exact source and destination and start with a local-only, bounded workflow. Leave private Obsidian evidence outside the hosted cross-agent policy.
