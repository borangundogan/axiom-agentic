# Permission design for a future AXIOM MCP adapter

A transport credential identifies a caller. AXIOM still has to decide which project, source, operation, and destination that caller may use on each request. The current CLI assumes access by a trusted local operator. Treating every CLI command as a tool would give an agent the operator's privileges.

| Capability | Intended operation | Enforcement boundary |
| --- | --- | --- |
| Read | Return bounded active-memory context and selected legacy excerpts | Bind the project and source policy to the caller. Resolve vault, manifests, glossary, and maximum budget on the server. Legacy reads need their approved revision. An audience grant is a separate check before content reaches a hosted client. |
| Draft-write | Stage a proposed memory update or handoff for review | Write only to that project's inbox. Validate schema, size, provenance, and an idempotency key. Return a draft ID and status. Retrieval stays limited to active records, and draft-write cannot promote, supersede, approve, or change existing sources. |
| Owner approval | Review, accept, or reject an exact draft revision | Use a separate authenticated owner interface outside the model's tool set. Bind the decision to project, draft ID, displayed revision, digest, and reviewer. Reject changed or replayed approvals. Accepting a successor re-evaluates its state and relationship at commit time. |

```mermaid
flowchart LR
    Client["Agent client"] --> Policy["Verify caller, project, operation and destination"]
    Policy --> Read["Read scoped active evidence"]
    Policy --> Draft["Stage immutable proposal"]
    Draft --> Inbox["Project inbox"]
    Owner["Authenticated owner"] --> Review["Review exact revision and digest"]
    Inbox --> Review
    Review --> Active["Commit accepted record"]
    Active --> Read
```

## Boundary checks before implementation

- Define a deny-by-default tool allowlist. Tool names, descriptions, annotations, and the model's supplied project are inputs. Enforce real permissions independently of those inputs and keep an audit record of scope, opaque operation ID, outcome, and reason.
- Keep project and destination grants separate. Check them again when reading, when serving a result, and when accepting approval. Use pinned legacy manifests and bounded quoted excerpts. Never let a model specify arbitrary filesystem paths or write configuration.
- Give the future read service read-only access to canonical memory and to approved legacy sources. Use a private, isolated cache or scratch directory for derived data. Today's CLI context command can write its lock and managed SQLite cache, so its I/O behavior needs review before exposing it as a restricted read service.
- Stage drafts under a narrowly privileged writer identity. Keep owner approval and any write access to active records under a separate credential or process. Verify atomicity across revision checks and record promotion, including concurrent edits and interrupted writes.
- On HTTP, verify token audience, expiry, issuer, and required scope. Avoid token passthrough. For local process transport, isolate credentials and storage using the OS. Clients with access to local-only material must keep it local.
- Test cross-project reads, hosted-audience denial, a draft writer trying to approve, a stale or replayed revision approval, revocation between requests, and unexpected instructions in retrieved text. Keep note bodies and prompts out of tool logs and traces.

This milestone specifies the boundaries and the tests a future implementation should meet. [MCP authorization specification](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [MCP tools specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
