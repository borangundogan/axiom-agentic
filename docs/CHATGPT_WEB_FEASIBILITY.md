# ChatGPT Web integration feasibility

## Start with an owner-reviewed manual bridge

The current AXIOM adapter is a local stdio subprocess for Codex and Claude Code. ChatGPT Web consumes remote tools through configured apps or plugins. Use the existing manual context and session exchange for now. Generate a bounded local packet, review exactly what is safe to disclose for the target conversation, and paste only the reviewed excerpt. Bring responses back as validated drafts and keep activation on the owner CLI. [ChatGPT and Codex MCP connections](https://developers.openai.com/codex/mcp) · [Local session bridge](CHATGPT_BRIDGE.md)

```mermaid
flowchart LR
    Memory["Local AXIOM memory"] --> Packet["Bounded export"]
    Packet --> Owner["Owner reviews disclosure"]
    Owner --> Web["ChatGPT Web conversation"]
    Web --> Session["Reviewable session draft"]
    Session --> Inbox["AXIOM inbox"]
    Inbox --> Review["Owner CLI approval"]
    Review --> Memory
```

## Evaluate a private connection later

OpenAI documents a workspace-scoped Secure MCP Tunnel. A local tunnel client can reach a stdio or HTTP server and forwards responses to OpenAI over an outbound connection. A public HTTPS endpoint is a different deployment option. Treat either path as hosted disclosure. Confirm that the target workspace permits custom MCP and can associate the right tunnel identity. Browser reachability or network privacy does not establish approval to send particular records. [Connect and test a web integration](https://developers.openai.com/apps-sdk/deploy/connect-chatgpt) · [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)

If approved later, start with a separate synthetic tenant and a read-only tool inventory. Bind its allowlist and budget cap at AXIOM, use a dedicated state directory, and record only request IDs and outcomes in logs. Reject an unapproved project and exercise policy removal, session shutdown, output limits, and expired credentials. Verify the workspace-specific permissions and its retention independently of the connection. Add a proposal capability only after validating identity, review behavior, and authorization on the read path. Owner approval stays on the local operator path.

This milestone is a feasibility plan. Ordinary approved local-only sources stay in the local workflow.
