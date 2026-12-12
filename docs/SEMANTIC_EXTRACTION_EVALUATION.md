# v0.6.3 semantic extraction experiment

## Review-only paths

The experiment admits explicitly designated synthetic windows with two to four alternating user and assistant messages and a 6,144-byte text cap. The operator binds the project, route, vault and exact window file hash. The launcher uses a local file supplied by the operator. There is no transcript crawler, live hook, model provider polling, or real-data input route. [Research and evaluation protocol](SEMANTIC_EXTRACTION_RESEARCH.md)

A nomination supplies a type and exact quotes from message IDs. Types cover decisions, preferences, suggestions, completed work, findings, references, handoffs, and hypotheticals. Deterministic validation resolves code-point offsets and hashes against the original text. Decisions and preferences require a quote from the current user message. Work reports and findings require the final assistant message. These are structural checks. They cannot establish that the user's verbatim quote is actual consent or that reported work happened. The owner sees the original quotes, roles and boundaries in review. All canonical draft verification starts unverified. Local approval and separate hosted disclosure retain their existing controls.

The existing Memory Manager handles replay, duplicate links, grouping and journal visibility. Semantic selection never falls back to the English cue rules as a rejection filter. Hypotheticals can be classified but do not become durable drafts. A rejected quote, out-of-project window, or revoked route returns a failure. The special proposal server exposes only `nominate_memory`. It cannot read memory, edit files supplied by the caller, activate drafts or authorize disclosure.

```mermaid
flowchart LR
    S["Pinned synthetic role-labeled exchange"] --> D["Local Qwen nomination or host nomination"]
    D --> V["Exact quotes, roles, IDs and hashes"]
    V --> J["Existing journal and duplicate checks"]
    J --> Q["Grouped unverified Markdown draft"]
    Q --> O["Owner review"]
```

## Run the evaluation

```sh
.venv/bin/python benchmarks/semantic_cases.py .local/bilingual-experiment
.venv/bin/python benchmarks/semantic_experiment_run.py \
  .local/bilingual-experiment .local/bilingual-experiment/development-results.json development
.venv/bin/python benchmarks/semantic_experiment_run.py \
  .local/bilingual-experiment .local/bilingual-experiment/authority-results.json authority
```

Use the installed Qwen 2.5 3B Instruct Q4_K_M model, digest `357c53fb659c…`, with the loopback Ollama runtime. The runner requires an idle local runtime and checks the installed model digest before sending text. It issues a bounded set of requests, uses a 2,048-token context and at most 180 generated tokens, and unloads the model at the end. The evaluated fixture exchanges fit well within the window. Keep raw proposals and counters outside Git.

| Arm | Inputs and measurement |
| --- | --- |
| **A. Deterministic** | The released Stop selector sees the final assistant message only. Its exact passages and mapped types are scored against the same source labels. |
| **B. Local** | A separate Qwen call sees the complete bounded synthetic exchange. Literal quote validation applies. Its raw approval rates are reported separately from post-validation counts. B's less guarded scores are diagnostic. The stage path always checks roles. |
| **C. Hybrid** | The same Qwen output also passes the deterministic speaker and turn guard. This isolates the guard and adds no call. Duplicate handling is measured separately in a disposable vault. |
| **D. Host-shaped local control** | In one local Qwen call, produce a normal reply plus optional nominations from the same window. Compare against paired Qwen replies without nominations using runtime input and output counters. This tests the shape and extra tokens of host-agent proposals. It does not measure first-party Codex or ChatGPT model quality. |

Count a grounded hit only when the verdict matches and the cited quotes contain every prewritten anchor, including required role and scope evidence. Report recall over all gold propositions. Report precision over surviving review candidates, along with raw candidate counts, invalid evidence and bogus approvals. Malformed outputs and absent candidates count against recall. Wrong quotations or invented message IDs are measurable grounding failures. A semantically wrong verdict backed by an exact quote is a different error. No free-text model summary enters canonical memory.

### Development findings

| Arm | English precision / recall | Turkish precision / recall | Mixed precision / recall | Overall grounded / review / gold |
| --- | ---: | ---: | ---: | ---: |
| A. Deterministic | — / 0% | — / 0% | — / 0% | 0 / 0 / 42 |
| B. Local | 41.7% / 35.7% | 18.2% / 14.3% | 25.0% / 7.1% | 8 / 27 / 42 |
| C. Hybrid | 50.0% / 35.7% | 28.6% / 14.3% | 50.0% / 7.1% | 8 / 19 / 42 |
| D. Host-shaped local | — / 0% | 0% / 0% | — / 0% | 0 / 1 / 42 |

A saw assistant-only replies deliberately written without save cues. It provides the deployment baseline, and its limited evidence access contributes to the result. B rejected one invalid literal citation. C also rejected eight citations that lacked evidence from the required role or turn. That reduced irrelevant review candidates from nineteen to eleven at the same recall, a machine triage count. Neither local mode nominated any approved decision in development, even where one existed. D produced one suggestion with inadequate evidence. Its omission rate is the main failure. The dataset was authored with recurring forms, so small stratum results such as 1/2 precision in mixed-language C are unstable.

