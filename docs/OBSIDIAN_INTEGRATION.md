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
