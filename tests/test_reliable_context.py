import asyncio
import json

import pytest

from axiom.context import ContextOptions, estimated_tokens, local_token_count
from axiom.engine import MemoryEngine
from axiom.models import Filters
from axiom.relevance import AnswerabilityGate, RelevanceSignals, anchors
from axiom.storage import AxiomError
from test_mcp import pin, start_client, write_policy
from test_semantic import FixtureEncoder
from axiom.mcp_server import load_server
from axiom.semantic import SemanticRanker


def test_gate_requires_strength_or_corroborating_signal():
    gate = AnswerabilityGate()
    assert gate.accepts(RelevanceSignals(0.9, 0.0, 0.0))
    assert gate.accepts(RelevanceSignals(0.83, 0.04, 0.0))
    assert gate.accepts(RelevanceSignals(0.83, 0.00, 0.8))
    assert not gate.accepts(RelevanceSignals(0.83, 0.01, 0.2))
    assert not gate.accepts(RelevanceSignals(0.8, 0.05, 0.9))
    assert anchors("What is the evidence for quartz and jasper?") == {"quartz", "jasper"}


def test_hosted_gate_and_passages_see_only_approved_records(local, record, tmp_path):
    owner, config = local
    active = owner.create_memory("demo", record("Quartz approved", "This quartz setting is reviewed. Approved detail."))
    owner.create_memory("demo", record("Quartz secret", "Quartz PRIVATE-CANARY."))
    owner.create_memory("other", record("Quartz foreign", "Quartz FOREIGN-CANARY."))
    permissions = {active.memory.id: pin(owner, active)}
    policy_path = tmp_path / "policy.json"
    write_policy(policy_path, owner, config, {"demo": {"disclose": {
        str(active.memory.id): permissions[active.memory.id],
    }}})

    class Encoder(FixtureEncoder):
        def encode(self, texts, *, prefix):
            if prefix == "query" and texts == ["unrelated hint"]:
                return self.np.array([[0.83, (1 - 0.83 ** 2) ** 0.5]], dtype="<f4")
            return super().encode(texts, prefix=prefix)

    encoder = Encoder()
    gate = AnswerabilityGate()
    _, engine = load_server(policy_path, ranker=SemanticRanker("dense", encoder, gate=gate))
    scored = []

    def score(query, passages):
        scored.extend(passages)
        return [1.0] * len(passages)

    opts = ContextOptions(passage_mode="passage", scorer=score)
    filters = Filters(project="demo")
    packet = engine.build_disclosed_context(filters, "unrelated hint", budget=350, approved=permissions, options=opts)
    assert "Approved detail" not in packet and not scored
    packet = engine.build_disclosed_context(filters, "quartz", budget=350, approved=permissions, options=opts)
    assert "Approved detail" in packet and scored
    assert not any("CANARY" in text for text in [*scored, *encoder.embedded_passages, packet])
    assert len(encoder.embedded_passages) == 1


def test_adjacent_passages_quote_both_topics_and_qualifications(local, record):
    engine, _ = local
    filler = "A repeated report about the spring rehearsal. " * 34
    hits = [
        engine.create_memory("demo", record("Quartz timeout", f"{filler}\n\nQuartz waits 42 minutes. Staging only.")),
        engine.create_memory("demo", record("Jasper backup", f"{filler}\n\nJasper runs every 72 hours. After verification only.")),
    ]

    def score(query, passages):
        assert query == "quartz timeout and jasper backup"
        return [0.98 if "42 minutes" in passage or "72 hours" in passage else 0.7 for passage in passages]

    packet = engine.build_context(Filters(project="demo"), "quartz timeout and jasper backup", budget=320,
                                  options=ContextOptions(passage_mode="passage", scorer=score, adaptive=True))
    assert "Quartz waits 42 minutes. Staging only." in packet
    assert "Jasper runs every 72 hours. After verification only." in packet
    assert all(f"Record {hit.memory.id} · revision 1 · {hit.path}" in packet for hit in hits)
    assert "…" in packet
    assert estimated_tokens(packet) <= 320


def test_counter_ignores_saved_truncation(tmp_path):
    tokenizer_module = pytest.importorskip("tokenizers")
    tokenizer = tokenizer_module.Tokenizer(tokenizer_module.models.WordLevel({"[UNK]": 0, "quartz": 1}, unk_token="[UNK]"))
    tokenizer.pre_tokenizer = tokenizer_module.pre_tokenizers.Whitespace()
    tokenizer.enable_truncation(max_length=2)
    path = tmp_path / "synthetic-tokenizer.json"
    tokenizer.save(str(path))
    count = local_token_count(path)
    assert count("quartz quartz quartz quartz") == 4
    assert count("quartz") < estimated_tokens("quartz")


def test_local_and_mcp_take_lowest_applicable_budget_cap(local, record, tmp_path):
    owner, config = local
    data = json.loads(config.read_bytes())
    config.write_text(json.dumps({**data, "project_budget_caps": {"demo": 290, "other": 310}}))
    engine = MemoryEngine(type(owner.settings).model_validate_json(config.read_bytes()))
    assert engine.context_cap("demo", None) == 290
    with pytest.raises(AxiomError, match="project or agent limit"):
        engine.build_context(Filters(project="demo"), "quartz", budget=291)
    assert engine.context_cap("different-project", 16_384) == 16_384
    assert engine.context_cap("different-project", None, server_limit=20_000) == 20_000
    hit = engine.create_memory("demo", record("Quartz budget", "Quartz evidence is approved."))
    policy_path = tmp_path / "test-policy.json"
    write_policy(policy_path, engine, config, {
        "demo": {"disclose": {str(hit.memory.id): pin(engine, hit)}, "max_budget": 350},
        "other": {"max_budget": 300},
    }, budget=320)

    async def verify():
        async with start_client(policy_path) as client:
            for project, cap in (("demo", 290), ("other", 300)):
                args = {"project": project, "query": "quartz"}
                reply = await client.call_tool("memory_context", args)
                assert not reply.is_error
                assert reply.structured_content["estimated_token_cap"] == cap
                assert estimated_tokens(reply.structured_content["context"]) <= cap
                assert (await client.call_tool("memory_context", {**args, "budget": cap + 1})).is_error

    asyncio.run(verify())
