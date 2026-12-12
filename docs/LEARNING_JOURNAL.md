# Learning journal

## v0.6.2 — Extracted evidence and durable replay

The context-aware selector reduced irrelevant review candidates from ten to one while recovering sixteen more labeled passages. Review volume rose because many of the added drafts were relevant. Claims of completed work still describe what an assistant said. The review view keeps the exact source passage and current draft visible so the owner can verify the claim independently.

Removing ignored content still has to preserve delivery identity. A receipt says what happened. An envelope hash binds a specific payload to a stable event ID. An atomic tombstone preserves that binding without retaining the original prose. Keep canonical links and history outside that compaction rule. [Extraction and retention](AUTOMATIC_MEMORY_EXTRACTION.md)

## v0.6.1 — Completion signals and evidence

A turn-completion event establishes that an agent finished a response. It cannot verify the claims in that response. The synthetic Stop probe established which fields are available locally without opening a transcript. Reusing the final message bounds intake, while exact excerpts preserve qualifiers for audit. The same rule can miss durable facts expressed indirectly and surface work that was only planned or hypothesized. Review remains the point where a proposed memory is checked against its source.

The real pilot showed two separate retrieval failure modes on one correctly approved note. Literal overlap surfaced an unrelated question, while changed wording hid a relevant one. Neither failure was caused by the intake decision. A future benchmark should score selection, source verification, and retrieval independently. [Pilot results](MEMORY_PILOT_REVIEW.md)

## v0.6.0 — Durable intake and authority

An event ID identifies one intake occurrence. A normalized digest identifies equivalent content. These serve different jobs. The ID makes retries safe after a crash. A digest or an embedding can find candidate duplicates across different events. A semantic match is a review signal because scope or qualifications can differ.

The write-ahead plan gives a replay the same session and Markdown identity. A receipt records what actually happened. Between drafting and activation, the policy and project snapshot must still support the proposed automatic action. Managed local activation confers no hosted disclosure rights. [Design](MEMORY_MANAGER_DESIGN.md)

The deterministic benchmark missed one paraphrased duplicate and saved it locally. Using the existing E5 model flagged the duplicate for review at a cold-start cost of about 754 ms. This supports a bounded optional check and a review-only start for real data. [Evaluation](MEMORY_MANAGER_EVALUATION.md)

## v0.5.2 — Candidate retrieval, span coverage, and scoped support

A parent can rank correctly without its decisive sentence ever appearing in the packet. A contextual chunk gives evidence deeper in a note its own lexical and semantic representation. Title and heading text can help locate the chunk, while only exact source text should be quoted as evidence. Grouping by parent keeps overlapping windows from casting repeated votes.

Verification answers a separate question. A date-qualified staging value cannot establish a production value, even if the texts rank next to each other. Explicit assertions and offsets make a conservative check possible. Gold-retrieval and gold-context controls show whether a failure came from candidate selection, packet packing, or the answer model. [Protocol](CONTEXTUAL_EVALUATION.md)

The local GTE cross-encoder improved the first result for the confirmed opening-hours example, while the paired evidence coverage was unchanged. Ranking model scores describe an ordering over a fixed candidate set. They cannot recover a source excluded from that set. A measured top-rank gain can stay in research when it costs more time than the workflow can justify. [Paired prose holdout](RERANKING_EVALUATION.md)

## v0.5.1 — When retrieval should stop or abstain

High cosine similarity measures topical closeness. A wide score margin suggests one result stands out, while overlap in meaningful words can corroborate an exact request. The development sweep showed that stricter thresholds also reject relevant evidence, including paraphrases. Fit these choices on development queries and reserve a fresh set for the report. An unsupported request can mention all the right entities and still ask for a fact the notes never state.

Context allocation has a separate job. A qualification such as “staging only” may sit one sentence after its number. Adjacent spans make it possible to preserve the qualification and its source together, at a higher cost than a single sentence. Record coverage, exact fact coverage, and answer correctness track three different losses.

