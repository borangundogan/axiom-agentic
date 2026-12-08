import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from pydantic import ValidationError
import pytest

from axiom.models import Filters, Lifecycle, MemoryExport, SessionUpdate, Verification
from axiom.storage import AxiomError, encode_memory


def packet(record, *, project="demo", records=None, **options):
    items = records if records is not None else [record("Next test", "Run the release calibration.")]
    return {
        "schema_version": 1, "session_id": str(uuid4()), "project": project,
        "originating_agent": "example-agent", "items": [item.model_dump(mode="json") for item in items],
        **options,
    }


def test_idempotent_import_and_review(local, record):
    engine, _ = local
    payload = packet(record)
    session = SessionUpdate.model_validate(payload)
    staged, = engine.import_session(session)
    assert engine.import_session(session) == [staged]
    assert staged.memory.lifecycle == Lifecycle.DRAFT
    assert not engine.search_memory(Filters(project="demo"), "calibration")
    assert engine.list_memories(Filters(project="demo", lifecycle=Lifecycle.DRAFT)) == [staged]
    approved = engine.review(
        "demo", staged.memory.id, approve=True, reviewer="owner",
        expected_revision=1, verification=Verification.VERIFIED,
    )
    assert engine.import_session(session) == [approved]
    assert approved.memory.reviewed_by == "owner"
    assert engine.search_memory(Filters(project="demo"), "release") == [approved]
    with pytest.raises(AxiomError, match="only a draft"):
        engine.review("demo", staged.memory.id, approve=True, reviewer="owner", expected_revision=1)
    modified = {**payload, "originating_agent": "another-agent"}
    with pytest.raises(AxiomError, match="different content"):
        engine.import_session(SessionUpdate.model_validate(modified))


def test_import_validation_and_atomic_duplicates(local, record):
    engine, _ = local
    payload = packet(record, records=[record(), record()])
    with pytest.raises(AxiomError, match="duplicate"):
        engine.import_session(SessionUpdate.model_validate(payload))
    assert not engine.export_memories("demo", lifecycle=None)
    payload["items"][0]["verification"] = "verified"
    with pytest.raises(ValidationError):
        SessionUpdate.model_validate(payload)
    payload["items"][0]["verification"] = "unverified"
    payload["items"][0]["lifecycle"] = "active"
    with pytest.raises(ValidationError):
        SessionUpdate.model_validate(payload)


def test_handoffs_and_draft_edits_require_approval(local, record):
    engine, _ = local
    created = engine.create_handoff("demo", record("Next", "Resume here.", memory_type="working"), agent="agent")
    assert created.path.startswith("AXIOM/Handoffs/")
    with pytest.raises(ValidationError, match="reviewed"):
        engine.update_memory("demo", created.memory.id, expected_revision=1, lifecycle=Lifecycle.ACTIVE)
    changed = engine.update_memory("demo", created.memory.id, expected_revision=1, content="Resume at test 3.")
    with pytest.raises(AxiomError, match="revision changed"):
        engine.review("demo", created.memory.id, approve=True, reviewer="owner", expected_revision=1)
    engine.review("demo", created.memory.id, approve=True, reviewer="owner", expected_revision=changed.memory.revision)
    assert "Resume at test 3." in engine.build_context(Filters(project="demo"), "resume")


