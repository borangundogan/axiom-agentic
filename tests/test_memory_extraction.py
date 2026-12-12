from datetime import timedelta
from hashlib import sha256
import json
from uuid import UUID, uuid4

import pytest

from axiom import memory_retention
from axiom.mcp_server import load_server
from axiom.memory_events import Event, Policy, Profile, Tombstone
from axiom.memory_extraction import extract, stop_events
from axiom.memory_manager import MemoryManager
from axiom.memory_retention import retain
from axiom.memory_review import pending, show
from axiom.models import Filters, Lifecycle, ReviewBatch, SessionItem, SessionUpdate, Verification, now
from axiom.storage import AxiomError
from test_mcp import write_policy


FINAL = ("Thanks for the context.\n\nWe agreed to keep the deterministic worker.\n\n"
         "Implemented the retry marker. The test suite passed.\n"
         "It applies only to staging.\n\n## Examples\n\nMerged the example. 20 tests passed.")


@pytest.fixture
def intake(local, tmp_path):
    engine, config = local
    workspace = tmp_path.resolve()
    profile = Profile(project="demo", domain="architecture", enabled=True, stop_workspace=workspace,
                      origins=("codex-stop", "owner-selection"), automatic=("procedure",), ignored_retention_days=1)
    policy_path = workspace / "extraction-policy.json"
    policy = Policy(vault_id=engine.settings.vault_id, routes={"axiom": profile})
    policy_path.write_text(policy.model_dump_json())
    write_policy(workspace / "extraction-mcp.json", engine, config, {"demo": {}})
    envelope = {"hook_event_name": "Stop", "cwd": str(workspace), "session_id": str(uuid4()), "turn_id": str(uuid4()),
                "stop_hook_active": False, "last_assistant_message": FINAL, "transcript_path": "/never/open-this"}
    return MemoryManager(engine, policy_path), workspace, policy, envelope


def test_stop_extracts_exact_blocks_and_ignores_nonfinal_and_oversized_input(intake):
    _, workspace, policy, envelope = intake
    events = stop_events(envelope, workspace, "axiom", "synthetic", policy.vault_id)
    assert events == stop_events(envelope, workspace, "axiom", "synthetic", policy.vault_id)
    assert len(events) == 2
    assert events[0].content == "We agreed to keep the deterministic worker."
    for event in events:
        assert event.content == FINAL[event.stop.start:event.stop.end]
        assert event.stop.message_sha256 == sha256(FINAL.encode()).hexdigest()
        assert event.source_at is None
    assert not stop_events(envelope, workspace / "foreign", "axiom", "synthetic", policy.vault_id)
    for patch in ({"hook_event_name": "Interrupt"}, {"stop_hook_active": True},
                  {"last_assistant_message": FINAL + "\nThe task was interrupted."},
                  {"last_assistant_message": FINAL * 500}, {"last_assistant_message": None}):
        assert not stop_events(envelope | patch, workspace, "axiom", "synthetic", policy.vault_id)
    assert not extract("```md\nImplemented retry. 12 tests passed.\n\nMerged branch. 9 tests passed.\n```\n"
                       "\n> We decided to use two workers.\n\nTests: still running.")


def test_stop_replay_revocation_and_disclosure(intake):
    manager, workspace, policy, envelope = intake
    first, second = stop_events(envelope, workspace, "axiom", "synthetic", policy.vault_id)
    with pytest.raises(AxiomError, match="disabled"):
        manager.enqueue(first.model_copy(update={"scope": "real"}))
    manager.enqueue(second)
    receipt, = manager.process(event_id=second.id)
    assert receipt.decision.action == "review" and receipt.revision == 1
    assert manager.engine.get_memory("demo", receipt.record_id).memory.verification == Verification.UNVERIFIED
    manager.enqueue(second)
    assert manager.process(event_id=second.id) == [receipt]
    with pytest.raises(AxiomError, match="different content"):
        manager.enqueue(second.model_copy(update={"title": "Procedure: altered proposal"}))
    host_policy, hosted = load_server(workspace / "extraction-mcp.json")
    assert "retry marker" not in hosted.build_disclosed_context(Filters(project="demo"), "retry marker",
                                                                budget=800, approved=host_policy.projects["demo"].disclose)
    assert not manager.engine.export_memories("demo") and not manager.engine.export_memories("other", lifecycle=None)
    manager.enqueue(first)
    rerouted = policy.routes["axiom"].model_copy(update={"project": "other"})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"axiom": rerouted}}).model_dump_json())
    revoked, = manager.process(event_id=first.id)
    assert revoked.decision.reason == "policy-revoked" and revoked.record_id is None


