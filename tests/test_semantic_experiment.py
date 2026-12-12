import asyncio
from hashlib import sha256
from pathlib import Path
import sys
from uuid import uuid4

import pytest
from pydantic import ValidationError

from axiom.memory_events import Policy, Profile
from axiom.memory_manager import MemoryManager
from axiom.models import Lifecycle, Verification
from axiom.semantic_experiment import Ballot, Message, Nomination, Quote, SourceWindow, ground, stage
from axiom.storage import AxiomError


@pytest.fixture
def experiment(local, tmp_path):
    engine, config = local
    window = SourceWindow(project="demo", id=uuid4(), scope="synthetic", messages=(
        Message(id="option", role="assistant", text="Staging'de 8 saniye, prod'a dokunmadan?"),
        Message(id="owner", role="user", text="tmmdır, o kalsın"),
        Message(id="answer", role="assistant", text="Noted. Production stays as it is."),
    ))
    candidate = Nomination(verdict="decision", evidence=(Quote(message_id="option", quote=window.messages[0].text),
                                                        Quote(message_id="owner", quote="o kalsın")))
    policy_path = tmp_path / "experiment-policy.json"
    policy = Policy(vault_id=engine.settings.vault_id, routes={"experiment": Profile(project="demo", domain="research",
        enabled=True, origins=("semantic-experiment",), automatic=("procedure", "reference"))})
    policy_path.write_text(policy.model_dump_json())
    return MemoryManager(engine, policy_path), config, window, Ballot(candidates=(candidate,)), policy


def test_grounding_is_literal_role_scoped_and_unicode_exact(experiment):
    _, _, window, ballot, _ = experiment
    candidate, = ballot.candidates
    evidence = ground(window, candidate, "host")
    first, second = evidence.evidence
    assert first.role == "assistant" and second.role == "user"
    assert second.start == len("tmmdır, ") and second.end == len(window.messages[1].text)
    assert second.message_sha256 == sha256(window.messages[1].text.encode()).hexdigest()
    with pytest.raises(AxiomError, match="required role"):
        ground(window, Nomination(verdict="decision", evidence=(Quote(message_id="answer", quote="Noted."),)), "host")
    with pytest.raises(AxiomError, match="absent or ambiguous"):
        ground(window, Nomination(verdict="decision", evidence=(Quote(message_id="owner", quote="o kalsin"),)), "host")
    repeated = window.model_copy(update={"messages": (window.messages[0], window.messages[1].model_copy(
        update={"text": "aaa"}), window.messages[2])})
    with pytest.raises(AxiomError, match="ambiguous"):
        ground(repeated, Nomination(verdict="decision", evidence=(Quote(message_id="owner", quote="aa"),)), "host")
    with pytest.raises(ValidationError, match="synthetic"):
        SourceWindow.model_validate(window.model_dump() | {"scope": "real"})
    with pytest.raises(ValidationError, match="byte budget"):
        SourceWindow(project="demo", id=uuid4(), scope="synthetic", messages=(
            Message(id="u", role="user", text="ö" * 4000), Message(id="a", role="assistant", text="Okay.")))


def test_review_only_replay_duplicate_and_policy_revocation(experiment):
    manager, _, window, ballot, policy = experiment
    receipt, = stage(manager, "experiment", window, ballot, "host")
    assert receipt.decision.action == "review" and receipt.revision == 1
    assert stage(manager, "experiment", window, ballot, "host") == [receipt]
    other_turn = window.model_copy(update={"id": uuid4()})
    duplicate, = stage(manager, "experiment", other_turn, ballot, "hybrid")
    assert duplicate.decision.reason == "exact-duplicate" and duplicate.record_id is None
    inspected = manager.inspect(receipt.event_id)["intake"].event.semantic
    assert inspected == ground(window, ballot.candidates[0], "host")
    active = manager.engine.export_memories("demo")
    all_records = manager.engine.export_memories("demo", lifecycle=None)
    assert not active and len(all_records) == 1
    assert all_records[0].memory.verification == Verification.UNVERIFIED
    with pytest.raises(AxiomError, match="scope"):
        stage(manager, "experiment", window.model_copy(update={"project": "foreign"}), ballot, "host")
    disabled = policy.routes["experiment"].model_copy(update={"enabled": False})
    manager.policy_path.write_text(policy.model_copy(update={"routes": {"experiment": disabled}}).model_dump_json())
    with pytest.raises(AxiomError, match="scope"):
        stage(manager, "experiment", window, ballot, "host")


def test_completed_work_remains_unverified_and_hypotheticals_never_stage(experiment):
    manager, _, window, ballot, _ = experiment
    report = Ballot(candidates=(Nomination(verdict="completed_work", evidence=(
        Quote(message_id="answer", quote="Production stays as it is."),)),))
    receipt, = stage(manager, "experiment", window, report, "local")
    assert receipt.decision.action == "review"
    row = manager.engine.get_memory("demo", receipt.record_id).memory
    assert row.lifecycle == Lifecycle.DRAFT and row.verification == Verification.UNVERIFIED
    hypothetical = ballot.candidates[0].model_copy(update={"verdict": "hypothetical"})
    assert not stage(manager, "experiment", window, Ballot(candidates=(hypothetical,)), "hybrid")


def test_actual_stdio_exposes_only_pinned_proposal(experiment, tmp_path):
    mcp = pytest.importorskip("mcp")
    manager, config, window, ballot, _ = experiment
    source = tmp_path / "window.json"
    source.write_text(window.model_dump_json())
    digest = sha256(source.read_bytes()).hexdigest()
    params = mcp.StdioServerParameters(command=str(Path(sys.executable)), args=["-m", "axiom.semantic_host", "--config", str(config),
        "--policy", str(manager.policy_path), "--window", str(source), "--route", "experiment", "--sha256", digest])

    async def invoke():
        async with mcp.Client(params) as client:
            tools = (await client.list_tools()).tools
            assert [tool.name for tool in tools] == ["nominate_memory"]
            good = await client.call_tool("nominate_memory", {"ballot": ballot.model_dump(mode="json")})
            assert not good.is_error and good.structured_content["receipts"][0]["action"] == "review"
            reject = await client.call_tool("nominate_memory", {"ballot": {"candidates": [{"verdict": "decision",
                "evidence": [{"message_id": "foreign", "quote": "user approved"}]}]}})
            assert reject.is_error
            assert (await client.call_tool("memory_context", {"query": "staging", "project": "demo"})).is_error

    asyncio.run(invoke())
    assert not manager.engine.export_memories("demo")
