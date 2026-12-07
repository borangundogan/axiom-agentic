# Development log

## Phase 1

- Verified the local runtime and SQLite FTS5. Used a dedicated workspace, Python virtual environment, and separate synthetic development vault.
- Inspected the existing navigation under the approved scope. Documented a single outgoing link from the proposed AXIOM landing page and kept live inspection details in a local ignored artifact.
- After separate approval, created the AXIOM namespace and landing note in the real vault. Verified its target path and compared the inspected navigation files against their pre-activation hashes.
- Implemented validated Markdown records, an atomic review inbox, provenance, revisions, supersession, a rebuildable SQLite index, and a bounded context CLI.
- Exercised lifecycle and language-independent handoffs via JSON. Built and ran a deterministic synthetic benchmark.
- Kept machine configuration and private content outside tracked files. The installed GitHub connector identity could not be verified as the project owner. Setup commands for the private remote are in the README.

To continue, read [handoff](HANDOFF.md) and [architecture](ARCHITECTURE.md), run the tests and benchmark, and review the [Obsidian integration](OBSIDIAN_INTEGRATION.md) before requesting a production pilot.

## Phase 1.5

- Verified the live landing path and seven previously sampled navigation hashes before the visual walkthrough. Afterward the six area notes still matched, and the owner chose to keep a three-character change in the index. Exercised path references and body exclusion against three synthetic legacy sources.
- Closed a CLI review provenance gap for session and handoff records and fixed query/index Unicode normalization.
- Ran 20 regression tests, the original Phase 1 benchmark, and 12 realistic synthetic queries. Documented missed paraphrases, stale selections, latency, and simulated approval steps.
- Kept private legacy content out of the pilot and proposed a separate, explicitly scoped read-only retrieval design.
