# Obsidian integration

**Decision.** Reuse the owner's central index and existing topic notes for human navigation. Add a small AXIOM namespace only after production activation has been approved. Treat existing notes as read-only throughout Phase 1.

## Connection to the existing vault

- Create only `AXIOM/Start Here.md` and AXIOM-owned folders on demand. The landing note links to the existing index using its exact vault-relative path. Obsidian can show that relationship as a backlink on the index and continue presenting its existing connections. [Obsidian internal links](https://obsidian.md/help/links) · [Obsidian backlinks](https://obsidian.md/help/plugins/backlinks)
- Direct people to familiar area notes through the existing index. In AXIOM memory, cite selected notes by vault-relative path and optional fragment as provenance. Navigation checks whether the index file exists without opening its body. The engine retrieves only AXIOM-managed Markdown, so following a reference to legacy knowledge remains a deliberate action.
- Keep AXIOM memories, decision records, review inbox items, handoffs, and revisions under the managed namespace. Projects and domains belong in metadata. Record experiment observations as tagged memories or decisions. Keep synthetic benchmark fixtures in the implementation repository and keep the rebuildable SQLite index and machine configuration outside the vault.
- Use the documented configuration in a disposable vault first. In production, verify the existing index target, confirm the prospective AXIOM namespace is free, run initialization with a local config, and open the landing note in Obsidian to confirm the outgoing link and backlink. Check existing note paths and bytes before and after the pilot when the scope permits. Production activation and any future changes to existing notes require approval.

## Advantages and trade-offs

| Approach | Benefits | Costs |
| --- | --- | --- |
| Reuse index and cite notes on demand (selected) | Retains the owner's taxonomy and backlinks, avoids duplicated knowledge, and keeps private legacy text outside retrieval caches | Requires a person to follow a reference. Manually entered path references may go stale after a rename. |
| Mirror subjects into an AXIOM hierarchy | Makes repository-defined paths predictable | Creates a second taxonomy and requires decisions about synchronization and which copy is authoritative. |
| Index legacy note bodies or backlinks | Could improve automatic discovery across both knowledge systems | Expands the privacy and cache boundary. Link resolution, renamed paths, plugin-generated links, and project assignment need deliberate design. |

A small future pilot can measure broken references, duplicate notes created, time to reach the original source, and retrieval coverage for a handful of approved questions. Compare the chosen design with a separately approved allowlist of notes before considering automatic retrieval from the vault.

## Phase 1.5 proposal for read-only legacy content

Start with an explicit one-shot read command operating on a local manifest outside Git and outside the vault. Each entry binds a selected vault identity, project, exact vault-relative Markdown path, permitted section when appropriate, and permission to use the excerpt in local context. An owner supplies or approves these entries. An index link, backlink, tag, transclusion, or parent folder cannot grant access. Keep lookup explicit per task. Begin with a few approved files per project.

1. Open from a trusted vault directory descriptor. Use descriptor-relative opens and reject symlinks for every component, paths outside the allowlist, non-regular files, and oversized input. Apply OS-level read-only access where available. Treat everything read as untrusted Markdown. Process plain note text only, with bounded bytes and an agreed section selector.
2. Start with on-demand lexical matching over that small allowlist. Evaluate an in-memory FTS5 table if ranking across the approved files is needed. Keep note text, index contents, and snippets ephemeral, and avoid automatic note copies, review-inbox imports, logs, attachments, and external requests. Only AXIOM-managed proposals use its existing persistence path.
3. Return a bounded, quoted excerpt with the approved display path, heading or line range, and digest of the bytes read. Use the digest to flag changes and re-check the relevant excerpt after it changes. Require explicit review before including legacy text in a hosted-agent context or promoting it to AXIOM memory.
4. Test refusals for unapproved paths, symlink replacements, duplicate note names, changed content, malformed headings, and prompt-like text. Assert that vault hashes and the on-disk AXIOM index remain unchanged. Observe what a renamed note does, then have the owner update the local manifest if needed.

A direct path-and-section read is the simplest first test. An ephemeral text index adds ranking at the cost of reading every approved note in that invocation. A persistent index or vault-wide graph would enlarge the exposure and revocation boundary. Keep both out of the initial pilot. The live vault still uses path references. The safe-content adapter is a proposal, and its mount and descriptor behavior require implementation and validation before private use.
