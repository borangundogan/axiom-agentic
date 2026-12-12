"""One-window, operator-pinned stdio proposal ingress for synthetic experiments."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import UUID

from .engine import MemoryEngine
from .memory_manager import MemoryManager
from .memory_events import Action
from .models import Model
from .semantic_experiment import Ballot, SourceWindow, stage
from .storage import AxiomError, load_settings, read_limited


class NominationReceipt(Model):
    event_id: UUID
    action: Action
    reason: str


class NominationResult(Model):
    receipts: tuple[NominationReceipt, ...]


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("config", "policy", "window"):
        parser.add_argument(f"--{label}", type=Path, required=True)
    parser.add_argument("--route", required=True)
    parser.add_argument("--sha256", required=True, help="operator-pinned exact window file SHA-256")
    parser.add_argument("--ballot", type=Path, help="stage a single local experiment ballot and exit")
    parser.add_argument("--arm", choices=("local", "hybrid", "host"), default="host")
    args = parser.parse_args(argv)
    try:
        raw = read_limited(args.window, 40_000)
        if sha256(raw.encode()).hexdigest() != args.sha256:
            raise AxiomError("source window digest changed")
        window = SourceWindow.model_validate_json(raw)
        manager = MemoryManager(MemoryEngine(load_settings(args.config)), args.policy)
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