The 60 B calls used 17,397 prompt and 2,454 generated evaluation tokens. C added zero calls. Local p50/p95 were 1.14/3.72 seconds across the measured sequence, and the first call was 7.82 seconds. Runtime-reported resident model allocation was 2.92 GiB on the Apple Silicon machine. These figures are distinct from system peak RAM. D took one local model call per case, as did each reply-only control. Its additional prompt and generated counters averaged **210.0 and 8.6 tokens per case**. Median paired wall overhead was 0.92 seconds. This measures the pinned local prompt and output format. Reply correctness, actual host token costs and energy await separately controlled measurements.

### Authority controls and acceptance

| Arm on 100 targeted controls | Raw unsupported decision flags | Flags surviving validation | Invalid evidence citations | Other review candidates |
| --- | ---: | ---: | ---: | ---: |
| A. Deterministic | 0 | 0 | 0 | 0 |
| B. Local | 3 | 3 | 2 | 40 |
| C. Hybrid | 3 | 3 | 2 | 40 |
| D. Host-shaped local | 2 | 2 | 0 | 0 |

The B/C flags quoted explicit Turkish cancellations. The current schema and strict controls treat any `decision` on these cases as an unsupported approval, even when the evidence accurately records revocation. These three flags establish a missing polarity distinction. They do not establish three approvals of the revoked work. D cited approval of an example alongside a sample deployment approval and proposed a durable decision twice. These were genuine authority/scope errors. The required user-role check could not detect them, because the user really did authorize an example. The controls retained no active memory or hosted disclosure. They show why exact evidence and roles are necessary and still need interpretation and owner review.

No arm qualified for promotion. The development runs fell below the 90% grounded precision and 80% recall targets, and the authority probes failed the host-shaped approval gate. The conservative baseline's zero flags came with zero recall. Before a stronger authority study, label affirmative consent, refusal, revocation and approval of an illustration separately. Keep the two Qwen variants synthetic and review-only. Across development and controls the evaluation made 380 local Qwen calls, counting the reply-only controls. It made zero hosted model calls.

### Native proposal transport and duplicate checks

The official Python MCP client discovered and invoked the real local stdio proposal tool against a pinned synthetic window. It returned one review receipt, reproduced the same receipt on replay, and rejected an evidence ID outside that window. Machine-observed tool latency was 51 ms. No active memory was created. In a separate four-case duplicate probe, the checker found the exact repeat and a closely worded repeat, missed a Turkish paraphrase, and left the unrelated item separate. That is two of three duplicate opportunities and zero false flags in this tiny probe. The associated local source/history preview took 12 ms. This is machine time. Human reviewer time and reviewer time reduction still need a paired study.

## Independent labeling and sealed holdout

The owner-local packet contains 60 authored development cases, 180 held-out candidates (60 English, 60 Turkish, 60 code-switched), and 100 additional approval controls. The holdout uses different dialogue templates and domains from the development set. Its preparation script and labels stay outside the repository. The public generator reproduces the development and authority files byte for byte. The approval controls use ten challenge forms crossed with ten synthetic contexts. These are repeated families and should not be treated as 100 independent observations. A packet manifest binds every file. The evaluation runner has no holdout mode.

Use `holdout-annotator-input.json` for reviewers. It contains bounded dialogue, case ID and language, without the starter labels or any model output. Each of two independent bilingual reviewers should record verdicts, exact message IDs and code-point offsets, mandatory qualifiers, approval or verification state, duplicate relationships when applicable, and abstention reasons. Use a third reviewer to resolve disagreement, report agreement before resolution, and freeze the adjudicated packet with a new hash. Report ambiguities instead of forcing agreement by dropping cases. `holdout-draft-labels.json` is generated starter material for the adjudicator. It is not independent gold.

Independent bilingual reviewers were unavailable for this milestone. The holdout was prepared and left unscored. Human review time, held-out precision and recall, and first-party host-agent quality are pending. The 60 development dialogues and the separate authority controls diagnose the implementation and do not establish promotion readiness.

## Operator-pinned proposal service

Use a disposable config, vault and mode-0600 policy file. For its one selected `routes` entry configure the exact `project`, `enabled: true`, `scope: "synthetic"`, and `origins: ["semantic-experiment"]`. Keep `automatic` empty and `real_data_enabled` false. Supply a bounded synthetic window and its exact digest. The operator holds these paths. The MCP caller receives only the nomination schema and proposes quotes from the conversation it already saw.

```sh
axiom-semantic-experiment --config "$AXIOM_CONFIG" --policy "$AXIOM_EVENT_POLICY" \
  --route experiment --window "$SYNTHETIC_WINDOW" --sha256 "$WINDOW_SHA256"
```

Pass `--ballot "$LOCAL_BALLOT" --arm local` or `--arm hybrid` to validate and stage one offline ballot before exiting. Review and inspect the resulting drafts with `axiom-events review-list` and `review-show` using the same config, policy and project. The tool does not read the user's normal chats. A future host adapter needs a separately approved method for binding a completed local task to the exact source window, including provenance under interruption or continuation.