def test_stop_recovers_after_draft_write_before_receipt(intake, monkeypatch):
    manager, workspace, policy, envelope = intake
    event = stop_events(envelope, workspace, "axiom", "synthetic", policy.vault_id)[0]
    manager.enqueue(event)
    write = manager._put

    def interrupt(area, event_id, value):
        if area == "receipts":
            raise RuntimeError("crash before receipt")
        return write(area, event_id, value)

    monkeypatch.setattr(manager, "_put", interrupt)
    with pytest.raises(RuntimeError, match="crash"):
        manager.process(event_id=event.id)
    old, = manager.engine.export_memories("demo", lifecycle=None)
    resumed = MemoryManager(manager.engine, manager.policy_path)
    result, = resumed.process()
    assert result.record_id == old.memory.id and result.revision == 1
    assert len(manager.engine.export_memories("demo", lifecycle=None)) == 1


def test_stop_subject_labels_link_conflicting_revision(intake):
    manager, workspace, policy, envelope = intake
    target = "Decision: Retry policy — use 2 copies during the synthetic replay."
    original, = stop_events(envelope | {"last_assistant_message": target}, workspace, "axiom", "synthetic", policy.vault_id)
    manager.enqueue(original)
    receipt, = manager.process(event_id=original.id)
    _, digest = manager.engine.review_snapshot("demo", receipt.record_id)
    active = manager.engine.review("demo", receipt.record_id, approve=True, reviewer="fixture-owner",
                                   expected_revision=1, expected_sha256=digest)
    changed = "Decision: Retry policy — use 3 copies during the synthetic replay."
    successor, = stop_events(envelope | {"last_assistant_message": changed, "turn_id": str(uuid4())},
                             workspace, "axiom", "synthetic", policy.vault_id)
    manager.enqueue(successor)
    conflict, = manager.process(event_id=successor.id)
    assert conflict.decision.reason == "conflict" and conflict.decision.supersedes is None
    compared = show(manager, "demo", conflict.record_id)
    assert compared["related"] == [active.memory] and compared["matches_intake"]


def test_group_review_shows_source_and_preflights_every_decision(intake):
    manager, workspace, policy, envelope = intake
    events = stop_events(envelope, workspace, "axiom", "synthetic", policy.vault_id)
    for event in events:
        manager.enqueue(event)
        manager.process(event_id=event.id)
    grouped = pending(manager, "demo")
    rows, = grouped["groups"].values()
    assert len(rows) == 2
    details = show(manager, "demo", UUID(rows[0]["id"]))
    assert details["matches_intake"] and details["intake"].event.stop
    assert not pending(manager, "foreign")["groups"]
    choices = [{"id": row["id"], "revision": row["revision"], "sha256": row["sha256"], "action": action}
               for row, action in zip(rows, ("approve", "reject"), strict=True)]
    valid = ReviewBatch(vault_id=policy.vault_id, project="demo", decisions=choices)
    bad_choice = choices[1] | {"sha256": "0" * 64}
    invalid = ReviewBatch(vault_id=policy.vault_id, project="demo", decisions=[choices[0], bad_choice])
    with pytest.raises(AxiomError, match="digest changed"):
        manager.engine.review_batch(invalid, reviewer="fixture-owner")
    assert len(manager.engine.review_queue("demo")) == 2
    with pytest.raises(AxiomError, match="not found"):
        manager.engine.review_batch(valid.model_copy(update={"project": "foreign"}), reviewer="fixture-owner")
    active, archived = manager.engine.review_batch(valid, reviewer="fixture-owner")
    assert active.memory.lifecycle == Lifecycle.ACTIVE and archived.memory.lifecycle == Lifecycle.ARCHIVED
    history = show(manager, "demo", active.memory.id)["history"]
    assert [row.revision for row in history] == [1, 2]
    host_policy, hosted = load_server(workspace / "extraction-mcp.json")
    assert active.memory.content not in hosted.build_disclosed_context(Filters(project="demo"), "worker retry",
                                                                       budget=800, approved=host_policy.projects["demo"].disclose)


