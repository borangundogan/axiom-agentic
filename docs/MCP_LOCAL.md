# AXIOM over local MCP

MCP separates the client that connects to tools from the server that controls data and operations. Codex or Claude Code launches AXIOM as a subprocess. The Python SDK carries newline-delimited JSON-RPC on stdin and stdout. Discovery returns JSON Schemas for tools, and invocation returns a structured result or an error. The server owns every permission decision. [MCP stdio specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio) · [Official Python SDK](https://py.sdk.modelcontextprotocol.io/v2/)

## Install and configure a synthetic demo

Run `uv sync --locked --extra mcp --python 3.12`. Create a disposable AXIOM vault and a synthetic record with the existing CLI. Keep the operator policy and its state outside tracked paths and use absolute, resolved paths. `axiom status` reports the vault ID. For each intended disclosure, review the entire managed record including its source references, then use `shasum -a 256` on those exact Markdown bytes. Put the record's ID and digest in the selected project's disclosure map.

```json
{
  "schema_version": 1,
  "config": "/local/demo/axiom-config.json",
  "vault_id": "<vault UUID>",
  "state": "/local/demo/mcp-state",
  "max_budget": 480,
  "limit": 6,
  "projects": {
    "synthetic-mcp": {
      "disclose": {"<record UUID>": "<64 lowercase hex characters>"},
      "max_budget": 350,
      "propose": false
    }
  }
}
```

This JSON is a template. Replace the placeholders and choose a dedicated state directory separate from both the vault and the ordinary CLI state. The MCP process creates owner-only state on first use. Fresh sessions load the policy on startup. Restart sessions after modifying grants.

The top-level `max_budget` governs that agent's server. The optional nested `max_budget` tightens the project within that server. A project can also carry a local ceiling under `project_budget_caps` in the selected AXIOM config. Requests must fit every applicable limit. If the operator configures a local tokenizer, hosted packets satisfy both the exact token count and the original UTF-8 byte estimate. [Retrieval options](RELIABLE_RETRIEVAL.md)

```bash
codex mcp add axiom -- "$PWD/.venv/bin/axiom-mcp" --policy "$AXIOM_POLICY"
codex mcp get axiom

claude mcp add --transport stdio --scope local axiom -- \
  "$PWD/.venv/bin/axiom-mcp" --policy "$AXIOM_POLICY"
claude mcp list
```

Set `AXIOM_POLICY` to the absolute path of the synthetic operator policy. The Claude example uses its local project scope. Use a reviewed fixed executable and policy, and keep both launch settings and content outside tracked configuration. [Codex MCP setup](https://developers.openai.com/codex/mcp) · [Claude Code stdio setup](https://code.claude.com/docs/en/mcp#option-3-add-a-local-stdio-server)

## Tools and approval flow

| Tool | Model-supplied fields | Effect |
| --- | --- | --- |
| `list_projects` | None | Lists slugs explicitly authorized by the operator's policy. |
| `memory_context` | `project`, `query`, optional `budget` | Returns bounded, quoted Markdown for active, exact-revision managed records with a disclosure pin. The policy controls the result limit and maximum budget. |
| `propose_memory` | `project`, `title`, `content` | If the project has draft permission, stages one unverified working-memory packet and returns its stable proposal ID. An identical request returns the same receipt. |

The default profile exposes two read tools. Proposal discovery is added only when at least one project grants proposal access. Each call checks that project's grant. Tool hints describe behavior. The server checks enforce it. The model supplies neither file paths nor a disclosure audience. Hosted clients receive only pinned managed records. Local CLI retrieval remains the path for legacy Obsidian notes.

For an approved project, proposal packets go to `<mcp-state>/proposals/<project>/<proposal-id>.json`. A separate owner terminal imports the packet through the existing CLI and receives a draft ID and revision. The owner inspects this revision, then can approve it:

```bash
axiom --config "$AXIOM_CONFIG" import "$PROPOSAL_PACKET" --project synthetic-mcp
axiom --config "$AXIOM_CONFIG" review "$DRAFT_ID" --project synthetic-mcp \
  --revision 1 --approve --reviewer owner
```

Approval activates the record locally. Hosted use still requires separate consent and a new disclosure pin for the now-active bytes. A new Codex session can then retrieve it. Removing a pin and restarting the server revokes future disclosure. Caches and prior model transcripts have their own retention and cannot be recalled.

## Execution and limitations

`axiom-mcp` loads a fixed vault identity and policy, then registers typed handlers with the official SDK. `memory_context` applies the configured project grant, validates the requested budget, and uses the existing engine to determine active lifecycle. The engine filters exact record digests before indexing, ranks with FTS5, and renders using the same context formatter as the CLI. The service lock and SQLite cache stay outside canonical memory. A proposal uses the existing session schema plus an atomic, no-overwrite write to the external spool.

The adapter and CLI use separate locks. A read observes atomically published files with the existing validity and digest checks. A whole-vault transaction snapshot is outside this milestone. Stdio runs under the host's OS identity, so the launch profile and filesystem permissions are part of the trust boundary. The first demonstration uses a synthetic vault. Prompt-like text can appear in approved evidence and is quoted as untrusted data.

## Shorter owner review in v0.3.1

`axiom-mcp-review inspect` imports a queued proposal by ID and presents the exact draft digest. `approve` checks that digest as well as the revision, and an optional `--disclose` records separately authorized hosted consent. See the [cross-agent walkthrough](CROSS_AGENT.md) for the commands, retries, and revocation boundary.
