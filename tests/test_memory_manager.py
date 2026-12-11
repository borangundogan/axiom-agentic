from datetime import timedelta
import json
from uuid import uuid4

import pytest

from axiom.memory_events import Event, Policy, Profile
from axiom.memory_intake import codex_event, policy_template
from axiom.memory_manager import MemoryManager
from axiom.models import Filters, Lifecycle, Verification, now
from axiom.storage import AxiomError
from test_mcp import write_policy
from axiom.mcp_server import load_server


@pytest.fixture
def worker(local, tmp_path):
    engine, config = local
    path = tmp_path / "events-policy.json"
    policy = Policy(vault_id=engine.settings.vault_id, routes={
        "engineering": Profile(project="demo", domain="engineering", enabled=True,
                               automatic=("procedure", "reference"), origins=("owner-selection", "codex-prompt")),
    })
    path.write_text(policy.model_dump_json())
    return MemoryManager(engine, path), config, policy


def event(title="Procedure: Quartz backup", content="Use two checksums for archive restore.", **fields):
    identifier = uuid4()
    return Event(**{"id": identifier, "route": "engineering", "origin": "owner-selection", "scope": "synthetic",
                    "locator": f"fixture:{identifier}", "title": title, "content": content, **fields})


def deliver(manager, item):
    manager.enqueue(item)
    receipt, = manager.process(event_id=item.id)
    return receipt


def test_automatic_activation_idempotency_and_disclosure(worker, tmp_path):
    manager, config, _ = worker
    item = event()
    result = deliver(manager, item)
    assert result.decision.action == "local-save" and result.revision == 2
    assert deliver(manager, item) == result
    with pytest.raises(AxiomError, match="different content"):
        manager.enqueue(item.model_copy(update={"content": "A changed record with the same event ID."}))
    row, = manager.engine.export_memories("demo")
    assert row.memory.source_session == item.id and row.memory.verification == Verification.UNVERIFIED
    assert manager.inspect(item.id)["intake"].event.locator == item.locator
    policy_path = tmp_path / "mcp.json"
    write_policy(policy_path, manager.engine, config, {"demo": {}})
    policy, hosted = load_server(policy_path)
    packet = hosted.build_disclosed_context(Filters(project="demo"), "quartz checksums", budget=400,
                                             approved=policy.projects["demo"].disclose)
    assert "two checksums" not in packet
    assert deliver(manager, event("Reference: retitled copy", item.content)).decision.reason == "exact-duplicate"


def test_review_conflicts_and_out_of_order_events(worker):
    manager, _, _ = worker
    initial = deliver(manager, event(content="Use 2 copies.", source_at=now() - timedelta(days=2)))
    newer = deliver(manager, event(content="Use 3 copies in staging only.", source_at=now() - timedelta(days=1)))
    older = deliver(manager, event(content="Use 1 copy.", source_at=now() - timedelta(days=3)))
    assert newer.decision.reason == "conflict" and newer.decision.supersedes == initial.record_id
    assert older.decision.reason == "out-of-order" and older.decision.supersedes is None
    assert manager.engine.get_memory("demo", initial.record_id).memory.lifecycle == Lifecycle.ACTIVE
    snap, digest = manager.engine.review_snapshot("demo", newer.record_id)
    manager.engine.review("demo", newer.record_id, approve=True, reviewer="owner",
                          expected_revision=snap.memory.revision, expected_sha256=digest, verification=Verification.CONFIRMED)
    assert manager.engine.get_memory("demo", initial.record_id).memory.lifecycle == Lifecycle.SUPERSEDED


def test_recovery_after_write_and_after_revocation(worker, monkeypatch):
    manager, _, policy = worker
    item = event()
    original = manager._put

    def interrupt(area, key, value):
        if area == "receipts":
            raise RuntimeError("simulated failure committing receipt")
        original(area, key, value)

    monkeypatch.setattr(manager, "_put", interrupt)
    with pytest.raises(RuntimeError, match="simulated"):
        deliver(manager, item)
    resumed = MemoryManager(manager.engine, manager.policy_path)
    receipt, = resumed.process()
    assert receipt.decision.action == "local-save" and receipt.revision == 2
    assert len(manager.engine.export_memories("demo")) == 1

    pending = event("Reference: Jupiter indexing", "Record the frozen schema in the appendix.")
    resumed.enqueue(pending)
    original_review = manager.engine.review

    def crash(*args, **kwargs):
        raise RuntimeError("simulated failure before activation")

    monkeypatch.setattr(manager.engine, "review", crash)
    with pytest.raises(RuntimeError, match="simulated"):
        resumed.process()
    plan_path = manager.state / "plans" / f"{pending.id}.json"
    original_plan = plan_path.read_text()
    tampered_plan = json.loads(original_plan)
    tampered_plan["bundle"]["project"] = "foreign"
    plan_path.write_text(json.dumps(tampered_plan))
    with pytest.raises(AxiomError, match="plan does not match"):
        resumed.process()
    assert not manager.engine.export_memories("foreign", lifecycle=None)
    plan_path.write_text(original_plan)
    disabled = policy.routes["engineering"].model_copy(update={"enabled": False})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"engineering": disabled}}).model_dump_json())
    monkeypatch.setattr(manager.engine, "review", original_review)
    receipt, = resumed.process()
    assert receipt.decision.reason == "policy-revoked"
    assert resumed.engine.get_memory("demo", receipt.record_id).memory.lifecycle == Lifecycle.DRAFT


