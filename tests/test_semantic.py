from contextlib import closing
from hashlib import sha256
import sqlite3
from uuid import uuid4

import pytest

from axiom.context import estimated_tokens
from axiom.mcp_server import load_server
from axiom.models import Filters, Lifecycle, Verification
from axiom.semantic import SemanticRanker, configured_ranker, reciprocal_rank_fusion
from axiom.storage import AxiomError
from test_mcp import write_policy

np = pytest.importorskip("numpy")


class FixtureEncoder:
    fingerprint = "synthetic-encoder-v1"

    def __init__(self):
        self.np = np
        self.embedded_passages = []

    def encode(self, texts, *, prefix):
        if prefix == "passage":
            self.embedded_passages.extend(texts)
        return np.array([[1, 0] if "quartz" in text.lower() else [0, 1] for text in texts], dtype="<f4")


@pytest.mark.parametrize("mode", ["dense", "hybrid"])
def test_hosted_vectors_only_include_exact_active_project_revisions(local, record, tmp_path, mode):
    owner, config = local
    active = owner.create_memory("demo", record("Quartz approved", "Quartz APPROVED-CANARY."))
    private = owner.create_memory("demo", record("Quartz private", "Quartz PRIVATE-CANARY."))
    foreign = owner.create_memory("other", record("Quartz other project", "Quartz FOREIGN-CANARY."))
    old = owner.create_memory("demo", record("Quartz old", "Quartz SUPERSEDED-CANARY."))
    owner.create_memory("demo", record("Quartz successor", "Quartz REPLACEMENT-CANARY.", supersedes=old.memory.id),
                        verification=Verification.CONFIRMED)
    archived = owner.create_memory("demo", record("Quartz archive", "Quartz ARCHIVED-CANARY."))
    archived = owner.update_memory("demo", archived.memory.id, expected_revision=1, lifecycle=Lifecycle.ARCHIVED)

    def digest(hit):
        return sha256((owner.vault / hit.path).read_bytes()).hexdigest()

    grants = {str(hit.memory.id): digest(hit) for hit in (active, archived, old, foreign)}
    policy_path = tmp_path / "policy.json"
    state = write_policy(policy_path, owner, config, {"demo": {"disclose": grants}})
    encoder = FixtureEncoder()
    _, hosted = load_server(policy_path, ranker=SemanticRanker(mode, encoder))
    approved = {hit.memory.id: digest(hit) for hit in (active, archived, old, foreign)}
    filters = Filters(project="demo")
    packet = hosted.build_disclosed_context(filters, "quartz", budget=400, approved=approved, compact=True)
    assert "APPROVED-CANARY" in packet
    assert encoder.embedded_passages == ["Quartz approved\nQuartz APPROVED-CANARY."]
    with closing(sqlite3.connect(state / "demo.dense.sqlite3")) as db:
        assert db.execute("SELECT id FROM vectors").fetchall() == [(str(active.memory.id),)]

    owner.update_memory("demo", active.memory.id, expected_revision=1, content="Quartz EDITED-CANARY.")
    packet = hosted.build_disclosed_context(filters, "quartz", budget=400, approved=approved, compact=True)
    assert "CANARY" not in packet
    assert len(encoder.embedded_passages) == 1
    with closing(sqlite3.connect(state / "demo.dense.sqlite3")) as db:
        assert db.execute("SELECT id FROM vectors").fetchall() == []
    assert str(private.memory.id).encode() not in (state / "demo.dense.sqlite3").read_bytes()
    assert not owner.state.exists()


def test_compact_retains_two_topics_and_exact_provenance_under_budget(local, record):
    engine, _ = local
    detail = "An unrelated but lengthy observation about the weather during the rehearsal. " * 22
    repeat = "Shared rehearsal label."
    hits = [
        engine.create_memory("demo", record("Quartz design", f"{detail}\n\nQuartz design uses ALPHA-00. {repeat}")),
        engine.create_memory("demo", record("Quartz schedule", f"{detail}\n\nQuartz schedule uses BRAVO-00. {repeat}")),
    ]
    filters = Filters(project="demo")
    compact = engine.build_context(filters, "quartz design schedule", budget=350, compact=True)
    assert "Quartz design uses ALPHA-00." in compact
    assert "Quartz schedule uses BRAVO-00." in compact
    assert compact.count(repeat) == 1 and "…" in compact
    assert all(f"Record {hit.memory.id} · revision 1 · {hit.path}" in compact for hit in hits)
    assert estimated_tokens(compact) <= 350
    full = engine.build_context(filters, "quartz design schedule", budget=350)
    assert all(code not in full for code in ("ALPHA-00", "BRAVO-00"))


def test_rrf_rewards_agreement_and_default_keeps_model_optional(tmp_path):
    a, b, both = [str(uuid4()) for _ in range(3)]
    assert reciprocal_rank_fusion([a, both, both], [b, both])[0] == both
    assert configured_ranker("bm25", None, 0) is None
    with pytest.raises(AxiomError, match="local model directory"):
        configured_ranker("dense", None, 0)
    with pytest.raises(AxiomError, match="could not read"):
        configured_ranker("dense", tmp_path, 0)
