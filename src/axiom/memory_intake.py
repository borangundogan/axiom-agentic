"""Operator CLI and narrow, opt-in adapter for the Codex UserPromptSubmit hook."""

import argparse
import json
from pathlib import Path
import shlex
import sys
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ValidationError

from .engine import MemoryEngine
from .memory_events import Event, MAX_EVENT_BYTES, Policy, Profile
from .memory_manager import MemoryManager
from .semantic import E5Encoder
from .storage import AxiomError, load_settings, read_limited


HOOK_LIMIT = 128_000
MARKER = "AXIOM SAVE "


def _arguments():
    parser = argparse.ArgumentParser(prog="axiom-events", description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--policy", type=Path, help="owner-controlled event policy JSON")
    parser.add_argument("--embedding-model", type=Path, help="existing local E5 directory for opted-in duplicate checks")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("policy-template", help="print disabled project profiles")
    commands.add_parser("status", help="list queue IDs without event content")
    commands.add_parser("pause", help="pause both intake and processing")
    commands.add_parser("resume", help="clear the pause marker for already enabled routes")
    enqueue = commands.add_parser("enqueue")
    enqueue.add_argument("file", type=Path, help="explicit local event file")
    inspect = commands.add_parser("inspect", help="show original event, plan and receipt locally")
    inspect.add_argument("id", type=UUID)
    process = commands.add_parser("process", help="drain an event batch and exit")
    process.add_argument("--limit", type=int, default=20, choices=range(1, 101), metavar="1–100")
    process.add_argument("--id", type=UUID)
    for name in ("codex-hook", "hook-config"):
        command = commands.add_parser(name)
        command.add_argument("--route", required=True)
        command.add_argument("--cwd", type=Path, required=True)
        command.add_argument("--scope", choices=("synthetic", "real"), default="synthetic")
    return parser


def policy_template(vault_id):
    return Policy(vault_id=vault_id, routes={
        "axiom": Profile(project="axiom", domain="architecture", automatic=("procedure", "reference")),
        "cernia": Profile(project="cernia", domain="product", automatic=("reference",)),
        "academic": Profile(project="academic", domain="research", automatic=("reference",)),
        "engineering": Profile(project="engineering", domain="systems", automatic=("procedure",)),
        "personal": Profile(project="personal", domain="personal"),
    })


def codex_event(envelope, cwd, route, scope, vault_id):
    if not isinstance(envelope, dict) or envelope.get("hook_event_name") != "UserPromptSubmit":
        return None
    prompt = envelope.get("prompt")
    if not isinstance(prompt, str) or not prompt.startswith(MARKER):
        return None
    if not isinstance(envelope.get("cwd"), str) or Path(envelope["cwd"]).resolve() != cwd.resolve():
        return None
    session = UUID(envelope["session_id"])
    turn = UUID(envelope["turn_id"])
    subject, newline, content = prompt[len(MARKER):].partition("\n")
    if not newline:
        raise AxiomError("use a marker title followed by the selected excerpt on a new line")
    locator = f"codex:{session}/{turn}"
    return Event(id=uuid5(NAMESPACE_URL, f"{vault_id}:{route}:{locator}"), route=route, origin="codex-prompt",
                 scope=scope, locator=locator, title=subject, content=content)


def _semantic(path):
    encoder = None

    def score(event, records):
        nonlocal encoder
        if encoder is None:
            encoder = E5Encoder(path)
        query = f"{event.title}\n{event.content}"
        documents = [f"{row.title}\n{row.content}" for row in records]
        vector = encoder.encode([query], prefix="query")[0]
        values = encoder.encode(documents, prefix="passage") @ vector
        tokens = sum(sum(encoder.tokenizer.encode(f"{prefix}: {text}").attention_mask)
                     for prefix, text in [("query", query), *(("passage", text) for text in documents)])
        return values.tolist(), 2, tokens

    return score


def _payload(value):
    if isinstance(value, list):
        return [_payload(row) for row in value]
    if isinstance(value, dict):
        return {key: _payload(row) for key, row in value.items()}
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else value


def main(argv=None):
    args = _arguments().parse_args(argv)
    try:
        settings = load_settings(args.config.expanduser())
        if args.command == "policy-template":
            result = policy_template(settings.vault_id)
        else:
            if args.policy is None:
                raise AxiomError("select an explicit --policy file")
            manager = MemoryManager(MemoryEngine(settings), args.policy.expanduser().absolute(),
                                    score_duplicates=_semantic(args.embedding_model.expanduser())
                                    if args.embedding_model else None)
            if args.command == "hook-config":
                command = [str(Path(sys.executable).absolute()), "-m", "axiom.memory_intake",
                           "--config", str(args.config.expanduser().absolute()),
                           "--policy", str(args.policy.expanduser().absolute())]
                if args.embedding_model:
                    command += ["--embedding-model", str(args.embedding_model.expanduser().absolute())]
                command += ["codex-hook", "--route", args.route, "--cwd", str(args.cwd.resolve()), "--scope", args.scope]
                result = {"hooks": {"UserPromptSubmit": [{"hooks": [
                    {"type": "command", "command": shlex.join(command), "timeout": 30}
                ]}]}}
            elif args.command == "codex-hook":
                raw = sys.stdin.buffer.read(HOOK_LIMIT + 1)
                if len(raw) > HOOK_LIMIT:
                    raise AxiomError("hook input exceeds the limit")
                event = codex_event(json.loads(raw), args.cwd, args.route, args.scope, settings.vault_id)
                if event is not None:
                    manager.enqueue(event)
                    manager.process(event_id=event.id)
                return 0
            elif args.command == "enqueue":
                event = Event.model_validate_json(read_limited(args.file, MAX_EVENT_BYTES))
                queued = manager.enqueue(event)
                result = {"event_id": str(event.id), "project": queued.project, "sha256": queued.digest}
            elif args.command == "process":
                result = manager.process(limit=args.limit, event_id=args.id)
            elif args.command == "inspect":
                result = manager.inspect(args.id)
            elif args.command in {"pause", "resume"}:
                manager.set_paused(args.command == "pause")
                result = manager.status()
            else:
                result = manager.status()
        print(json.dumps(_payload(result), indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as err:
        if args.command == "codex-hook":
            # Exit 2 would block a Codex prompt. Intake failures should affect only local memory.
            print("AXIOM event intake skipped or retained for local recovery.", file=sys.stderr)
            return 1
        if isinstance(err, ValidationError):
            print("AXIOM event input or policy rejected. Inspect local status for retained events.", file=sys.stderr)
        else:
            print(f"AXIOM events: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
