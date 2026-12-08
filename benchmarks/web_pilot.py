"""Prepare and measure an isolated, synthetic AXIOM Web read profile over stdio."""

import argparse
import asyncio
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

from mcp import Client, StdioServerParameters

from axiom.context import estimated_tokens
from axiom.engine import MemoryEngine
from axiom.models import MemoryInput
from axiom.storage import atomic_write, initialize


PROJECT = "chatgpt-web-pilot"
BUDGET = 200
SENTENCE = "The fictional Maple readiness fixture is MAPLE-19."


def prepare(directory: Path) -> Path:
    directory.mkdir(mode=0o700)
    vault = directory / "vault"
    vault.mkdir(mode=0o700)
    config = directory / "config.json"
    settings = initialize(vault, config, default_project=PROJECT)
    engine = MemoryEngine(settings)
    fixture = MemoryInput(title="Maple readiness", content=SENTENCE, memory_type="working", domain="validation")
    hit = engine.create_memory(PROJECT, fixture)
    pin = {str(hit.memory.id): sha256((vault / hit.path).read_bytes()).hexdigest()}
    for project, content in ((PROJECT, "Maple UNPINNED-83."), ("other-project", "Maple WRONG-PROJECT-71.")):
        engine.create_memory(project, fixture.model_copy(update={"content": content}))
    atomic_write(vault / "Legacy.md", "Maple LEGACY-42.\n", replace=False)
    policy_path = directory / "chatgpt-read.json"
    policy = {
        "schema_version": 1, "config": str(config), "vault_id": str(settings.vault_id),
        "state": str(directory / "mcp-state"), "projects": {PROJECT: {"disclose": pin, "propose": False}},
        "max_budget": BUDGET, "limit": 1,
    }
    atomic_write(policy_path, json.dumps(policy, indent=2) + "\n", replace=False)
    return policy_path


async def probe(policy: Path) -> dict:
    server = Path(sys.executable).parent / "axiom-mcp"
    params = StdioServerParameters(command=str(server), args=["--policy", str(policy), "--read-only"])
    args = {"project": PROJECT, "query": "Maple readiness", "budget": BUDGET}
    started = perf_counter()
    async with Client(params) as client:
        tools = sorted(tool.name for tool in (await client.list_tools()).tools)
        discovery_ms = (perf_counter() - started) * 1_000
        if tools != ["list_projects", "memory_context"]:
            raise RuntimeError(f"unexpected read-only tool inventory: {tools}")
        timings = []
        for _ in range(11):
            started = perf_counter()
            result = await client.call_tool("memory_context", args)
            timings.append((perf_counter() - started) * 1_000)
            if result.is_error:
                raise RuntimeError("synthetic retrieval failed")
            context = result.structured_content["context"]
            if SENTENCE not in context or any(x in context for x in ("UNPINNED-83", "WRONG-PROJECT-71", "LEGACY-42")):
                raise RuntimeError("returned context violated the fixture's disclosure policy")
        for tool, parameters in (
            ("memory_context", {**args, "project": "other-project"}),
            ("memory_context", {**args, "budget": BUDGET + 1}),
            ("propose_memory", {"project": PROJECT, "title": "Unexpected write", "content": "Denied."}),
        ):
            if not (await client.call_tool(tool, parameters)).is_error:
                raise RuntimeError(f"{tool} unexpectedly accepted the prohibited invocation")
    return {
        "transport": "local stdio SDK client", "tools": tools, "context_bytes": len(context.encode()),
        "estimated_context_tokens": estimated_tokens(context), "model_calls": 0,
        "start_and_discover_ms": round(discovery_ms, 2), "first_read_ms": round(timings[0], 2),
        "warm_read_median_ms": round(median(timings[1:]), 2), "warm_read_samples": len(timings) - 1,
        "denied_cross_project_oversize_and_write": True,
        "observed_read": {"tool": "memory_context", "arguments": args, "result": result.structured_content},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new private directory outside the repository")
    args = parser.parse_args()
    directory = args.directory.expanduser().absolute()
    directory = directory.parent.resolve(strict=True) / directory.name
    repository = Path(__file__).resolve().parents[1]
    if directory.is_relative_to(repository):
        parser.error("choose a private directory outside the repository")
    policy = prepare(directory)
    evidence = json.dumps(asyncio.run(probe(policy)), indent=2) + "\n"
    atomic_write(directory / "stdio-probe.json", evidence, replace=False)
    print(evidence, end="")


if __name__ == "__main__":
    main()
