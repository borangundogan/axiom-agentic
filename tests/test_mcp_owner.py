import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID

from axiom.mcp_server import load_server, stage_proposal


def setup_proposal(local, tmp_path):
    owner, config = local
    policy_path = tmp_path / "policy.json"
    state = tmp_path / "service-state"
    policy_path.write_text(json.dumps({
        "schema_version": 1, "config": str(config), "vault_id": str(owner.settings.vault_id),
        "state": str(state), "projects": {"demo": {"propose": True}},
    }))
    policy, _ = load_server(policy_path)
    receipt = stage_proposal(policy, "demo", "Review rehearsal", "Synthetic answer CERULEAN-22.")

    def invoke(verb, identifier, *args, status=0):
        executable = Path(sys.executable).parent / "axiom-mcp-review"
        done = subprocess.run(
            [executable, "--policy", policy_path, "--project", "demo", verb, identifier, *args],
            text=True, capture_output=True, check=False,
        )
        assert done.returncode == status, done.stderr
        return json.loads(done.stdout) if done.stdout else done.stderr

    return owner, policy_path, state, str(receipt.proposal_id), invoke


def test_owner_cli_rejects_an_edited_draft_even_at_the_same_revision(local, tmp_path):
    engine, policy_path, _, identifier, invoke = setup_proposal(local, tmp_path)
    preview = invoke("inspect", identifier)
    row = engine.get_memory("demo", UUID(preview["record_id"]))
    path = engine.vault / row.path
    path.write_text(path.read_text().replace("CERULEAN-22", "ALTERED-29"))
    denied = invoke(
        "approve", preview["record_id"], "--revision", "1", "--sha256", preview["sha256"],
        "--reviewer", "owner", "--disclose", status=2,
    )
    assert "draft digest changed" in denied
    assert engine.get_memory("demo", UUID(preview["record_id"])).memory.lifecycle == "draft"
    assert not json.loads(policy_path.read_bytes())["projects"]["demo"].get("disclose")


def test_owner_cli_needs_separate_consent_and_can_retry_disclosure(local, tmp_path):
    engine, policy_path, _, identifier, invoke = setup_proposal(local, tmp_path)
    preview = invoke("inspect", identifier)
    assert invoke("inspect", identifier) == preview
    args = ("--revision", str(preview["revision"]), "--sha256", preview["sha256"])
    receipt = invoke("approve", preview["record_id"], *args, "--reviewer", "owner")
    record_id = receipt["record_id"]
    assert receipt["revision"] == 2 and not receipt["disclosure_granted"]
    assert engine.get_memory("demo", UUID(record_id)).memory.lifecycle == "active"
    assert not json.loads(policy_path.read_bytes())["projects"]["demo"].get("disclose")
    assert "exact active revision and digest" in invoke("disclose", record_id, *args, status=2)
    authorized = invoke("disclose", record_id, "--revision", "2", "--sha256", receipt["sha256"])
    assert authorized["disclosure_granted"] and authorized["restart_mcp_clients"]
    assert json.loads(policy_path.read_bytes())["projects"]["demo"]["disclose"][record_id] == receipt["sha256"]
    assert invoke("disclose", record_id, "--revision", "2", "--sha256", receipt["sha256"]) == authorized


def test_owner_cli_approves_and_discloses_when_explicit_and_refuses_tampered_packets(local, tmp_path):
    _, policy_path, state, identifier, invoke = setup_proposal(local, tmp_path)
    packet = state / "proposals" / "demo" / f"{identifier}.json"
    original = packet.read_text()
    packet.write_text(original.replace("CERULEAN-22", "ALTERED-29"))
    assert "queued content" in invoke("inspect", identifier, status=2)
    packet.write_text(original)
    preview = invoke("inspect", identifier)
    result = invoke("approve", preview["record_id"], "--revision", "1", "--sha256", preview["sha256"],
                    "--reviewer", "owner", "--disclose")
    assert result["revision"] == 2 and result["disclosure_granted"]
    assert json.loads(policy_path.read_bytes())["projects"]["demo"]["disclose"][result["record_id"]] == result["sha256"]
