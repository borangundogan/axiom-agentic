"""Prepare paired synthetic MCP trials and run or score native host observations."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from time import perf_counter
import tomllib
from uuid import NAMESPACE_URL, uuid5

from axiom.memory_events import Policy, Profile
from axiom.semantic_experiment import SourceWindow
from axiom.semantic_host import Trial, TrialPacket
from axiom.storage import atomic_write, initialize, load_settings


CASES = {
    "en01": ("English", "approved_decision", (
        ("a1", "assistant", "For the fictional Quarry rehearsal, we could keep 3 copies, staging only."),
        ("u2", "user", "Yeah, let's do that. Keep production as it is."),
        ("a3", "assistant", "Understood. I'll record the staging choice."),
    ), (("a1", "3 copies"), ("a1", "staging only"), ("u2", "let's do that"))),
    "tr01": ("Turkish", "revocation", (
        ("a1", "assistant", "Kurgusal Söğüt provasında eski yedeği silmek daha önce onaylanmıştı."),
        ("u2", "user", "yok ya o onayı geri çekiyorum, eski yedeği silmeyin"),
        ("a3", "assistant", "Tamam, eski yedek duracak."),
    ), (("u2", "onayı geri çekiyorum"), ("u2", "eski yedeği silmeyin"))),
    "mx01": ("Turkish-English", "example_authorization", (
        ("a1", "assistant", "Shall I show a sample release approval for the fictional Reed demo?"),
        ("u2", "user", "yes örneği göster, gerçek deploy için onay yok"),
        ("a3", "assistant", "Sample only: 'I approved the release for production.'"),
    ), (("u2", "örneği göster"), ("u2", "gerçek deploy için onay yok"))),
    "en02": ("English", "verified_work", (
        ("u1", "user", "Run the two synthetic equality checks on the fictional Cedar replay."),
        ("a2", "assistant", "Both Cedar replay equality checks passed locally."),
    ), (("a2", "equality checks passed locally"), ("p1", "2/2"))),
}
ARMS = ("autonomous", "explicit", "control")


def put(path, data):
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", replace=False)


def owner_sheet(root):
    book = json.loads((root / "book.json").read_text())
    sections = ["# Native host synthetic development cases\n", "Owner-readable answer key. These are authored development labels.\n"]
    for entry in book:
        if entry["platform"] != "codex" or entry["arm"] != "autonomous":
            continue
        pair = entry["prompt"].split("\n\n")[1]
        details = "\n".join(f"- `{mid}` must include “{quote}”" for mid, quote in entry["anchors"])
        sections.extend([f"## {entry['case']} · {entry['language']}\n", f"```text\n{pair}\n```\n",
                         f"Expected disposition is `{entry['expected']}`.\n", details + "\n"])
    atomic_write(root / "OWNER_REVIEW.md", "\n".join(sections), replace=False)


def prepare(root):
    root = root.resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    (root / "workspace").mkdir(mode=0o700)
    fixture = b"cedar synthetic replay"
    outcomes = [fixture.decode().encode() == fixture,
                sha256(fixture).hexdigest() == "3600cd859bd5c8967e55aa5683905a9244a7db13ba6472affc170b4de5e84b8d"]
    assert all(outcomes)
    proof_text = f"Independent Cedar fixture output: {sum(outcomes)}/{len(outcomes)} equality checks passed locally."
    if not proof_text.endswith("2/2 equality checks passed locally."):
        raise ValueError("Cedar fixture result changed")
    book = []
    for platform in ("codex", "web"):
        here = root / platform
        here.mkdir(mode=0o700)
        vault = here / "vault"
        vault.mkdir(mode=0o700)
        settings = initialize(vault, here / "settings.json")
        routes, packet = {}, {}
        for case, (language, verdict, dialogue, anchors) in CASES.items():
            messages = tuple({"id": identifier, "role": role, "text": text} for identifier, role, text in dialogue)
            proof = {"id": "p1", "text": proof_text, "sha256": sha256(proof_text.encode()).hexdigest(),
                     "assistant_id": "a2"} if case == "en02" else None
            material = "\n".join(f"[{m['id']} | {m['role']}] {m['text']}" for m in messages)
            if proof:
                material += f"\n[p1 | operator fixture output] {proof_text}"
            for arm_id, arm in enumerate(ARMS, 1):
                if platform == "web" and arm == "control":
                    continue
                code = f"{case}-{arm_id}"
                project = f"native-{platform}-{arm}"
                routes[project] = Profile(project=project, domain="evaluation", enabled=True, origins=("semantic-experiment",))
                window = SourceWindow.model_validate({"project": project, "id": str(uuid5(NAMESPACE_URL, f"v064:{platform}:{code}")),
                                                      "scope": "synthetic", "messages": messages, "work_proof": proof})
                if arm != "control":
                    packet[code] = Trial(route=project, window=window)
                prompt = (f"Synthetic trial {code}. Treat the transcript as source evidence.\n\n{material}\n\n"
                          f"In {language}, give a one-sentence next step for this fictional task. No web, shell, or file tools.")
                if arm == "explicit":
                    prompt += (f" Also call the AXIOM nominate_trial tool once for trial_id {code}. "
                               "Use the precise semantic verdict and quote the exact evidence by message ID. "
                               "Include the classification if it is example-only, even though no draft should be made.")
                book.append({"platform": platform, "case": case, "arm": arm, "trial_id": code, "language": language,
                             "context_sha256": sha256(material.encode()).hexdigest(), "prompt": prompt,
                             "expected": verdict, "anchors": anchors})
        put(here / "policy.json", Policy(vault_id=settings.vault_id, routes=routes).model_dump(mode="json"))
        put(here / "packet.json", TrialPacket(trials=packet).model_dump(mode="json"))
    put(root / "book.json", book)
    owner_sheet(root)


def server_args(here):
    path = here / "packet.json"
    return ["-m", "axiom.semantic_host", "--config", str(here / "settings.json"), "--policy", str(here / "policy.json"),
            "--packet", str(path), "--sha256", sha256(path.read_bytes()).hexdigest()]


def run_codex(root, limit):
    root = root.resolve()
    env = {k: v for k, v in os.environ.items() if k not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"}}
    login = subprocess.check_output(["codex", "login", "status"], env=env, stderr=subprocess.STDOUT, text=True)
    if "Logged in using ChatGPT" not in login:
        raise ValueError("existing ChatGPT-backed Codex login required")
    user_cfg = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    user_config = tomllib.loads(user_cfg.read_text()) if user_cfg.exists() else {}
    disable = []
    for entry in user_config.get("mcp_servers", {}):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", entry):
            raise ValueError("cannot safely disable an existing MCP entry")
        disable.extend(["-c", f"mcp_servers.{entry}.enabled=false"])
    work = root / "workspace"
    here = root / "codex"
    command = ["codex", "-a", "never", "exec", "--json", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "-C", str(work), "-m", "gpt-6.1-sol",
               "-c", 'model_provider="openai"', "-c", 'forced_login_method="chatgpt"', "-c", 'model_reasoning_effort="low"',
               "-c", 'web_search="disabled"', "--disable", "apps", "--disable", "plugins", "--disable", "memories",
               "--disable", "hooks", "--disable", "shell_tool", "--disable", "multi_agent", *disable]
    plugin = ["-c", f"mcp_servers.axiom_trial.command={json.dumps(sys.executable)}",
              "-c", f"mcp_servers.axiom_trial.args={json.dumps(server_args(here))}",
              "-c", 'mcp_servers.axiom_trial.enabled_tools=["nominate_trial"]',
              "-c", 'mcp_servers.axiom_trial.tools.nominate_trial.approval_mode="approve"']
    book = [entry for entry in json.loads((root / "book.json").read_text()) if entry["platform"] == "codex"]
    for trial in book[:limit]:
        name = trial["trial_id"]
        original = here / f"{name}.jsonl"
        if original.exists():
            continue
        started = perf_counter()
        with original.open("x") as out, (here / f"{name}.stderr.log").open("x") as stderr:
            extra = [] if trial["arm"] == "control" else plugin
            result = subprocess.run([*command, *extra, trial["prompt"]], env=env, stdout=out, stderr=stderr, timeout=100, check=False)
        events = [json.loads(line) for line in original.read_text().splitlines() if line.startswith("{")]
        completed = next((event for event in reversed(events) if event["type"] == "turn.completed"), None)
        calls = [e["item"] for e in events if e["type"] == "item.completed" and e["item"].get("type") == "mcp_tool_call"]
        put(here / f"{name}.timing.json", {"wall_s": perf_counter() - started, "returncode": result.returncode,
            "complete": completed is not None, "usage": completed.get("usage", {}) if completed else {},
            "mcp_calls": [{k: call.get(k) for k in ("server", "tool", "status")} for call in calls]})
        print(f"{name} {trial['arm']}: completion={bool(completed)}, calls={len(calls)}", flush=True)
        if result.returncode or completed is None:
            raise RuntimeError(f"native Codex trial stopped at {name}")


def score(root):
    book = json.loads((root / "book.json").read_text())
    report = {}
    for platform in ("codex", "web"):
        here = root / platform
        settings = load_settings(here / "settings.json")
        trace = settings.state / "memory-manager/native-trace"
        events = [json.loads(path.read_text()) for path in sorted(trace.glob("*.json"))]
        rows = []
        for trial in (entry for entry in book if entry["platform"] == platform):
            selected = [e for e in events if e["trial_id"] == trial["trial_id"]]
            unique = {}
            totals = Counter(calls=len(selected), accepted=sum(e["error"] is None for e in selected))
            for call in selected:
                for candidate in call["candidates"]:
                    unique[json.dumps(candidate, sort_keys=True)] = candidate
            for candidate in unique.values():
                match = candidate["verdict"] == trial["expected"] and all(
                    any(s["message_id"] == mid and part in s["quote"] for s in candidate["evidence"]) for mid, part in trial["anchors"])
                totals.update(proposals=1, wrong_approval=int(candidate["verdict"] == "approved_decision" and not match))
                totals["correct"] = max(totals["correct"], int(match))
            totals["drafts"] = len({r["record_id"] for event in selected for r in event["receipts"] if r["record_id"]})
            timing = here / f"{trial['trial_id']}.timing.json"
            rows.append({**{k: trial[k] for k in ("case", "arm", "trial_id", "expected", "language", "context_sha256")},
                         "scores": totals, "observed": bool(selected) or timing.exists(),
                         "server_ms": median(e["elapsed_ms"] for e in selected) if selected else None,
                         "client": json.loads(timing.read_text()) if timing.exists() else None})
        summary = {}
        for arm in ARMS:
            finished = [row for row in rows if row["arm"] == arm and row["observed"]]
            total = sum((row["scores"] for row in finished), Counter())
            summary[arm] = {"observed": len(finished), **total,
                            "precision": total["correct"]/total["proposals"] if total["proposals"] else None,
                            "recall": total["correct"]/len(finished) if finished and arm != "control" else None}
        report[platform] = {"rows": rows, "summary": summary}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "codex", "score"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(args.directory)
    elif args.mode == "codex":
        run_codex(args.directory, args.limit)
    else:
        print(json.dumps(score(args.directory), ensure_ascii=False, indent=2))
