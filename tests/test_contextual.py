from contextlib import closing
from hashlib import sha256
import sqlite3

import pytest

from axiom.chunks import ChunkRanker, paragraphs
from axiom.context import ContextOptions, estimated_tokens
from axiom.evidence import EvidenceClause, verify_evidence
from axiom.mcp_server import load_server
from axiom.models import Filters
from test_mcp import write_policy
from test_semantic import FixtureEncoder


class ChunkEncoder(FixtureEncoder):
    def offset_tokenizer(self):
        tok = pytest.importorskip("tokenizers")
        result = tok.Tokenizer(tok.models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
        result.pre_tokenizer = tok.pre_tokenizers.Whitespace()
        return result


def test_heading_fences_and_offsets():
    body = "# Protocol\n\n## Connection\n\nÖrnek paragraph.\n\n```\n# Code comment\n```\n\nFinal paragraph."
    blocks = [(body[a:b], heading) for a,b,heading in paragraphs(body)]
    assert blocks == [
        ("Örnek paragraph.", "Protocol / Connection"),
        ("```\n# Code comment\n```", "Protocol / Connection"),
        ("Final paragraph.", "Protocol / Connection"),
    ]


@pytest.mark.parametrize("mode", ["plain-chunk", "contextual-chunk", "chunk-hybrid"])
def test_chunk_index_is_incremental_and_scope_is_applied_before_encoding(local, record, tmp_path, mode):
    owner, config = local
    active = owner.create_memory("demo", record("Quartz timeout", "## Approved\n\nQuartz [staging] = 42 minutes."))
    other = owner.create_memory("demo", record("Quartz schedule", "## Other\n\nQuartz rehearsal today."))
    owner.create_memory("demo", record("Private", "Quartz PRIVATE-CANARY."))
    owner.create_memory("foreign", record("Foreign", "Quartz FOREIGN-CANARY."))

    def digest(hit):
        return sha256((owner.vault / hit.path).read_bytes()).hexdigest()

    policy_path = tmp_path / "policy.json"
    approved = {hit.memory.id: digest(hit) for hit in (active, other)}
    state = write_policy(policy_path, owner, config, {"demo": {"disclose": {
        str(key): value for key, value in approved.items()
    }}})
    encoder = ChunkEncoder()
    _, hosted = load_server(policy_path, ranker=ChunkRanker(mode, encoder, 0.78))
    opts = ContextOptions(indexed_chunks=True)
    filters = Filters(project="demo")
    packet = hosted.build_disclosed_context(filters, "quartz", budget=400, approved=approved, options=opts)
    assert "42 minutes" in packet and str(active.memory.id) in packet
    assert f"Body characters 13:{len(active.memory.content)} · SHA-256 {digest(active)}" in packet
    assert estimated_tokens(packet) <= 400
    assert not any("CANARY" in text for text in encoder.embedded_passages)
    before = len(encoder.embedded_passages)
    hosted.build_disclosed_context(filters, "quartz", budget=400, approved=approved, options=opts)
    assert len(encoder.embedded_passages) == before

    owner.update_memory("demo", other.memory.id, expected_revision=1, content="Quartz EDITED-CANARY.")
    packet = hosted.build_disclosed_context(filters, "quartz", budget=400, approved=approved, options=opts)
    assert "CANARY" not in packet and "rehearsal" not in packet
    assert not any("CANARY" in text for text in encoder.embedded_passages)
    with closing(sqlite3.connect(state / f"demo.{mode}.chunks.sqlite3")) as db:
        assert db.execute("SELECT id FROM notes").fetchall() == [(str(active.memory.id),)]


def test_clause_verification_keeps_scope_dates_units_and_negation():
    clauses = (
        EvidenceClause(key="Timeout", scope="staging", as_of="2026-07-01", value="42 minutes"),
        EvidenceClause(key="Sharing", scope="public", value="permitted"),
    )
    sources = [
        "Timeout [staging] = 42 minutes @ 2026-01-01..2026-12-31.",
        "Timeout [production] = 25 minutes @ 2026-01-01..2026-12-31.",
        "Sharing [public] = not permitted.",
        "Timeout [staging] = 99 minutes @ 2027-01-01..2027-12-31.",
    ]
    assert verify_evidence(clauses, sources) == ("conflicting", ("supported", "conflicting"))
    assert verify_evidence(clauses, sources[:2]) == ("partially supported", ("supported", "insufficient"))
    assert verify_evidence(clauses, ["A timeout of 42 minutes is possible."]) == (
        "insufficient", ("insufficient", "insufficient"),
    )


def test_local_chunk_update_reencodes_only_the_changed_parent(local, record):
    owner, _ = local
    old = owner.create_memory("demo", record("Quartz timeout", "Quartz took 25 minutes."))
    keep = owner.create_memory("demo", record("Quartz fallback", "Quartz fallback is approved."))
    encoder = ChunkEncoder()
    engine = type(owner)(owner.settings, ranker=ChunkRanker("contextual-chunk", encoder, .78))
    filters = Filters(project="demo")
    engine.search_memory(filters, "quartz")
    assert len(encoder.embedded_passages) == 2
    new = owner.update_memory("demo", old.memory.id, expected_revision=1, content="Quartz took 58 minutes.")
    hits = {hit.memory.id: hit for hit in engine.search_memory(filters, "quartz")}
    assert len(encoder.embedded_passages) == 3 and "58 minutes" in encoder.embedded_passages[-1]
    assert hits[new.memory.id].memory.revision == 2
    assert hits[keep.memory.id].spans[0].digest != hits[new.memory.id].spans[0].digest
    path = owner.state / "demo.contextual-chunk.chunks.sqlite3"
    path.unlink()
    assert set(hit.memory.id for hit in engine.search_memory(filters, "quartz")) == {old.memory.id, keep.memory.id}
    assert len(encoder.embedded_passages) == 5
