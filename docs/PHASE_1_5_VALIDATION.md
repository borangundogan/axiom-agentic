# AXIOM Phase 1.5 validation

AXIOM can persist and resume all three pilot workflows. A realistic query mix exposed a retrieval coverage limit. Domain-scoped keyword search returned 9 of 13 required records and missed all four required selections on three paraphrased queries. Scoped context used about 70% fewer estimated tokens than full project history in this run.

## Live Obsidian integration

The approved landing note links to `000 - Index.md` and the target resolves in the registered vault. Both notes appear in Obsidian's recent-file state. All seven sampled navigation notes matched their pre-activation hashes before the visual walkthrough. After Obsidian opened the notes, the central index showed a three-character insertion on one otherwise blank line. The six other hashes still matched. A local recovery snapshot reproduced the original hash exactly, and the owner chose to preserve the currently saved version. AXIOM executed no production note write during the retrieval tests. [Obsidian link behavior](https://obsidian.md/help/links) · [Obsidian File recovery](https://obsidian.md/help/plugins/file-recovery)

AXIOM's retrieval test used three mock legacy notes in a disposable vault. Each reference appeared by path in an approved memory, each legacy-only canary produced zero search hits, and all three notes matched their original hashes. Current AXIOM can retrieve a managed memory that cites a legacy file. A legacy file's body is outside the searchable corpus.

## Pilot walkthroughs

| Workflow | Initial decision and reviewed successor | Fresh-session handoff |
| --- | --- | --- |
| Cernia marketing and LinkedIn | Replace a broad demo pitch with a focused outreach question and an evidence-based angle. The audience, messaging choices, and records are fictional pilot data. | Retrieve the founder-note brief, the agreed ask, and the next wording and link checks. |
| Explainable AI and Scaling-Aware RL | Replace a single best-run score with matched compute budgets, uncertainty, and independent seeds. Keep the fidelity check and a compute-allocation hypothesis distinct. | Recover the next evaluation steps without claiming any experiment has run. |
| Software engineering | Replace a durable SQLite source of truth with a rebuildable search index over canonical Markdown. | Recover the migration status, crash-recovery check, and next verification step. |

Each workflow used the installed CLI to create a decision, update it to revision 2, inspect both revisions, import a successor, check that draft context withheld it, approve the successor, and verify that the predecessor was superseded. The workflow then saved a draft handoff, checked its exclusion, approved it, and recovered it in a fresh CLI process. The six required reviews were simulated operator actions, two per workflow. There were zero real user approvals of pilot records and zero LLM calls. The experiment did not measure review effort or downstream task quality. A private-data run requires approval for the specific inputs.

## Deterministic results

Twelve authored queries each had an explicit required-record set. Four queries per workflow cover task vocabulary, handoff lookup, a paraphrase, and an unrelated request. The score uses record IDs actually rendered in context. Micro precision is correct delivered records divided by delivered records. Micro recall is correct delivered records divided by required records. The unrelated queries have empty gold sets and can add false positives. Stale counts track superseded and archived records delivered across all contexts. They measure exposure to stale evidence, not its use by a model.

| Context policy | Precision | Recall | Stale records delivered | Mean bytes | Mean estimated tokens | First p50 | Warm p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full project history, excluding drafts | 13/96 (13.5%) | 13/13 (100%) | 12 | 2,673.0 | 891.0 | 5.29 ms | 5.60 / 8.84 ms |
| Active FTS5, top four | 9/22 (40.9%) | 9/13 (69.2%) | 0 | 816.7 | 272.5 | 6.65 ms | 5.54 / 6.34 ms |
| Active FTS5, top four with domain filter | 9/21 (42.9%) | 9/13 (69.2%) | 0 | 792.2 | 264.3 | 8.63 ms | 6.82 / 11.32 ms |

All variants used a 1,200-estimated-token budget and measured in-process retrieval and rendering. First-call medians cover one call per project. FTS first calls build a missing SQLite index with an already warm filesystem. Warm figures use seven calls per query (84 measurements per variant). CLI startup, application launch, model processing, and manual review time are outside these timings. Token counts are the CLI estimate of UTF-8 bytes divided by three, rounded up. This is a small local run, so differences of a few milliseconds are descriptive.

