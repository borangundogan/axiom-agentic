"""Use the installed Codex CLI, a synthetic vault, and a loopback Responses fixture."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from threading import Thread
import tomllib
from uuid import UUID

from axiom.engine import MemoryEngine
from axiom.memory_events import Policy, Profile
from axiom.memory_manager import MemoryManager
from axiom.models import Filters
from axiom.storage import initialize


class FixtureModel(BaseHTTPRequestHandler):
    requests = 0
    response_text = "Synthetic fixture complete."

    def log_message(self, *_):
        return

    def do_POST(self):
        if self.path != "/v1/responses":
            self.send_error(404)
            return
        self.rfile.read(int(self.headers["Content-Length"]))
        type(self).requests += 1
        part = {"type": "output_text", "text": type(self).response_text, "annotations": []}
        item = {"type": "message", "id": "msg_fixture", "role": "assistant", "status": "completed", "content": [part]}
        result = {"id": "resp_fixture", "object": "response", "model": "axiom-fixture", "created_at": 0,
                  "status": "completed", "output": [item],
                  "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}}
        events = [
            {"type": "response.created", "response": result | {"status": "in_progress", "output": []}},
            {"type": "response.output_item.added", "output_index": 0, "item": item | {"content": []}},
            {"type": "response.output_text.delta", "output_index": 0, "content_index": 0, "item_id": item["id"],
             "delta": part["text"]},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": result},
        ]
        body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def demo(root, *, probe_stop=False, automatic=False):
    # Refuse the isolated trust override if any unrelated user or system hooks are present.
    user = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()
    system = Path("/etc/codex")
    configs = {}
    root = root.resolve()
    ancestors = tuple(parent / ".codex" for parent in root.parents)
    for location in (user, system, *ancestors):
        if (location / "hooks.json").exists() or (location / "requirements.toml").exists():
            raise RuntimeError("unrelated hook or managed requirements file present")
        config = location / "config.toml"
        if config.exists():
            data = tomllib.loads(config.read_text())
            if data.get("hooks"):
                raise RuntimeError("unrelated inline hooks present")
            configs.update(data.get("mcp_servers", {}))
    project = "axiom-synthetic"
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    workspace = root / "workspace"
    workspace.mkdir()
    hook_dir = workspace / ".codex"
    hook_dir.mkdir()
    vault = root / "vault"
    vault.mkdir()
    config = root / "settings.json"
    settings = initialize(vault, config, default_project=project)
    policy_path = root / "policy.json"
    profile = Profile(project=project, domain="architecture", enabled=True,
                      origins=("codex-stop",) if automatic else ("codex-prompt",),
                      stop_workspace=workspace if automatic else None, automatic=("reference",))
    policy_path.write_text(Policy(vault_id=settings.vault_id, routes={"axiom": profile}).model_dump_json())
    prefix = [sys.executable, "-m", "axiom.memory_intake", "--config", str(config), "--policy", str(policy_path)]
    with (hook_dir / "hooks.json").open("w") as out:
        subprocess.run(prefix + ["hook-config", "--route", "axiom", "--cwd", str(workspace),
                                 "--event", "stop" if automatic else "prompt"], stdout=out, check=True)
    stop_log = root / "stop-probe.jsonl"
    if probe_stop:
        # Retain signal presence only. The probe never queues assistant text or opens transcripts.
        probe = """
import json, sys

raw = sys.stdin.buffer.read(128001)
if len(raw) > 128000:
    sys.exit(1)
payload = json.loads(raw)
row = {
    "event": payload.get("hook_event_name"),
    "has_turn_id": bool(payload.get("turn_id")),
    "has_session_id": bool(payload.get("session_id")),
    "assistant_matches_fixture": payload.get("last_assistant_message") == "Synthetic fixture complete.",
    "stop_hook_active": payload.get("stop_hook_active"),
}
with open(sys.argv[1], "a", encoding="utf-8") as out:
    out.write(json.dumps(row) + "\\n")
