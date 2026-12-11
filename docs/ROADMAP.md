# AXIOM roadmap

1. **Shared persistent memory.** Local Markdown, deterministic search, CLI, reviewable exchange, handoffs, and a synthetic benchmark. Pilot the Obsidian navigation link in the approved namespace after validating the integration.
2. **Cross-agent integration.** Exercise the same project with a second authorized agent and compare handoff quality and review effort. Consider a local MCP adapter after the manual workflow is stable.
3. **ChatGPT Web integration.** The private tunnel and native read, draft, and return paths passed a synthetic round trip. Keep the owner-triggered exchange available for selective conversation transfer. Any real workflow needs its own source and disclosure review. [Web runbook](CHATGPT_WEB_FEASIBILITY.md)
4. **Reliable retrieval.** The v0.5.1 candidate tests abstention on a fresh holdout, adds adjacent-passage selection and local tokenizer accounting, and compares packet budgets from 350 to 16,384 tokens. Keep BM25 and whole-record context as defaults. Next, seek stronger grounding for mixed questions and validated recall across projects before expanding the default pipeline. [Reliability evaluation](RELIABLE_RETRIEVAL.md)
5. **Memory consolidation.** Evaluate duplicate suggestions, conflicting observations, time-aware knowledge, and owner-controlled consolidation. In the [future event-driven design](MEMORY_MANAGER_DESIGN.md), project policy and local triage gate classification, activation, and disclosure.
6. **Multi-agent workflows.** Explore shared state and cross-agent coordination after establishing identity and permissions.
7. **Self-improving workflows.** Evaluate feedback, policy improvements, and memory-based adaptation.
8. **Research and open source.** Prepare reproducible evaluations, ablations, and public-safe synthetic artifacts for any approved release.

Adaptive RAG, Agentic RAG, Temporal RAG, GraphRAG and HippoRAG-inspired associative memory remain research proposals. Each needs a demonstrated gap, a held-out evaluation and a scoped permission design before implementation. [Research directions](RETRIEVAL_RESEARCH.md)

v0.5.2 shipped contextual chunks, parent-aware fusion and structured clause checks, with GTE kept in the benchmark. v0.6.0 shipped a local event queue, policy-controlled triage and native selected-input capture from Codex. The v0.6.1 candidate completed one owner-controlled reference transfer in review-only mode. The proposed next steps are a project-local Stop extraction trial against a labeled set of natural completions and a dry-run inventory for ignored-event retention. Keep automatic activation and hosted disclosure independently gated. [Reranking decision](RERANKING_EVALUATION.md) · [Pilot review](MEMORY_PILOT_REVIEW.md)

## Proposed global Codex integration

Keep repository-level guidance primary. After approval, an optional global instruction can tell Codex to check whether the current repository explicitly declares an AXIOM project and config. If both are present, retrieve narrow context for that task. For repositories with no mapping, continue without querying a vault. Use the same CLI and exchange schema from other agents. Git repositories may document a project slug. Keep private config paths and project mappings in local settings.

The existing global Codex instruction file and configuration were inspected for integration points. This proposal requires no global changes during Phase 1.
