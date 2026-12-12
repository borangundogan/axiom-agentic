"""Operator CLI and narrow, opt-in adapters for project-local Codex hooks."""

import argparse
import json
from pathlib import Path
import shlex
import sys
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import ValidationError

from .engine import MemoryEngine
from .memory_events import Event, MAX_EVENT_BYTES, Policy, Profile
from .memory_extraction import stop_events
from .memory_manager import MemoryManager
from .memory_retention import RetentionInventory, retain
from .memory_review import pending, show
from .models import ReviewBatch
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
    commands.add_parser("review-list", help="group pending drafts in one project").add_argument("--project", required=True)
    preview = commands.add_parser("review-show", help="compare one draft with its selected source and history")
    preview.add_argument("--project", required=True)
    preview.add_argument("id", type=UUID)
    batch = commands.add_parser("review-batch", help="apply an owner-authored exact-revision decision file")
    batch.add_argument("--project", required=True)
    batch.add_argument("file", type=Path)
    batch.add_argument("--reviewer", default="owner")
    retention = commands.add_parser("retention", help="preview eligible ignored events, or apply an inspected inventory")
    retention.add_argument("--project", required=True)
    retention.add_argument("--apply", type=Path)
    for name in ("codex-hook", "codex-stop", "hook-config"):
        command = commands.add_parser(name)
        command.add_argument("--route", required=True)
        command.add_argument("--cwd", type=Path, required=True)
        command.add_argument("--scope", choices=("synthetic", "real"), default="synthetic")
        if name == "hook-config":
            command.add_argument("--event", choices=("prompt", "stop"), default="prompt")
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
                is_stop = args.event == "stop"
                workspace = args.cwd.resolve()
                if is_stop:
                    policy = manager._policy()
                    profile = policy.routes.get(args.route)
                    if (profile is None or not profile.enabled or profile.scope != args.scope
                            or "codex-stop" not in profile.origins or profile.stop_workspace != workspace
                            or (args.scope == "real" and not policy.real_data_enabled)):
                        raise AxiomError("Stop requires an enabled route and exact project workspace")
                command += ["codex-stop" if is_stop else "codex-hook", "--route", args.route,
                            "--cwd", str(workspace), "--scope", args.scope]
                result = {"hooks": {"Stop" if is_stop else "UserPromptSubmit": [{"hooks": [
                    {"type": "command", "command": shlex.join(command), "timeout": 30}
                ]}]}}
            elif args.command in {"codex-hook", "codex-stop"}:
                raw = sys.stdin.buffer.read(HOOK_LIMIT + 1)
                if len(raw) > HOOK_LIMIT:
                    raise AxiomError("hook input exceeds the limit")
                envelope = json.loads(raw)
                if args.command == "codex-stop":
                    events = stop_events(envelope, args.cwd, args.route, args.scope, settings.vault_id)
                else:
                    event = codex_event(envelope, args.cwd, args.route, args.scope, settings.vault_id)
                    events = (event,) if event is not None else ()
                for event in events:
                    manager.enqueue(event)
                for event in events:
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
            elif args.command == "review-list":
                result = pending(manager, args.project)
            elif args.command == "review-show":
                result = show(manager, args.project, args.id)
            elif args.command == "review-batch":
                batch = ReviewBatch.model_validate_json(read_limited(args.file, 100_000))
                if batch.project != args.project:
                    raise AxiomError("review batch does not match the selected project")
                result = [{"path": hit.path, "memory": hit.memory}
                          for hit in manager.engine.review_batch(batch, reviewer=args.reviewer)]
            elif args.command == "retention":
                inventory = RetentionInventory.model_validate_json(read_limited(args.apply, 180_000)) if args.apply else None
                result = retain(manager, args.project, inventory)
            elif args.command in {"pause", "resume"}:
                manager.set_paused(args.command == "pause")
                result = manager.status()
            else:
                result = manager.status()
        print(json.dumps(_payload(result), indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as err:
        if args.command in {"codex-hook", "codex-stop"}:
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
