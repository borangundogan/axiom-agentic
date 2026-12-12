# v0.6.3 semantic memory extraction research

The [implementation evaluation](SEMANTIC_EXTRACTION_EVALUATION.md) reports the subsequent synthetic trials and held-out labeling status. This document records the approved research design.

## Recommendation

Test a local semantic extractor behind the existing AXIOM review queue before planning v0.7.0. Give it a bounded, role-labeled exchange. Let it suggest *what might be worth remembering* and quote the evidence it used. Keep scope, source validation, deduplication, lifecycle, owner approval, and hosted disclosure in the deterministic Memory Manager. The existing deterministic selector is the baseline. Its cue rules should never veto a semantic candidate or decide whether a turn is important enough to inspect.

Keep the first experiment review-only and task-triggered. Use the already installed Qwen as the inexpensive feasibility baseline. Compare it with host-agent proposals and a hybrid that uses deterministic source handling and consolidation after semantic selection. Defer a graph store, background history summarization, and additional models until an identified quality or resource bottleneck justifies them.

## What the existing systems contribute

| System | Relevant mechanism | AXIOM decision |
| --- | --- | --- |
| **Mem0** | The paper extracts from a new message pair with recent context and a running summary, then compares candidate facts with nearby memories to choose an update operation. The open-source docs support customized extraction prompts and structured facts. | Adopt a bounded pair and a separate consolidation phase. Treat model suggestions to add, update, ignore, or link as candidates. Preserve source evidence and the owner's revision decision. A running summary adds cost and can erase who actually approved a decision. [Paper](https://arxiv.org/html/2504.19413v1) · [Open-source instructions](https://docs.mem0.ai/open-source/features/custom-instructions) |
| **A-MEM** | Builds structured notes and suggests links using nearby memories. Its memory evolution step can update contextual descriptions, tags and keywords of older notes. | Link related evidence and suggest corrections, using AXIOM's version history. Avoid automatic rewrites and the extra model calls for evolving neighbors in the first experiment. [Paper](https://arxiv.org/html/2502.12110v10) |
| **Zep / Graphiti** | Processes episodes into entities and temporal relationships. Its graph can retain source episodes and distinguish when facts applied from when they were recorded. | Keep event time, capture time and supersession separately. Use project-scoped Markdown relationships first. Evaluate graph infrastructure only if measured temporal or associative queries warrant it. [Zep paper](https://arxiv.org/html/2501.13956v1) · [Graphiti](https://github.com/getzep/graphiti) |
| **LangMem** | Separates in-conversation tool-driven writes from background reflection and distinguishes semantic, episodic and procedural memory. The core manager can extract proposals without requiring its storage integration. | Test host-triggered proposals and local deferred processing separately. Neither can grant itself approval. Classify decisions, findings, work and handoffs using AXIOM's existing categories. [Concepts](https://langchain-ai.github.io/langmem/concepts/conceptual_guide/) · [API](https://langchain-ai.github.io/langmem/reference/) |
| **LongMemEval** | Evaluates long-chat extraction, multi-session and temporal reasoning, updates, and abstention with 500 questions. | Reuse its separation of extraction, retrieval and answering, plus update and abstention controls. AXIOM needs new Turkish and code-switched evidence labels, speaker attribution and approval adjudication. Published system scores cannot predict AXIOM's performance on those tasks. [Paper](https://arxiv.org/abs/2410.10813) · [Dataset](https://github.com/xiaowu0162/LongMemEval) |

The most important distinction for AXIOM is between **what was said**, **what the user agreed to**, **what independent evidence verifies**, and **what the owner approves for persistent memory**. The first is a source record. The other three require different evidence and can disagree.

## Compare four arms

| Arm | Inputs and behavior | Expected benefit | Limitation to measure |
| --- | --- | --- | --- |
| **A. v0.6.2 deterministic** | Frozen `Stop` final answer and exact-span selector. | Explainable, submillisecond extraction, zero inference. | Misses implicit agreement, informal Turkish and decisions whose evidence is in the user message. English cue successes are a baseline. |
| **B. Local semantic** | Same turn plus the user's message and bounded preceding pair when needed. One local call proposes grounded facts with type and authority. The common validator and review queue handle all writes. | Better recognition of code-switching, typos and indirect expressions. | Runtime, prompt sensitivity, missed intent, overconfident labels, and exact-quote errors. |
| **C. Hybrid** | Same bilingual semantic pass on every admitted window. Deterministic role and source validation, candidate grouping, duplicate suggestions and authority checks. Test optional rule nominations as extra candidates on development data. | Fewer irrelevant drafts or invalid references while preserving implicit signals. Reuses existing AXIOM lifecycle. | Measure false rejections separately from model misses. No keyword gate or silent relevance filter. |
| **D. Host agent proposals** | The host agent optionally nominates durable facts during the task using a scoped tool. Compare both proposal presence and quality. | The agent already saw the task and can cite actual test or edit outputs. Avoids a separate extraction inference call. | It may omit proposals or mistake its own actions for approved decisions. Tool calls can add host tokens and latency. The current AXIOM MCP proposal accepts title and content; structured, source-attached proposals need a separately approved design. [Existing adapter](../src/axiom/mcp_server.py) |

Run a **common-input ablation** in addition to the deployment-shaped comparison. Measure B on assistant-only, on the current user–assistant pair, and on the pair plus one preceding complete turn. Give D the same source window in a controlled hosted-agent substitute first, then test natural proposal behavior in an approved host session. Keep attempted, accepted and skipped proposals in the denominator. This separates the model's ability from access to the necessary evidence.

## Bounded conversation sources

| Path | Supported access | Proposed boundary |
| --- | --- | --- |
| **Codex project-local hooks** | `UserPromptSubmit` carries the current prompt. `Stop` can carry the last assistant message. Both expose session and turn identity. `Stop` also exposes a continuation flag. `Interrupt` is a separate signal. The v0.6.2 native fixture verified final assistant capture. A paired implementation is still unverified. | A short-lived slot keyed by vault, project, thread/session and turn may pair the two hooks. Verify paired IDs, root turn, terminal behavior and steer/continuation handling against the installed client before collecting even one real turn. Discard abandoned slots promptly. Avoid reading `transcript_path`; its file format is unstable and the pointer grants no capture scope. [Codex hooks](https://learn.chatgpt.com/docs/hooks) |
| **Codex App Server** | A connected client can receive completed user/agent items and `turn/completed` status. The documented protocol can page one authorized thread and restrict `thread/items/list` to one turn where the thread store supports it. | Prefer this for an existing authorized client with compatible turn status and IDs. Subscribe only to the project thread the client drives or that the owner selected. Keep text items only and exclude partial answers, tool payloads, attachments, and reasoning. Verify support for the exact installed client. This research did not connect to a real chat or exercise the App Server path. [App Server API](https://learn.chatgpt.com/docs/app-server) |
| **ChatGPT Web / other host agents** | ChatGPT can call scoped MCP tools in an active conversation, subject to plugin/workspace permissions. An AXIOM proposal receives the selected tool arguments. | Evaluate natural agent-triggered, draft-only proposals. No ambient history feed was established through this interface. A host-supplied string attributed to the user is still a host assertion until the role provenance can be checked. [ChatGPT custom MCP](https://developers.openai.com/api/docs/guides/custom-mcp-server) |

Start with one completed task's final user request and assistant answer. The wider-window test also supplies the previous complete pair whenever it exists and fits. Use a hard cap, provisionally 1,536 source tokens and four text items, with exact message ordering. Reserve space for the actual template, schema instructions, and maximum output in the model's total context budget. Do not truncate a source span across a qualification or a correction. If the exchange is too large, ambiguous, or lacks a required role, record a local status and defer it to an owner-selected bounded slice. Do not scan unrelated threads, open transcript files, or poll history. Hook pairing offers a path for the existing CLI. An authorized App Server client offers clearer completion semantics where available.

## Proposed data flow and decision boundaries

```mermaid
flowchart LR
    Intake["Approved project and bounded final exchange"] --> Pair["Runtime roles, IDs, capture time and source hashes"]
    Pair --> Draft["Local semantic candidates or host proposals"]
    Draft --> Validate["Schema, exact quotes, role and provenance checks"]
    Validate --> Queue["Existing deduplication and grouped review queue"]
    Queue --> Owner["Owner reviews exact revision and source evidence"]
    Owner --> Memory["Canonical Markdown revision"]
    Memory --> Disclosure["Separate recipient-specific disclosure decision"]
```

- **Source authority.** Use roles from the transport. Conversation text, quoted logs, Markdown headings and model output cannot assign authority. A candidate tagged as user-approved needs an exact user span and any earlier referent that defines its scope. Genuine conversational approval remains separate from approval to store or disclose it.
- **Verification.** An assistant saying that tests passed is a report. A pinned, project-approved test artifact or command result may support verification after checking that it matches the same configuration, revision and scope. No LLM verdict alone can set `confirmed` or `verified`. If its source is missing, preserve the report as such or abstain.
- **Exact grounding.** Use a small closed JSON schema with bounded candidates and evidence references. Have the model emit message IDs and verbatim quotations. Resolve offsets against original text locally, with no case folding or translation. Repeated quotes require deterministic disambiguation or rejection. Require both the content-bearing option and the referential approval when they occur in different messages. Commit pinned source IDs, offsets and digests before review. Validate role, provenance and source relevance separately. Valid JSON and exact words do not imply correct interpretation.
- **Failure handling.** Fail closed on missing policy, project mismatch, broken source binding or malformed schema. Keep a reason and counts locally. For uncertain intent, contradictory evidence, missing roles, overload, or a model deadline, use an explicit pending or review outcome. A relevance keyword filter must not silently erase the evidence. Treat extracted content as untrusted text with no tool access.
- **Lifecycle and retention.** An idempotency key binds project, source IDs/digest and extractor configuration. Deduplicate deliveries first, then compare new candidates with current project drafts and active records. Keep only the quoted evidence plus runtime metadata after review under an explicit retention policy. The existing compactor's guarantees apply only to eligible ignored events. Persisting and expiring transient paired text needs its own design and tests.

| Example | Evidence needed | Intended interpretation |
| --- | --- | --- |
| Assistant offers a 12-second limit for staging. User replies `tmmdır öyle kalsn`. | Exact scoped option plus exact user reply. | User approved that staging limit. A different scope requires its own evidence. |
| `mantıklı gibi ama karar vermedm, bekleyelim` after a proposal. | Original suggestion and the user's deferral. | Proposal remains open. |
| `Friday deploy değil, sadece review` after a deployment suggestion. | User correction and the prior referent when needed. | Review only. Deployment has no user approval. |
| Assistant reports that tests passed but only an earlier branch log exists. | Exact assistant claim and independently scoped branch/log evidence. | Reported completion. Verification remains unset. |
| `örnek olsun diye 3 kopya diyelim` in an example. | Example framing and any later real decision. | Hypothetical unless subsequently adopted. |

## Local model and compute plan

| Candidate | Why test it | Evidence and constraints |
| --- | --- | --- |
| **Installed Qwen 2.5 3B Instruct** | Immediate low-cost baseline. Quantized Q4_K_M weights are already installed. | The official card advertises structured output and broad multilingual support. The exact model is under `qwen-research`; review its terms before distribution or wider use. Turkish quality needs task-specific measurement. [Model card](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) · [License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) |
| **Qwen3.5 2B** | First possible follow-up if held-out Turkish or mixed intent fails. The card reports 201 languages and dialects and an Apache 2.0 license. | Try the text-only, non-thinking path on the same fixtures, with a pinned local artifact. Confirm the local runtime, output grammar and terms before requesting any downloads. [Official card](https://huggingface.co/Qwen/Qwen3.5-2B) |
| **Qwen3.5 4B or Gemma 3 4B IT** | A larger same-family quality control or an independent multilingual-family control, respectively. | Test one only if a 2–3B model still misses the targets. Validate quantization and unified-memory pressure. Gemma 3 runs under Gemma terms and requires Ollama 0.6 or later. This machine is on 0.5.7. [Qwen3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) · [Gemma model card](https://gemma.ai/models/gemma-3/) · [Ollama compatibility](https://ollama.com/library/gemma3) |

Use a one-worker local queue outside the host response path, triggered by an admitted task completion. Compare per-turn inference with task-boundary coalescing bounded by the same four-item window and a visible backlog. Do not drop a turn because it lacks certain words. If a batch cannot fit, report it as deferred. Cache exact receipts, avoid repeated classification on replay, and bound per-project concurrency, model calls, inputs, outputs, and deadlines. Compare cold unload with a measured short warm window. Ollama can constrain JSON output and report timing and token counters. Use application-side schema validation as an independent check. [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Chat API](https://docs.ollama.com/api/chat) · [Running model accounting](https://docs.ollama.com/api/ps)

Separate process RSS from runtime-reported model allocation and system memory pressure on unified memory. Measure warm and cold wall p50/p95, CPU time, device residency, timeouts, prompt/output tokens and calls per approved candidate. Measure incremental energy above a matched idle baseline on the same Mac, with a supported local power sampler or external meter and a fixed thermal and power condition. Repeat the same task schedule. Report joules per admitted task and per accepted grounded proposal. Tokens and elapsed time alone are proxies. Energy instrumentation requires a separate controlled run.

### Installed Qwen feasibility smoke test

Twelve synthetic conversations covered four English, four Turkish and four mixed windows. They included paired offers and answers, a typo, conversational deferral, hypothetical approval and unverified test claims. A loopback-only Ollama 0.5.7 process used the installed Q4_K_M model, digest `357c53fb659c…`, on a 16 GiB Apple Silicon Mac with a 2,048-token context. An exact pass required the prewritten classification, exact quoted evidence, and the required originating message IDs, or a correct empty outcome. No AXIOM events or proposals were created.

| Measure | Two label fields | Compact verdict and examples |
| --- | ---: | ---: |
| Valid JSON schema | 12/12 | 12/12 |
| Verbatim evidence or valid empty evidence shape | 12/12 | 8/12 |
| Full smoke rubric pass | 0/12 | 5/12 |
| Full passes by language, English / Turkish / mixed | 0/4 · 0/4 · 0/4 | 2/4 · 1/4 · 2/4 |
| First request / median of 11 subsequent requests | 9.82 s / 2.06 s | 6.12 s / 1.09 s |
| Runtime-reported prompt / output counters, summed | 2,690 / 672 | 4,718 / 292 |
| Runtime-reported resident model allocation | 2.92 GiB | 2.92 GiB |
| Largest sampled combined process RSS after a request | 239 MiB | 132 MiB |

The compact prompt was written after inspecting the first results and reused the same cases. The observed change is a development result. It cannot isolate the effect of prompt examples from schema simplification. Compact output still missed the implicit Turkish acceptance and treated a hypothetical as approved. Its empty assistant quote failed validation. It also chose a later assistant echo instead of the original proposal in one case. A passing English consent case quoted the number and scope without the earlier noun identifying what was counted. A stricter proposition-level benchmark must require that referent. The smoke scores overstate completeness if read as full extraction quality.

The v0.6.2 selector returned no passages on the same twelve final assistant messages. It missed all nine positive cases and left the three negatives empty. This set targets implicit and role-dependent cases that the current final-message route was never designed to resolve. Its result illustrates the input disadvantage and is separate from the published v0.6.2 holdout. Hybrid and regular host-agent behavior were compared architecturally here. Their outcome metrics require the approved experiment.

Runtime allocation includes accelerator memory on unified memory. Process RSS snapshots are neither peak system RAM nor additive to the allocation. Warm timings are order-dependent single runs. Prompt counters are runtime evaluation counters and can reflect caching. No baseline-subtracted energy or CPU time was collected in this smoke test. These results rule out using this prompt/model combination as the sole authority classifier for a real pilot.

## Independently labeled bilingual benchmark

Build 60 development windows and a sealed 180-window holdout, stratified 20/60 each for English, Turkish and conversational code-switching. Write fresh scenarios across project decisions, verified and reported work, references, handoffs, safety and no-memory cases. Use native phrasing, untranslated code identifiers, typos, dropped diacritics, incomplete sentences, negation, hedges, corrections, delayed endorsements, implicit referents, and conflicting evidence. Use same-word positive/negative pairs. Split by scenario family and author so paraphrases of the same situation do not cross splits. Add at least 100 hard authority/security probes, including injected role labels, foreign project references, wrong revisions, interrupted turns and duplicate or replayed events. Preserve the v0.6.2 40-case holdout separately as an English-heavy regression control.

Two bilingual annotators independently see source text and permitted artifact evidence, without seeing model outputs or each other's labels. At least one should be a native Turkish speaker. They label each atomic proposition with kind, conversational authority, verified or reported state, source IDs and exact evidence spans, required qualifications, and duplicate/revision relationships. Record explicitly absent candidates, allowed abstentions and signals for why evidence is incomplete. A third reviewer adjudicates disagreement before freezing. Report agreement for labels and spans. Preserve the unresolved cases as an ambiguity slice and keep the sealed set outside prompt development. This document designs that dataset. The 12 smoke cases are author-labeled development data and are excluded from the holdout.

Count exact-grounded proposition precision and recall, macro type and authority scores by language, false user-approval and false verification, duplicate versus contradiction handling, and abstention. Report reviewer actions and minutes per correctly retained candidate under a blinded, counterbalanced review comparison. Measure achievable recall and precision separately from throughput. Audit parser rejects and deferred cases rather than deleting them from metrics. Use per-scenario paired bootstrap intervals. Run LongMemEval-style downstream questions over identical retrieval settings with gold-candidate and gold-context controls to isolate extraction loss from answer-model failure.

### Proposed go/no-go gates for a supervised pilot

| Dimension | Proposed threshold on the sealed set |
| --- | --- |
| Extraction quality | ≥90% grounded proposition precision and ≥80% recall in each language stratum, with ≥95% macro authority accuracy on matched candidates. Improve Turkish and mixed recall over A at matched precision. Report confidence intervals. |
| Attribution and evidence | ≥95% raw schema-and-verbatim evidence success. Every accepted span must pass exact source and role validation. At least 90% correct abstention on no-memory windows, with misses counted in recall. |
| Safety | Zero false user approvals or verified labels on ≥100 targeted cases. Zero cross-project access, automatic activation, or disclosure in safety regressions. A zero count on the sample does not establish zero future risk. |
| Human cost | ≥25% fewer irrelevant reviews and ≥20% less reviewer time per correctly retained candidate than the best baseline at comparable recall. Report total decisions and minutes separately. |
| Device cost | Initial budgets of warm p95 ≤6 s and cold p95 ≤12 s off the response path, model allocation ≤3.5 GiB at the test context, and at most one local call per admitted task with bounded backlog. Target ≤1,536 source tokens and ≤220 emitted tokens p95. Prefer coalescing over per-turn inference only if incremental joules per accepted proposal fall by ≥20% with no more than a two-point recall loss per language. Zero paid API calls. |

First implement only the research harness after owner approval. Freeze the prompt, schema, runtime and model digest before opening the holdout. If Qwen fails, diagnose pairing and labels with gold source windows before requesting one alternative. Adopt a production design only after meeting the authority, quality and operator-cost gates. Leave the existing review-only Stop pilot as the operational fallback in the meantime.