def test_sensitive_unknown_and_real_routes_and_pause(worker):
    manager, _, _ = worker
    assert deliver(manager, event(content="Ask for the account password in person.")).decision.reason == "sensitive"
    assert deliver(manager, event("Unclear", "Some notes might be relevant.")).decision.reason == "uncertain"
    assert deliver(manager, event("Miscellaneous", "Thanks!")).decision.reason == "routine"
    assert not manager.engine.export_memories("demo")
    with pytest.raises(AxiomError, match="disabled"):
        manager.enqueue(event(scope="real"))
    manager.set_paused(True)
    with pytest.raises(AxiomError, match="paused"):
        manager.enqueue(event())
    assert manager.process() == []
    assert manager.status()["paused"]
    manager.set_paused(False)
    assert deliver(manager, event()).decision.action == "local-save"


def test_semantic_review_is_project_bounded(worker, record):
    manager, _, policy = worker
    target = manager.engine.create_memory("demo", record("Quartz backups", "Store cold snapshots offsite."))
    manager.engine.create_memory("foreign", record("Quartz storage", "OTHER-PROJECT-CANARY"))
    enabled = policy.routes["engineering"].model_copy(update={"semantic_duplicates": True})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"engineering": enabled}}).model_dump_json())

    def synthetic_score(item, candidates):
        assert [row.id for row in candidates] == [target.memory.id]
        return [.95], 2, 60

    item = event("Procedure: Quartz snapshots", "Keep recovery replicas in a separate location.")
    receipt = deliver(MemoryManager(manager.engine, manager.policy_path, score_duplicates=synthetic_score), item)
    assert receipt.decision.reason == "semantic-overlap" and receipt.decision.action == "review"
    assert receipt.decision.model_calls == 2 and receipt.decision.model_tokens == 60


def test_hook_uses_only_marked_prompt_and_bound_cwd(worker, tmp_path):
    manager, _, _ = worker
    vault_id = manager.engine.settings.vault_id
    payload = {"hook_event_name": "UserPromptSubmit", "cwd": str(tmp_path), "session_id": str(uuid4()),
               "turn_id": str(uuid4()), "prompt": "AXIOM SAVE Reference: Demo\nA synthetic source.",
               "transcript_path": "/unavailable/do-not-open.jsonl"}
    first = codex_event(payload, tmp_path, "engineering", "synthetic", vault_id)
    assert first == codex_event(payload, tmp_path, "engineering", "synthetic", vault_id)
    assert first.title == "Reference: Demo" and first.content == "A synthetic source."
    assert codex_event(payload, tmp_path / "different", "engineering", "synthetic", vault_id) is None
    assert codex_event(payload | {"prompt": "regular prompt"}, tmp_path, "engineering", "synthetic", vault_id) is None
    template = policy_template(vault_id)
    assert not template.real_data_enabled and len(template.routes) == 5
    assert not any(profile.enabled for profile in template.routes.values())


def test_daily_limit_and_exact_policy_routing_are_enforced(worker):
    manager, _, policy = worker
    profile = policy.routes["engineering"].model_copy(update={"daily_auto_limit": 1})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"engineering": profile}}).model_dump_json())
    assert deliver(manager, event()).decision.action == "local-save"
    later = event("Reference: a second topic", "Use the dated synthetic rehearsal appendix.")
    limited = deliver(manager, later)
    assert limited.decision.action == "review"
    assert manager.engine.get_memory("demo", limited.record_id).memory.lifecycle == Lifecycle.DRAFT
    next_event = event("Reference: Bound route", "The routing evidence belongs in its original project.")
    manager.enqueue(next_event)
    rerouted = profile.model_copy(update={"project": "another-project"})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"engineering": rerouted}}).model_dump_json())
    receipt, = manager.process(event_id=next_event.id)
    assert receipt.decision.reason == "policy-revoked" and receipt.record_id is None
    assert not manager.engine.export_memories("another-project", lifecycle=None)


def test_changed_queue_body_is_rejected_before_publication(worker):
    manager, _, _ = worker
    item = event()
    manager.enqueue(item)
    path = manager.state / "events" / f"{item.id}.json"
    queued = json.loads(path.read_text())
    queued["event"]["content"] = "Altered after intake."
    path.write_text(json.dumps(queued))
    with pytest.raises(AxiomError, match="digest changed"):
        manager.process(event_id=item.id)
    assert not manager.engine.export_memories("demo", lifecycle=None)