The local tokenizer measures the evidence packet. The embedding tokenizer truncates each item during ranking and the answer model uses a separate window for the complete input and output. A 16,384-token cap can still produce a small packet when the selected evidence is short. A high cap is space available for information, rather than a target to fill. [Budget study](RELIABLE_RETRIEVAL.md)

In the local study, giving dense whole more room from 8,192 to 16,384 raised fact coverage from 77.1% to 81.3%, while factual answer accuracy fell from 8/11 to 7/11 and model latency more than doubled. Evidence coverage tells us what was available to the model. A separate answer check shows whether it used the right evidence, including units and qualifications.

## v0.5.0 — Retrieval and context quality

A ranking and a context packet answer different questions. Ranking asks which records may help. Packing asks which records and facts fit. The real pilot's 80% recall came from one ranked record being dropped from its packet. Raising the budget restored that record in the local replay. Reporting the two measurements separately locates the failure.

BM25 uses literal term statistics. A dense embedding turns the query and source into vectors and compares their direction, which can match translations and paraphrases. It can also return plausible-looking near matches for unsupported questions. Reciprocal rank fusion combines rank positions, with agreement boosting a record across two lists. It can still displace a useful result when the lists disagree, as it did on this holdout.

Passage selection can improve topic coverage while losing evidence. The compact renderer keeps exact source words and their revisions, but frequently chose a relevant-looking sentence without the answer code nearby. The record's presence is a weaker outcome than coverage of the specific fact. Answer correctness adds a third check because a local model can misread evidence that is present.

Embedding files and vector caches are replaceable. The permission decision happens upstream, before encoding approved managed records. A timestamp, source reference, and exact revision let an owner see which record supported an answer. [Methods and measured results](INTELLIGENT_RETRIEVAL.md)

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

## Phase 1.5 worked examples

### FTS5, Unicode, and matching