""".lstrip()
        script = root / "stop-probe.py"
        script.write_text(probe)
        hooks_path = hook_dir / "hooks.json"
        hooks = json.loads(hooks_path.read_text())
        hooks["hooks"]["Stop"] = [{"hooks": [{
            "type": "command", "command": shlex.join([sys.executable, str(script), str(stop_log)]), "timeout": 5,
        }]}]
        hooks_path.write_text(json.dumps(hooks))
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    FixtureModel.requests = 0
    FixtureModel.response_text = "Synthetic fixture complete."
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureModel) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            command = [shutil.which("codex"), "exec", "--ephemeral", "--skip-git-repo-check", "--json",
                       "--dangerously-bypass-hook-trust", "-C", str(workspace),
                       "--disable", "apps", "--disable", "plugins", "--disable", "memories",
                       "-c", f"projects={{ {json.dumps(str(workspace))} = {{ trust_level = 'trusted' }} }}",
                       "-c", "model='axiom-fixture'", "-c", "model_provider='axiom_local'",
                       "-c", "model_providers.axiom_local.name='AXIOM local fixture'",
                       "-c", f"model_providers.axiom_local.base_url='http://127.0.0.1:{server.server_port}/v1'",
                       "-c", "model_providers.axiom_local.request_max_retries=0",
                       "-c", "model_providers.axiom_local.stream_max_retries=0",
                       "-c", "web_search='disabled'"]
            for name in sorted(configs):
                if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
                    raise RuntimeError("MCP name cannot be safely disabled by the test invocation")
                command.extend(("-c", f"mcp_servers.{name}.enabled=false"))
            prompts = (
                ("unmarked", "A regular synthetic prompt, outside AXIOM intake."),
                ("codex", "AXIOM SAVE Reference: Native Codex synthetic capture\n"
                          "The fictional Atlas rehearsal uses the GREEN-72 test fixture."),
            )
            if automatic:
                prompts = (("unmarked", "Acknowledge this synthetic example."),
                           ("codex", "Finish the fictional rollback fixture and report the decision and checks."))
            for name, prompt in prompts:
                if automatic:
                    FixtureModel.response_text = ("Thanks, ready when you are." if name == "unmarked" else
                        "We decided to use MAPLE-42 for the synthetic rollback drill.\n\n"
                        "Implemented the fixture-only replay check. The test suite passed with 4 tests passed.")
                with (root / f"{name}.jsonl").open("w") as stdout, (root / f"{name}-stderr.log").open("w") as stderr:
                    subprocess.run([*command, prompt], stdout=stdout, stderr=stderr, check=True, timeout=90)
                if name == "unmarked":
                    assert not MemoryManager(MemoryEngine(settings), policy_path).status()["receipts"]
        finally:
            server.shutdown()
            thread.join()
    engine = MemoryEngine(settings)
    manager = MemoryManager(engine, policy_path)
    status = manager.status()
    if automatic:
        drafts = engine.review_queue(project)
        assert not status["pending"] and len(status["receipts"]) == len(drafts) == 2
        assert not engine.export_memories(project)
        capture = []
        for key in status["receipts"]:
            evidence = manager.inspect(UUID(key))
            source = evidence["intake"].event
            receipt = evidence["receipt"]
            assert source.stop and receipt.decision.action == "review" and receipt.revision == 1
            assert FixtureModel.response_text[source.stop.start:source.stop.end] == source.content
            hit, digest = next((hit, digest) for hit, digest in drafts if hit.memory.id == receipt.record_id)
            capture.append({"event": key, "category": receipt.decision.category, "record": str(vault / hit.path),
                            "revision": 1, "sha256": digest})
        result = {"codex": version, "hook": "Stop", "provider": "loopback fixture", "fixture_requests": FixtureModel.requests,
                  "hosted_calls": 0, "drafts": capture, "active": 0, "marker_used": False}
        (root / "proof.json").write_text(json.dumps(result, indent=2) + "\n")
        return result
    assert not status["pending"] and len(status["receipts"]) == 1
    result = manager.inspect(UUID(status["receipts"][0]))
    receipt = result["receipt"]
    assert receipt.decision.action == "local-save" and receipt.revision == 2
    hit, = engine.search_memory(Filters(project=project), "GREEN-72")
    assert hit.memory.id == receipt.record_id
    evidence = {"codex": version, "hook": "UserPromptSubmit", "provider": "loopback fixture",
                "unmarked_prompt_ignored": True,
                "fixture_requests": FixtureModel.requests, "model_calls": 0, "event_id": str(receipt.event_id),
                "receipt": str(manager.state / "receipts" / f"{receipt.event_id}.json"),
                "record": str(vault / hit.path), "revision": receipt.revision}
    if probe_stop:
        signals = [json.loads(line) for line in stop_log.read_text().splitlines()] if stop_log.exists() else []
        evidence["stop_probe"] = {"events": signals, "transcripts_opened": 0, "assistant_events_queued": 0}
    (root / "proof.json").write_text(json.dumps(evidence, indent=2) + "\n")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--probe-stop", action="store_true", help="measure the documented Stop payload in this fixture")
    modes.add_argument("--automatic", action="store_true", help="verify the opt-in review-only Stop flow")
    args = parser.parse_args()
    print(json.dumps(demo(args.destination, probe_stop=args.probe_stop, automatic=args.automatic), indent=2))
