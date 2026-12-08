# AXIOM roadmap

1. **Shared persistent memory.** Local Markdown, deterministic search, CLI, reviewable exchange, handoffs, and a synthetic benchmark. Pilot the Obsidian navigation link in the approved namespace after validating the integration.
2. **Cross-agent integration.** Exercise the same project with a second authorized agent and compare handoff quality and review effort. Consider a local MCP adapter after the manual workflow is stable.
3. **ChatGPT Web integration.** Verify custom MCP access and the official private tunnel using the synthetic read-only profile. Gate proposals on owner review and actual permission evidence. Keep the owner-triggered exchange available for selective conversation transfer. [Web runbook](CHATGPT_WEB_FEASIBILITY.md)
4. **Intelligent retrieval.** Establish representative retrieval tasks before comparing semantic, hybrid, reranking, and adaptive approaches.
5. **Memory consolidation.** Evaluate duplicate suggestions, conflicting observations, time-aware knowledge, and owner-controlled consolidation. In the [future event-driven design](MEMORY_MANAGER_DESIGN.md), project policy and local triage gate classification, activation, and disclosure.
6. **Multi-agent workflows.** Explore shared state and cross-agent coordination after establishing identity and permissions.
7. **Self-improving workflows.** Evaluate feedback, policy improvements, and memory-based adaptation.
8. **Research and open source.** Prepare reproducible evaluations, ablations, and public-safe synthetic artifacts for any approved release.

## Proposed global Codex integration

Keep repository-level guidance primary. After approval, an optional global instruction can tell Codex to check whether the current repository explicitly declares an AXIOM project and config. If both are present, retrieve narrow context for that task. For repositories with no mapping, continue without querying a vault. Use the same CLI and exchange schema from other agents. Git repositories may document a project slug. Keep private config paths and project mappings in local settings.

The existing global Codex instruction file and configuration were inspected for integration points. This proposal requires no global changes during Phase 1.
