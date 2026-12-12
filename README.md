# AXIOM

AXIOM is a local-first, model-agnostic memory layer for human and AI collaborators. Phase 1 stores canonical memories as Markdown with YAML metadata and uses SQLite FTS5 for project-scoped retrieval.

## Run locally

Phase 1 targets macOS and Linux, Python 3.12 or newer, and a Python SQLite build with FTS5. Install the project and its development dependencies with uv.

```bash
uv sync --locked --python 3.12
export AXIOM_CONFIG="$PWD/.local/development.json"
.venv/bin/axiom init --dev --default-project demo
.venv/bin/axiom add --type decision --domain research \
  --title "Baseline" --text "Use stratified sampling." --verification confirmed
.venv/bin/axiom search sampling
.venv/bin/axiom context --task "sampling protocol"
.venv/bin/axiom navigation
.venv/bin/axiom status
```

`init --dev` creates a disposable synthetic vault outside the repository. Choose a fresh config path for each disposable vault. The printed paths identify the Markdown and the external derived state. With the executable on `PATH` or installed via `uv tool install .`, `axiom` runs from any working directory. Use an absolute config path or the default at `$XDG_CONFIG_HOME/axiom/config.json` (normally `~/.config/axiom/config.json`). Use `--project` to choose a project or set `default_project` in the local JSON config.

```bash
.venv/bin/axiom import benchmarks/session.example.json --project demo
.venv/bin/axiom review
.venv/bin/axiom review <memory-id> --approve --revision 1 --verification confirmed
.venv/bin/axiom export --project demo
.venv/bin/axiom reindex
.venv/bin/python -m pytest
.venv/bin/python benchmarks/run.py
```

Use `axiom --help` or `axiom COMMAND --help` for field and filter options. Review draft content before approval, and check a context package before pasting it into a hosted service.

## Structure

```text
src/axiom/       Validation, filesystem storage, retrieval, context, CLI
tests/           Persistence, privacy boundary, retrieval, and CLI coverage
benchmarks/      Synthetic corpus, retrieval evaluation, and sample session
docs/            Architecture, integration, and operational documentation
```

The [Obsidian integration proposal](docs/OBSIDIAN_INTEGRATION.md) documents how to use the existing knowledge index and what to verify before production activation. See the [architecture](docs/ARCHITECTURE.md), [ChatGPT bridge](docs/CHATGPT_BRIDGE.md), and [evaluation](docs/EVALUATION.md) for the Phase 1 design.

## GitHub source and releases

The [AXIOM source repository](https://github.com/borangundogan/axiom-agentic) is public by owner request. Verify the active GitHub CLI account before publishing release updates. Keep the vault, machine configuration, and approval files outside tracked paths. [GitHub CLI authentication](https://cli.github.com/manual/gh_auth_login)

## Approved legacy notes

Use the [legacy allowlist guide](docs/OBSIDIAN_INTEGRATION.md#v020-local-legacy-context) for optional read-only excerpts and the hosted-context boundary. See [holdout results](docs/LEGACY_EVALUATION.md) and the [codebase walkthrough](docs/CODEBASE_GUIDE.md).

## Optional local semantic retrieval

BM25 remains the default. The optional semantic extra adds local multilingual E5, hybrid ranking, and revision-bound chunk retrieval for managed memory. The model assets stay on disk. See the [model setup](docs/INTELLIGENT_RETRIEVAL.md) and [contextual retrieval options and evaluation](docs/CONTEXTUAL_EVALUATION.md).

## Local MCP preview

Install the optional MCP dependencies with `uv sync --locked --extra mcp`. The [MCP guide](docs/MCP_LOCAL.md) covers a synthetic Codex or Claude Code profile, disclosure pins, and the separate owner review path.

## Local Memory Manager

`axiom-events` applies a project policy to local events and records the outcome. Opt-in Codex hooks support marked prompts and review-only extraction after ordinary tasks. The local CLI groups proposals for exact-revision review and previews retention for ignored events. Sample policies ship disabled. [Extraction and review](docs/AUTOMATIC_MEMORY_EXTRACTION.md) · [Initial pilot](docs/MEMORY_MANAGER_PILOT.md)

The experimental `axiom-semantic-experiment` launcher accepts exact evidence nominations for an operator-pinned synthetic conversation window. The nomination tool stages unverified drafts under the existing owner review workflow. [Semantic experiment](docs/SEMANTIC_EXTRACTION_EVALUATION.md)
