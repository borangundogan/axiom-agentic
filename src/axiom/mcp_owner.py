"""Operator-only review and disclosure commands for staged MCP proposals."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import UUID

from pydantic import TypeAdapter

from .engine import MemoryEngine
from .mcp_server import (
    Digest, MAX_POLICY_BYTES, MAX_PROPOSAL_BYTES, ProposalBody, ServerPolicy,
    load_server, proposal_session,
)
from .models import Lifecycle, SessionUpdate
from .storage import AxiomError, atomic_write, checked_path, encode_memory, load_settings, read_limited, service_lock


def inspect_proposal(policy: ServerPolicy, owner: MemoryEngine, project: str, identifier: UUID) -> dict:
    with service_lock(policy.state):
        packet = checked_path(policy.state, "proposals", project, f"{identifier}.json")
        session = SessionUpdate.model_validate_json(read_limited(packet, MAX_PROPOSAL_BYTES))
        if len(session.items) != 1 or session.session_id != identifier:
            raise AxiomError("proposal does not match its queued identity")
        item = session.items[0]
        body = TypeAdapter(ProposalBody).validate_python(item.content)
        if proposal_session(policy.vault_id, project, item.title, body) != session:
            raise AxiomError("proposal does not match its queued content")
    imported, = owner.import_session(session)
    return review_details(owner, project, imported.memory.id)


def review_details(owner: MemoryEngine, project: str, record_id: UUID) -> dict:
    hit, digest = owner.review_snapshot(project, record_id)
    row = hit.memory
    if row.source != "session" or row.originating_agent != "axiom-mcp":
        raise AxiomError("the owner workflow accepts only imported MCP proposals")
    return {
        "project": project, "record_id": str(row.id), "revision": row.revision, "sha256": digest,
        "lifecycle": row.lifecycle.value, "title": row.title, "content": row.content,
    }


def disclose_revision(
    policy_path: Path, policy: ServerPolicy, owner: MemoryEngine, project: str, record_id: UUID,
    revision: int, digest: str,
) -> None:
    with service_lock(policy.state):
        raw = read_limited(policy_path, MAX_POLICY_BYTES)
        updated = ServerPolicy.model_validate_json(raw)
        if (updated.config, updated.vault_id, updated.state) != (policy.config, policy.vault_id, policy.state):
            raise AxiomError("server binding changed, review the policy before granting disclosure")
        grant = updated.projects.get(project)
        if grant is None:
            raise AxiomError("project grant was removed")
        details = review_details(owner, project, record_id)
        if (details["lifecycle"], details["revision"], details["sha256"]) != (Lifecycle.ACTIVE, revision, digest):
            raise AxiomError("disclosure requires the exact active revision and digest")
        if grant.disclose.get(record_id) == digest:
            return
        document = updated.model_dump(mode="json")
        document["projects"][project]["disclose"][str(record_id)] = digest
        revised = ServerPolicy.model_validate(document).model_dump_json(indent=2) + "\n"
        if len(revised.encode()) > MAX_POLICY_BYTES:
            raise AxiomError("the updated disclosure policy exceeds its size limit")
        if read_limited(policy_path, MAX_POLICY_BYTES) != raw:
            raise AxiomError("disclosure policy changed, retry after reviewing it")
        atomic_write(policy_path, revised)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Review MCP proposals in an owner terminal.")
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--project", required=True)
    actions = parser.add_subparsers(dest="action", required=True)
    inspect = actions.add_parser("inspect", help="import a queued packet and display its draft digest")
    inspect.add_argument("proposal_id", type=UUID)
    for name in ("approve", "disclose"):
        command = actions.add_parser(name)
        command.add_argument("record_id", type=UUID)
        command.add_argument("--revision", type=int, required=True)
        command.add_argument("--sha256", required=True)
        if name == "approve":
            command.add_argument("--reviewer", required=True)
            command.add_argument("--disclose", action="store_true", help="also consent to hosted disclosure")
    args = parser.parse_args()
    policy_path = args.policy.expanduser()
    result = None
    try:
        policy, _ = load_server(policy_path)
        owner = MemoryEngine(load_settings(policy.config))
        if args.project not in policy.projects:
            raise AxiomError("project access is not granted")
        if args.action == "inspect":
            result = inspect_proposal(policy, owner, args.project, args.proposal_id)
        else:
            digest = TypeAdapter(Digest).validate_python(args.sha256)
            if args.action == "approve":
                review_details(owner, args.project, args.record_id)
                hit = owner.review(
                    args.project, args.record_id, approve=True, reviewer=args.reviewer,
                    expected_revision=args.revision, expected_sha256=digest,
                )
                digest = sha256(encode_memory(hit.memory).encode()).hexdigest()
                args.revision = hit.memory.revision
            result = {
                "record_id": str(args.record_id), "revision": args.revision, "sha256": digest,
                "disclosure_granted": False,
            }
            if args.action == "disclose" or args.disclose:
                disclose_revision(policy_path, policy, owner, args.project, args.record_id, args.revision, digest)
                result["disclosure_granted"] = True
                result["restart_mcp_clients"] = True
    except (OSError, ValueError) as err:
        if result is not None and args.action == "approve":
            print(json.dumps(result, indent=2))
            print("The approved revision is active. Review its digest and retry with disclose.", file=sys.stderr)
        if isinstance(err, AxiomError):
            print(f"axiom-mcp-review: {err}", file=sys.stderr)
        else:
            print("axiom-mcp-review: invalid or unavailable local review data", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
