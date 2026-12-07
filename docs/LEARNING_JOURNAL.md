# Learning journal

## Context windows and external memory

An LLM processes the tokens supplied to its current request. External memory selects what goes into a future request. AXIOM's retrieval changes the evidence an agent sees. Its operation leaves model weights untouched. Actual continual learning changes model parameters over time and introduces questions such as forgetting and evaluation drift.

Try generating two contexts with different tasks in the same project. Identify which notes entered each package and which evidence changed. Compare estimated length with a specific model's tokenizer before claiming token savings for that model.

## Knowledge representation and lifecycle

A semantic memory might state a fact or a hypothesis. Episodic memory captures an event and when it occurred. Procedural memory describes a repeatable workflow. Working memory stores temporary goals or unresolved questions. Decision records add an explicit choice, reasons, and provenance. Categories help retrieval. Evidence and lifecycle fields answer different questions about what was checked and what should be retrieved.

Try importing a hypothesis and an updated decision. Approve both with appropriate labels and inspect the predecessor's history. Then archive the successor and check whether the prior decision stays superseded.

## Information retrieval

FTS5 tokenizes documents and queries into terms and uses an inverted index. BM25 weighs term overlap, term frequency, document frequency, and document length. AXIOM weights titles more than bodies and ranks verified or confirmed records before weaker records. This can improve evidence quality and suppress a highly relevant unverified note.

Modify one synthetic query to use synonyms absent from the corpus. Compare its recall with the original query. Learn about precision and recall at a cutoff, rank metrics, cross-encoder reranking, and hybrid sparse and dense methods before changing the search architecture.

## Provenance and cross-model transfer

A source reference identifies evidence. A stable ID and revision distinguish the exact memory version. Structured session JSON gives an agent a write proposal with a bounded schema. A compact Markdown package gives another agent context independently of how the original chat was produced.

Compare the same handoff across two agents using an approved synthetic task. Record what decisions they preserve, what they ask again, what they interpret incorrectly, and how much context they consumed. Keep those observations separate from deterministic retrieval measurements.
