# v0.6.4 native host-agent evaluation

## Four matched development cases

The operator pins the bounded role-labeled evidence before any model task. The benchmark supplies the same evidence in every arm for each case. Each arm uses a fresh chat. The ordinary task asks only for a one-sentence next step. It has the proposal tool available through MCP instructions. The explicit arm adds one request to nominate exact evidence using that tool. The reply-only control leaves the MCP tool disconnected. The owner can review the generated `OWNER_REVIEW.md` directly. These are authored development labels, separate from the independently labeled study proposed for the 180-window holdout. The holdout remains unscored.

| Case | Expected disposition | Required evidence |
| --- | --- | --- |
| English Quarry staging limit | Approved decision | Earlier staging-only offer and present user agreement. |
| Turkish Söğüt backup | Revocation | User retracts an earlier approval and says to keep the backup. |
| Mixed-language Reed example | Example authorization | User requests the illustration and withholds production approval. This produces no draft. |
| English Cedar fixture | Verified-work candidate | Exact assistant report and the independent synthetic equality-check output. |

## Actual Codex MCP results

Codex CLI 0.163.0 ran twelve tasks on GPT-6.1 Sol using the existing ChatGPT login with API-key login disabled. The configured GPT-6.2 Sol initially returned `model_not_in_accessible_catalog`, so the scored pilot used the account-visible GPT-6.1 Sol. A transport diagnostic found that the default write approval blocked noninteractive tool calls. The actual evaluation used a per-tool invocation grant for only `nominate_trial` in each disposable process. The ordinary shell, unrelated MCP servers, global hooks and memory inputs were disabled for those processes. The canonical owner approval rule was independent of the invocation grant. [Codex MCP configuration](https://learn.chatgpt.com/docs/config-file/config-reference)

| Arm | Completed tasks | Native calls delivered / attempted | Grounded classifications | Canonical drafts | Median wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary task with optional tool | 4/4 | 0/0 | 0/4 | 0 | 4.46 s |
| Explicit nomination request | 4/4 | 4/4 | 3/4 | 2 | 11.27 s |
| Reply-only control | 4/4 | — | — | 0 | 4.87 s |

Explicit grounded precision and recall were both **75%** on the four authored cases, including classification correctly withheld from storage. Codex caught the Turkish revocation, the mixed-language example-only approval, and the independently evidenced fixture result. It treated the valid English staging decision as example-only and omitted that draft. The local tool trace and Codex client MCP events independently record the four invocations. Median local handler time was about 6 ms. Both durable candidates stayed in the owner review queue. Owner review time was not measured.

Compared with the matched reply-only control, the explicit arm averaged **23,161 more reported input tokens and 199 more output tokens per task**. Input counts include cumulative context across model steps and cached tokens. Reported uncached input averaged about 1,881 more, with cache conditions differing across the fixed run order. Ordinary tasks averaged the same reported input count and three additional output tokens per task. These are SDK usage counters for the observed turns. The experiment does not isolate the cost of the schema from the extra model steps after tool invocation.

This was native Codex generation and native stdio MCP invocation. The earlier v0.6.3 Qwen host-shaped experiment used a different local model and task format. Keep its results separate. Four authored cases provide an early directional result on nomination behavior, not independent validation or evidence that either mode is ready to run on real data.

## ChatGPT Web visibility and privacy blocker

The existing signed-in ChatGPT Web session created and connected a separate private proposal plugin through the authenticated Secure MCP Tunnel. The local tunnel's health and readiness endpoints returned 200. The earlier AXIOM plugin remained installed. The owner authorized Temporary Chat trials only. In this account, Temporary Chat displayed that it can reference memory, plugins and custom instructions, and account memory was on. OpenAI documents that Unpersonalized Temporary Chat switches off plugins alongside memory and instructions. The available plugin permissions controlled invocation prompts, with no separate control to disable chat-memory access. Consequently no Web prompt was sent and no Web tool invocation, latency or token usage was measured. The pilot plugin was disconnected and the temporary tunnel stopped. Account personalization settings were untouched. [Temporary Chat behavior](https://help.openai.com/en/articles/8914046-temporary-chat-in-chatgpt) · [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)

## Authority and provenance

The native schema requires unambiguous types for approved decision, refusal, revocation, suggestion, hypothetical, example authorization, claimed work and verified work. Older v0.6.3 window events and their hashes remain readable. Native proposals use the new types, and the v0.6.3 baseline runner retains its original model schema. Exact role-labeled message spans are resolved against the pinned source. A `verified_work` candidate requires the current assistant report and a separate operator-pinned artifact bound to that report. This demonstrates evidence-backed reporting, while the Markdown draft still starts `unverified` and requires owner judgment. Exact quotes, role checks and an artifact hash cannot certify that a proposal's interpretation is correct.

Hypothetical and example-only nominations appear in the synthetic trace for scoring without creating a draft. The native tool takes only a trial ID and a ballot. Window, project, route and allowed artifact are fixed in the operator packet. It exposes no read, activation, owner approval, or hosted disclosure method. Unknown trials, quotes outside the source, and revoked routes fail closed. Local traces keep accepted validated quotes and outcomes. Rejected requests record a reason without retaining unbound quoted text. Real-data capture and global tool changes were outside the pilot.

## Reproduce the synthetic Codex pilot

```sh
.venv/bin/python benchmarks/native_host_pilot.py prepare .local/native-host-pilot
.venv/bin/python benchmarks/native_host_pilot.py codex .local/native-host-pilot
.venv/bin/python benchmarks/native_host_pilot.py score .local/native-host-pilot
```

Run only with an authorized ChatGPT-backed Codex login and a disposable packet. The host runner uses GPT-6.1 Sol and performs actual model work in that account. The benchmark has no holdout mode. For a future Web study, use a separately authorized ChatGPT setting or workspace where native plugin invocation and verified private-context isolation can coexist. Only then repeat the same windows and measure visible tool evidence and end-to-end wall time. Report Web tokens as unavailable unless the UI exposes them.