FTS5 builds an inverted index. It can go from a term to documents containing it instead of comparing every body at query time. AXIOM queries up to 32 literal terms with OR semantics. SQLite's `unicode61` tokenizer applies its own Unicode case rules. Phase 1.5 normalized document and query text to NFC so composed and decomposed accents line up, then kept the original query casing for SQLite. Applying Python's full case-folding only to queries broke the exact `Straße` lookup. The index version changes when its derivation changes. [SQLite FTS5 tokenizers](https://www.sqlite.org/fts5.html#tokenizers)

### What BM25 can rank

A rare matching term generally contributes more discrimination than a common term. Term frequency and length normalization help prevent a long note from winning just by repeating words. AXIOM gives title matches a weight of 5, body matches 1, and tags 2. SQLite's smaller BM25 scores are better. AXIOM considers lifecycle and verification before BM25, so a confirmed but broadly matching note can precede a more exact unverified match. No term overlap means there are no candidates for BM25 to order. The three paraphrase misses illustrate that boundary. [SQLite FTS5 BM25](https://www.sqlite.org/fts5.html#the_bm25_function)

### External memory and context engineering

External memory gives a new process durable evidence via a project, ID, and revision. Context engineering decides how much of that evidence enters the next prompt. For the engineering pilot, an approved handoff supplied the next crash-recovery check after a process restart. A full history snapshot also supplied the discarded SQLite decision. A smaller package avoided that conflict, while the paraphrase test shows how capable-looking context can still omit a required decision. Evaluate both coverage and size. Try targeted keywords and include each constraint that a downstream task must respect.

### Provenance, review, and evidence

A revision identifies bytes in a managed record at a point in its history. A note path is a pointer that can become stale, and a digest can help identify which version was actually read. An approval means a reviewer accepted a specific revision under the workflow. It does not validate unrelated citations or protect arbitrary edits by actors with direct vault write access. Phase 1.5 rejects in-place content edits to reviewed agent records so a successor makes new evidence reviewable. The benchmark measured record selection and observed the approval steps. A downstream trial must independently score what the model cited and whether the result was correct.

## v0.2.0 — Temporary retrieval and provenance

The legacy adapter distinguishes reading a file from admitting its contents to context. A descriptor-relative open narrows the filesystem path, a digest identifies the reviewed bytes, and the optional heading narrows the relevant text. These checks serve different purposes. A digest says the bytes still match the approved copy. It does not say the claim is true or current.

Legacy BM25 lives in a SQLite in-memory table. Its statistics come from the approved passages in that invocation. Managed BM25 ranks canonical records with lifecycle and trust metadata in a per-project cache. The renderer puts managed records first and applies a shared budget to the final packet. This keeps storage policy separate from relevance ranking.

A project glossary adds explicit lexical alternatives. It is interpretable and fast to change. Its coverage depends on the chosen phrases, and a broad alternative can dilute context. On the [synthetic held-out queries](LEGACY_EVALUATION.md), the glossary recovered five more required records, added about 40 estimated tokens per context, and still missed a paraphrase. A downstream LLM study would need separate task scoring and actual model token counts.

## v0.2.1 — Held-out relevance and capability boundaries

A meaningful retrieval comparison freezes the glossary before reading independent cases. Precision measures how much delivered evidence was useful. Recall measures how much required evidence survived selection and the final budget. A glossary can improve either score or make a context worse by admitting extra records. Measure what reaches the packet, since a ranked result can be omitted during rendering.

AXIOM now has three distinct future trust boundaries in its design. Read access controls which evidence can leave a source. Draft-write controls which proposals can enter an inbox. Owner approval controls which evidence becomes active. Authenticating one caller cannot substitute for those per-operation decisions, and a review should attach to exact bytes and a revision rather than a mutable draft name.

## v0.3.0 — What the MCP boundary enforces

A stdio client starts a process and exchanges typed messages instead of connecting to a network service. Tool discovery advertises shapes and hints. Authorization still belongs at invocation time, where the server can check the actual project and operation.

A digest pin grants disclosure to specific bytes. It is separate from semantic verification and from owner approval to make a record active. A draft can be valid enough to stage and still be unavailable to reads. The proposal ID lets retries refer to the same packet. The owner can review the imported record in a separate process, and an external disclosure grant governs future hosts.

Reusing search logic avoids a second interpretation of active and superseded memory. Writable service state is separated from canon. The server can return a useful context packet using a derived index and a bounded renderer while its reads leave managed Markdown unchanged.

## v0.3.1 — Review digests and client boundaries

A revision number is useful for detecting ordinary API updates. It can miss an external editor that changes bytes without incrementing that number. The owner command binds a review to both the revision and the digest displayed at inspection. Approval and disclosure are separate state changes. A disclosure failure can leave an approved local record intact without granting hosted access.

Local MCP connectivity, authenticated model use, and cross-agent retrieval are independent observations. A connected stdio entry can still lack a signed-in client or usable model quota. Each transfer needs evidence from the proposing and receiving clients. A private network route to ChatGPT Web still carries data to a hosted model, so network reachability does not replace record approval.

The signed-in smoke test demonstrates two kinds of fidelity. The model omitted punctuation when constructing its proposal. The server later returned the exact draft the owner had approved. A transport check should compare the receiving tool result to the approved revision. A model instruction-following check should compare the proposed text to the requested string. [Smoke test results](CROSS_AGENT.md#signed-in-greeting-smoke-test)

## v0.4.0 — Web transport and selective capture

A tunnel carries messages to a local process. Workspace permissions decide who can attach and use the plugin. AXIOM separately checks the project and exact digest of an active record. A read-only startup guard catches an accidental proposal grant before a model sees the tool schema. Native tests verified the tunnel and browser paths in addition to the local SDK probe. Refreshing ChatGPT's tool list after restarting the AXIOM child kept the catalog aligned with temporary proposal permissions. [Web pilot](CHATGPT_WEB_FEASIBILITY.md)

The local byte estimate measures only AXIOM's retrieval packet. A Web model request also includes tool schemas, history, and protocol metadata. Time for local setup, first retrieval, warm reads, tunnel transit, and model output should be measured separately. Without hosted counters, the local estimate cannot establish model token consumption.

Imported notes have two clocks. AXIOM records the import time. A curated note carries source time and provenance when the selected messages actually establish them. Exact-review digests protect the bytes the owner saw, while evidence references let the owner check what those bytes mean. [Conversation workflow](CHATGPT_BRIDGE.md)