def ignored(manager):
    event = Event(id=uuid4(), route="axiom", origin="owner-selection", scope="synthetic", locator="fixture:noise",
                  title="Routine acknowledgement", content="Thanks!")
    manager.enqueue(event)
    receipt, = manager.process(event_id=event.id)
    assert receipt.decision.action == "ignore"
    return event, receipt


def test_retention_inventory_compacts_without_losing_replay_on_crash(intake, monkeypatch):
    manager, _, _, _ = intake
    event, receipt = ignored(manager)
    pending_event = event.model_copy(update={"id": uuid4()})
    manager.enqueue(pending_event)
    assert not retain(manager, "demo").eligible
    monkeypatch.setattr(memory_retention, "now", lambda: now() + timedelta(days=2))
    inventory = retain(manager, "demo")
    entry, = inventory.eligible
    path = manager._path("events", event.id)
    before = path.read_bytes()
    assert entry.event_id == event.id and path.read_bytes() == before
    assert not retain(manager, "foreign").eligible

    original_write = memory_retention.atomic_write

    def crash_before_commit(*args, **kwargs):
        raise RuntimeError("crash before atomic replacement")

    monkeypatch.setattr(memory_retention, "atomic_write", crash_before_commit)
    with pytest.raises(RuntimeError, match="crash before"):
        retain(manager, "demo", inventory)
    assert path.read_bytes() == before and manager.enqueue(event).event == event

    def crash_after_commit(*args, **kwargs):
        original_write(*args, **kwargs)
        raise RuntimeError("crash after atomic replacement")

    monkeypatch.setattr(memory_retention, "atomic_write", crash_after_commit)
    with pytest.raises(RuntimeError, match="crash"):
        retain(manager, "demo", inventory)
    assert "Thanks!" not in path.read_text()
    assert isinstance(manager.inspect(event.id)["intake"], Tombstone)
    assert isinstance(manager.enqueue(event), Tombstone)
    assert manager.process(event_id=event.id) == [receipt]
    with pytest.raises(AxiomError, match="different content"):
        manager.enqueue(event.model_copy(update={"content": "Okay!"}))
    assert retain(manager, "demo", inventory) == {"compacted": [], "already_compacted": 1}
    assert not retain(manager, "demo").eligible


def test_retention_cannot_remove_a_linked_envelope_or_apply_an_altered_inventory(intake, monkeypatch):
    manager, _, _, _ = intake
    event, _ = ignored(manager)
    monkeypatch.setattr(memory_retention, "now", lambda: now() + timedelta(days=2))
    inventory = retain(manager, "demo")
    other, _ = ignored(manager)
    manager.engine.import_session(SessionUpdate(schema_version=1, session_id=event.id, project="demo",
        originating_agent="fixture", items=(SessionItem(title="Linked", content="Keep source evidence.",
                                                        memory_type="semantic", domain="architecture"),)))
    with pytest.raises(AxiomError, match="eligibility"):
        retain(manager, "demo", inventory)
    candidate, = retain(manager, "demo").eligible
    assert candidate.event_id == other.id
    path = manager._path("events", other.id)
    old_json = json.loads(path.read_text())
    assert old_json["event"]["content"] == "Thanks!"
    bad = candidate.model_copy(update={"digest": "0" * 64})
    with pytest.raises(AxiomError, match="no longer matches"):
        retain(manager, "demo", inventory.model_copy(update={"eligible": (bad,)}))
    assert json.loads(path.read_text()) == old_json