def test_installed_cli_end_to_end(local, record, tmp_path: Path):
    engine, config = local
    bin_path = Path(sys.executable).parent / "axiom"
    env = {**os.environ, "AXIOM_CONFIG": str(config)}

    def run(*args, expected=0):
        result = subprocess.run([bin_path, *args], cwd=tmp_path, env=env, capture_output=True, text=True)
        assert result.returncode == expected, result.stderr
        return result.stdout if expected == 0 else result.stderr

    assert json.loads(run("navigation"))["index_exists"]
    packet_file = tmp_path / "session.json"
    payload = packet(record)
    packet_file.write_text(json.dumps(payload))
    assert "differs" in run("import", "--project", "other", str(packet_file), expected=2)
    staged, = json.loads(run("import", "--project", "demo", str(packet_file)))
    memory_id = staged["memory"]["id"]
    assert not json.loads(run("search", "calibration"))
    assert json.loads(run("review")) == [staged]
    assert "current --revision" in run("review", memory_id, "--approve", expected=2)
    run("review", memory_id, "--approve", "--revision", "1", "--verification", "confirmed")
    assert "Run the release calibration." in run("context", "--task", "calibration")
    exported = MemoryExport.model_validate_json(run("export", "--project", "demo"))
    assert len(exported.records) == 1 and str(exported.records[0].memory.id) == memory_id
    target = tmp_path / "snapshot.json"
    run("export", "--project", "demo", "--output", str(target))
    assert MemoryExport.model_validate_json(target.read_text()) == exported
    assert "exist" in run("export", "--project", "demo", "--output", str(target), expected=2)
    with pytest.raises(ValidationError):
        MemoryExport.model_validate({**exported.model_dump(), "project": "other"})
    assert "outside the vault" in run(
        "export", "--project", "demo", "--output", str(engine.vault / "private.json"), expected=2,
    )


def test_reviewed_agent_evidence_cannot_be_replaced_under_existing_approval(local, record):
    engine, _ = local
    imported, = engine.import_session(SessionUpdate.model_validate(packet(record)))
    key = imported.memory.id
    with pytest.raises(AxiomError, match="during review"):
        engine.update_memory("demo", key, expected_revision=1, verification=Verification.VERIFIED)
    approved = engine.review(
        "demo", key, approve=True, reviewer="owner", expected_revision=1,
        verification=Verification.VERIFIED,
    )
    with pytest.raises(AxiomError, match="submit a new draft"):
        engine.update_memory("demo", key, expected_revision=2, content="Changed claim.")
    assert engine.get_memory("demo", key) == approved
    archived = engine.update_memory("demo", key, expected_revision=2, lifecycle=Lifecycle.ARCHIVED)
    assert archived.memory.lifecycle == Lifecycle.ARCHIVED
    assert archived.memory.content == approved.memory.content


def test_manual_conversation_review_binds_exact_draft_bytes(local, record, tmp_path):
    engine, config = local
    body = "Source message time: 2026-01-15T12:00:00Z\n\nUse the synthetic baseline."
    item = record("Baseline decision", body, source_references=[{
        "kind": "url", "target": "https://example.org/conversations/synthetic", "fragment": "Decision message",
    }])
    bundle = tmp_path / "conversation.json"
    bundle.write_text(json.dumps(packet(record, records=[item])), encoding="utf-8")
    command = [Path(sys.executable).parent / "axiom", "--config", config]

    def run(*args, expected=0):
        result = subprocess.run([*command, *args], capture_output=True, text=True, timeout=5)
        assert result.returncode == expected, result.stderr
        return result.stdout if expected == 0 else result.stderr

    imported, = json.loads(run("import", bundle, "--project", "demo"))
    key = imported["memory"]["id"]
    preview = json.loads(run("get", key, "--with-sha256"))
    assert preview["memory"]["content"] == body
    assert preview["memory"]["source_references"][0]["fragment"] == "Decision message"
    path = engine.vault / preview["path"]
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("synthetic baseline", "edited baseline"), encoding="utf-8")
    approve = ("review", key, "--approve", "--revision", "1", "--sha256", preview["sha256"])
    assert "draft digest changed" in run(*approve, expected=2)
    assert "No matching active memory" in run("context", "--task", "baseline")
    path.write_text(original, encoding="utf-8")
    assert json.loads(run(*approve))["memory"]["revision"] == 2
    assert "Use the synthetic baseline." in run("context", "--task", "baseline")


def test_legacy_agent_draft_cannot_inherit_a_trusted_label(local, record):
    engine, _ = local
    imported, = engine.import_session(SessionUpdate.model_validate(packet(record)))
    legacy_draft = imported.memory.model_copy(update={"verification": Verification.VERIFIED})
    (engine.vault / imported.path).write_text(encode_memory(legacy_draft), encoding="utf-8")
    approved = engine.review(
        "demo", imported.memory.id, approve=True, reviewer="owner", expected_revision=1,
    )
    assert approved.memory.verification == Verification.UNVERIFIED
