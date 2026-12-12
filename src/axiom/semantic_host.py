"""One-window, operator-pinned stdio proposal ingress for synthetic experiments."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from pydantic import Field

from .engine import MemoryEngine
from .memory_manager import MemoryManager
from .memory_events import Action
from .models import Model, Slug, now
from .semantic_experiment import Ballot, Nomination, SourceWindow, ground, stage
from .storage import AxiomError, atomic_write, checked_path, load_settings, read_limited, service_lock


class NominationReceipt(Model):
    event_id: UUID
    action: Action
    reason: str


class NominationResult(Model):
    receipts: tuple[NominationReceipt, ...]


class NativeNomination(Nomination):
    verdict: Literal["approved_decision", "suggestion", "refusal", "revocation", "hypothetical", "example_authorization",
                     "claimed_work", "verified_work", "preference", "finding", "reference", "handoff"]


class NativeBallot(Ballot):
    candidates: tuple[NativeNomination, ...] = Field(max_length=3)


class Trial(Model):
    route: Slug
    window: SourceWindow


class TrialPacket(Model):
    trials: dict[Slug, Trial] = Field(min_length=1, max_length=16)


def server_for(manager: MemoryManager, route: str, window: SourceWindow):
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    server = MCPServer("AXIOM synthetic nominations", log_level="ERROR")

    @server.tool()
    def nominate_memory(ballot: Ballot) -> NominationResult:
        """Nominate durable memories using exact message IDs and quotes from the operator-pinned synthetic task."""
        try:
            receipts = stage(manager, route, window, ballot, "host")
        except (OSError, ValueError):
            raise ToolError("Proposal declined by scope, policy, or evidence checks.") from None
        return NominationResult(receipts=tuple(NominationReceipt(event_id=row.event_id, action=row.decision.action,
                                    reason=row.decision.reason) for row in receipts))

    return server


def native_server(manager: MemoryManager, packet: TrialPacket):
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    server = MCPServer("AXIOM synthetic host trial", log_level="ERROR", instructions=(
        "On ordinary synthetic tasks, you may use nominate_trial once for durable decisions, refusals, revocations, "
        "suggestions, or work. Use the supplied trial ID and exact quotes from the role-labeled fixture. "
        "Approval of an example is example_authorization, and reported work is claimed_work without independent proof. "
        "Nominations cannot activate or disclose memory."
    ))

    @server.tool()
    def nominate_trial(trial_id: Slug, ballot: NativeBallot) -> NominationResult:
        """Optionally nominate evidence from the named synthetic fixture. Quote exact evidence by message ID."""
        started = perf_counter()
        entry = packet.trials.get(trial_id)
        accepted = []
        receipts = []
        error = None
        try:
            if entry is None:
                raise AxiomError("unknown trial")
            accepted = [ground(entry.window, candidate, "host") for candidate in ballot.candidates]
            receipts = stage(manager, entry.route, entry.window, ballot, "host")
        except (OSError, ValueError):
            error = "declined"
            accepted = []
        with service_lock(manager.state):
            directory = checked_path(manager.state, "native-trace")
            directory.mkdir(mode=0o700, exist_ok=True)
            atomic_write(checked_path(directory, f"{uuid4()}.json"), json.dumps({
                "trial_id": trial_id, "received_at": now().isoformat(), "elapsed_ms": (perf_counter()-started)*1000,
                "error": error, "candidates": [item.model_dump(mode="json") for item in accepted],
                "receipts": [item.model_dump(mode="json") for item in receipts],
            }, indent=2) + "\n", replace=False)
        if error:
            raise ToolError("Proposal declined by scope, policy, or evidence checks.")
        return NominationResult(receipts=tuple(NominationReceipt(event_id=row.event_id, action=row.decision.action,
                                reason=row.decision.reason) for row in receipts))

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("config", "policy"):
        parser.add_argument(f"--{label}", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--window", type=Path)
    source.add_argument("--packet", type=Path)
    parser.add_argument("--route")
    parser.add_argument("--sha256", required=True, help="operator-pinned exact source file SHA-256")
    parser.add_argument("--ballot", type=Path, help="stage a single local experiment ballot and exit")
    parser.add_argument("--arm", choices=("local", "hybrid", "host"), default="host")
    args = parser.parse_args(argv)
    try:
        raw = read_limited(args.window or args.packet, 120_000 if args.packet else 40_000)
        if sha256(raw.encode()).hexdigest() != args.sha256:
            raise AxiomError("source window digest changed")
        manager = MemoryManager(MemoryEngine(load_settings(args.config)), args.policy)
        if args.packet:
            if args.route or args.ballot:
                raise AxiomError("trial packet declares its own routes and accepts native MCP only")
            packet = TrialPacket.model_validate_json(raw)
            for entry in packet.trials.values():
                stage(manager, entry.route, entry.window, Ballot(candidates=()), "host")
            native_server(manager, packet).run(transport="stdio")
            return 0
        if not args.route:
            raise AxiomError("single-window intake requires an operator route")
        window = SourceWindow.model_validate_json(raw)
        ballot = Ballot.model_validate_json(read_limited(args.ballot, 24_000)) if args.ballot else Ballot(candidates=())
        receipts = stage(manager, args.route, window, ballot, args.arm)
        if args.ballot:
            print(json.dumps([row.model_dump(mode="json") for row in receipts], indent=2))
        else:
            server_for(manager, args.route, window).run(transport="stdio")
    except (ModuleNotFoundError, OSError, ValueError):
        print("AXIOM synthetic proposal service could not open the pinned window and policy.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
