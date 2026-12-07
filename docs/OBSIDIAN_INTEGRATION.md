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

## v0.2.0 local legacy context

Legacy retrieval is opt-in on each context command. Keep the allowlist outside the vault and Git, for example in the ignored `.local/` directory. Take the manifest's `vault_id` from `axiom status`. Before pinning a source, the owner reviews the exact Markdown file and section, then records the SHA-256 of the entire file. A renamed file, modified bytes, or ambiguous heading requires another review. The command stops before returning a context package when it cannot read or verify a selected source.

```json
{
  "schema_version": 1,
  "vault_id": "<vault UUID>",
  "project": "research",
  "notes": [
    {
      "path": "Reviews/Example.md",
      "heading": "Experiment notes",
      "sha256": "<64 lowercase hexadecimal characters>",
      "allow_hosted": false
    }
  ]
}
```

```bash
axiom context --project research --task "explainable AI" --legacy-manifest .local/legacy.json
```

Each entry approves one relative Markdown path. Omitting `heading` approves its body. A heading restriction uses the exact ATX heading text, includes its subsections, and excludes its siblings and YAML frontmatter. AXIOM reads the complete file into memory to verify the digest, then searches only the permitted ranges. It reads no attachments, transclusions, neighboring files, backlinks, or directory contents. Descriptor-relative opens prevent symlink traversal through file and folder components. Inputs are capped at 16 notes and 128 KiB per note. The ephemeral SQLite table lives in memory. Reported paths, line ranges, headings, and digests identify the evidence.

An ordinary call produces **local-only context**. Use `--legacy-audience hosted` when preparing a context for hosted use. That mode only opens entries explicitly marked `"allow_hosted": true`. AXIOM writes the result to stdout. The caller must enforce the destination and safeguard the output and any copies. The flag does not authorize or send a network request. Managed records have their own sharing boundary.

Managed results keep their existing active-lifecycle, type, and domain filters. Legacy notes use the approved project and selected sections. AXIOM puts managed results first and fits both sources under one byte-based token estimate. An optional `--glossary .local/glossary.json` supplies a project-scoped JSON object with `schema_version`, `project`, and `entries`. Each entry has a `phrase` and an `alternatives` list. Expansion adds search terms without changing the saved evidence. The [release evaluation](LEGACY_EVALUATION.md) shows where this helps and where it fails.