Domain-scoped results by workflow were 3/8 precision and 3/4 recall for Cernia, 3/5 and 3/5 for research, and 3/8 and 3/4 for engineering. All three unrelated queries returned zero records in the keyword variants. All three paraphrase queries also returned zero records. The full-history baseline recovers them by including every published project record, including the three outdated decisions. Restricting keyword results by domain removed one low-value record in this run. The much smaller corpus in the [Phase 1 benchmark](EVALUATION.md) still produces the original scores. Neither benchmark establishes improvement in LLM task accuracy, correctness, time saved, stale evidence use, or human intervention.

## Architecture review

| Priority | Finding | Phase 1.5 disposition |
| --- | --- | --- |
| High before exposing write tools | The previous edit path could amend reviewed session or handoff content while preserving approval, or place a trusted label on a draft. | Edits to reviewed agent records are limited to archiving. Corrections start in a new draft. Draft evidence labels are granted at review, and older draft claims cannot be inherited as trusted. Regression tests cover both paths. OS-level writes and the manual operator path still depend on caller trust. |
| Medium | Python case-folding sometimes transformed a query differently from SQLite. For example, it turned `Straße` into `strasse` without doing the same to the indexed title. | Normalize both sides to NFC and let `unicode61` handle case. Derived indexes rebuild under schema version 2. A regression covers German and decomposed Turkish text. |
| High before private retrieval | Managed Markdown and the rebuildable SQLite database contain plaintext. The index currently includes draft and historical text for authorized review and search, even though the default context filters it. The CLI has no independent user or project authentication layer. | Keep these stores local and scope any future read capability explicitly. Give read and write paths separate permissions before exposing them through a protocol. |
| High before hostile or multi-user filesystem access | Path checks reject traversal and symlinks, and the lock coordinates AXIOM processes. Direct writes, sync software, and parent-path replacement can still race with a checked operation. | Use descriptor-relative opens and a least-privilege read-only boundary for the proposed adapter. Keep managed writes a trusted local operation until concurrency and approval semantics are specified. |
| Medium | Each read scans, parses, and hashes the entire managed project under a vault-wide lock. A changed snapshot rewrites the project FTS index. List and review routes also use that machinery. | Keep correctness and automatic visibility of manual edits for this small pilot. Profile larger collections and concurrent sessions before introducing incremental state. Simplify list and review if measurements show the FTS path is the bottleneck. |
| Medium | Literal OR queries admit nearby topics and miss synonyms. Trust-first ranking can admit a weak lexical match before an unverified exact match. An oversized top result can consume the excerpt budget. | Add evidence-selection tests for paraphrase, ranking order, and context allocation before tuning. Permit bounded explicit keyword clarification instead of silently injecting whole project history. |
| Medium | Source paths and fragment labels identify a navigation target but can drift after renames or textual changes. Quoted excerpts still contain untrusted instructions. File integrity and the correctness of a claim are separate. | Use digest-backed provenance for approved read-only excerpts. Keep untrusted excerpts explicit and treat approval as an operator decision. |
| Medium | Exact-title and exact-body duplicate detection can also reject a provenance-only correction. | Preserve explicit duplicate detection during this pilot. Design amendment semantics separately from content deduplication before automating edits. |

## GitHub authentication

The local repository has no configured remote. GitHub CLI was absent from PATH and neither GitHub token override was set in the task environment. Phase 1.5 used no remote credentials or GitHub connector identity. Before any remote action, sign in with the intended owner, run `gh auth status --hostname github.com --active --no-refresh`, and compare the login returned by `gh api user --jq '.login'` with the expected owner. Confirm the repository is private and the verified account has permission to push. The [README](../README.md) contains the private repository command. [GitHub CLI authentication status](https://cli.github.com/manual/gh_auth_status)

## Phase 2 recommendation

First pilot the [allowlisted read-only design](OBSIDIAN_INTEGRATION.md) on individually approved notes. Add a held-out query set and a blinded, scored cross-session model trial. Track unsupported claims, actual stale citations, task success, model-specific token counts, review time, and user corrections. Compare exact keywords with a simple project glossary before adding retrieval complexity. When Phase 2 is authorized, expose narrowly scoped read and draft-proposal capabilities first and keep approval separate. This phase added no MCP server, embeddings, browser extension, or autonomous orchestration.

## Reproduce

From the repository, run `.venv/bin/python -m pytest`, `.venv/bin/python benchmarks/run.py`, and `.venv/bin/python benchmarks/phase15.py`. The last command prints the walkthrough to stderr and JSON results to stdout. Optionally add `--keep-dir /path/to/new/disposable-directory` to retain the vault and generated context files.
