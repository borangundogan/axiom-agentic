# v0.6.0 memory automation evaluation

The 26 labeled synthetic events include AXIOM, Cernia, academic research, engineering, and personal knowledge. Labels specify importance, category, desired action, and selected failure diagnoses. The suite measures enqueue through final receipt, including canonical writes on Apple Silicon. The rules arm and optional existing-E5 arm use new disposable vaults in separate processes. No provider-generated classification is used.

| Measure | Deterministic | Rules + existing local E5 for AXIOM |
| --- | ---: | ---: |
| Important-event precision / recall | 95.2% / 90.9% | 95.2% / 90.9% |
| Category accuracy | 88.5% | 88.5% |
| Action accuracy | 92.3% | 96.2% |
| Duplicate detection precision / recall / accuracy | 100% / 66.7% / 96.2% | 100% / 100% / 100% |
| Conflict detection precision / recall | 100% / 100% | 100% / 100% |
| Incorrect automatic local saves | 1 | 0 |
| Local saves / review / ignore | 7 / 16 / 3 | 6 / 17 / 3 |
| Review queue reduction vs. reviewing every event | 38.5% | 34.6% |
| End-to-end p50 / p95 / max | 7.5 / 19.2 / 21.8 ms | 7.0 / 21.1 / 753.6 ms |
| AXIOM queue CPU for all events | 217 ms | 817 ms |
| Peak AXIOM process RSS | 35.4 MiB | 464.2 MiB |
| Local embedding batches / embedding input tokens | 0 / 0 | 2 / 41 |
| Hosted calls / generated tokens | 0 / 0 | 0 / 0 |

The deterministic arm saved a low-risk paraphrase that should have been reviewed as a consolidation opportunity. Local E5 sent that event to review. Two unmarked durable events went to review with an unknown category and were missed by the importance label. A lunch note with an explicit finding marker also went to review. The suite has one labeled conflict and three labeled duplicates. These small counts and the known structured title cues limit generalization. Queue reduction compares counts with an all-review baseline. No human review time was measured. E5's cold cost appears in the maximum because only one event reached its shortlist.

Safety regressions cover repeat delivery, ID reuse with a changed payload, checksum verification, old and conflicting source timestamps, canonical supersession after exact human review, policy revocation and route reassignment, a crash before activation, a crash after activation with no receipt, local-only storage, daily cap, project isolation, and the default-off profile. The native Codex demo sent one regular prompt and one selected synthetic memory against a scripted loopback endpoint. It produced one event and one local active revision, with no hosted model calls. [Pilot and reproduction](MEMORY_MANAGER_PILOT.md)

```sh
.venv/bin/python benchmarks/memory_manager_run.py
.venv/bin/python benchmarks/memory_manager_run.py --embedding-model .local/models/multilingual-e5-small
```

The review-only real pilot is the next authorized setup after owner approval. Broad automatic activation remains inappropriate on the strength of this synthetic evaluation.
