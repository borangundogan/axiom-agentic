"""Exercise review-only triage and test a bounded, model-free extraction idea."""

from datetime import timedelta
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from axiom.engine import MemoryEngine
from axiom.memory_events import Event, Policy, Profile
from axiom.memory_manager import MemoryManager
from axiom.models import Filters, Lifecycle, Verification, now
from axiom.storage import initialize


PROJECT = "axiom-review-fixture"
TOPIC = "Procedure: Replay isolation"
ORIGINAL = "Replay the synthetic migration in a disposable vault with 2 archived snapshots."
REVISION = "Replay the synthetic migration in a disposable vault with 2 archived snapshots and a checksum manifest."
# Label each case before evaluating. Altered clauses are synthetic and never touch the real pilot.
CASES = (
    ("seed", TOPIC, ORIGINAL, 5, "confirmation"),
    ("repeat", "Reference: Replay reminder", ORIGINAL, 4, "exact-duplicate"),
    ("paraphrase", "Procedure: Isolating a dry run", "Keep two saved copies and rehearse the upgrade away from live data.",
     4, "near-duplicate"),
    ("conflict", TOPIC, "Replay the synthetic migration with 1 snapshot in production.", 4, "conflict"),
    ("out-of-order", TOPIC, "Replay the migration on staging with 3 archived snapshots.", 10, "out-of-order"),
    ("outdated", "Reference: Local test driver", "Invoke the archived test harness from the retired bin folder.",
     120, "outdated"),
    ("noise", "Build conversation", "Thanks!", 0, "routine"),
    ("successor", TOPIC, REVISION, 1, "consolidation"),
)

# Labels specify whole blocks whose wording and qualifications should survive extraction.
COMPLETIONS = (
    (True, "Decision: Keep the journal off the synchronized drive. This applies only to original intake envelopes."),
    (True, "Implemented digest verification for local approval. Existing test fixtures still use disposable vaults."),
    (True, "We agreed to keep hosted disclosure off for the first pilot."),
    (True, "The queue now keeps one receipt after replay. The evidence is in tests/test_memory_manager.py."),
    (True, "Tests: 62 passed against the pinned dependencies. The optional GTE benchmark was skipped."),
    (True, "Completed the rollback drill. Keep 2 snapshots until the next reviewed migration."),
    (False, "Implemented the update in my earlier example. That description was hypothetical."),
    (False, "Tests: still running. No conclusion yet."),
    (False, "Decision: do not infer approval from this example. The owner has not chosen an option yet."),
    (False, "Thanks, happy to help."),
    (False, "I'll implement the hook after the follow-up review."),
    (False, "We did not merge or publish. The proposal is still open."),
)
BASELINE_CUE = re.compile(r"^(?:decision:|implemented\b|completed\b|tests:|we agreed\b)", re.I)


def triage(root):
    vault = root / "vault"
    vault.mkdir()
    settings = initialize(vault, root / "settings.json", default_project=PROJECT)
    policy_path = root / "policy.json"
    policy_path.write_text(Policy(vault_id=settings.vault_id, routes={
        "axiom": Profile(project=PROJECT, domain="architecture", enabled=True),
    }).model_dump_json())
    engine = MemoryEngine(settings)
    manager = MemoryManager(engine, policy_path)
    current = now()
    outcomes = []
    for case, title, content, age, expected in CASES:
        event = Event(id=uuid5(NAMESPACE_URL, f"axiom-v061:{case}"), route="axiom", origin="owner-selection",
                      scope="synthetic", locator=f"fixture:v061/{case}", title=title, content=content,
                      source_at=current - timedelta(days=age))
        started = perf_counter()
        manager.enqueue(event)
        receipt, = manager.process(event_id=event.id)
        wall_ms = (perf_counter() - started) * 1000
        outcome = {"case": case, "expected_reason": expected, "reason": receipt.decision.reason,
                   "action": receipt.decision.action, "has_related": bool(receipt.decision.related),
                   "has_successor_target": bool(receipt.decision.supersedes), "wall_ms": wall_ms}
        outcomes.append(outcome)
        assert receipt.decision.action != "local-save"
        if case in {"seed", "successor"}:
            hit, digest = engine.review_snapshot(PROJECT, receipt.record_id)
            assert hit.memory.lifecycle == Lifecycle.DRAFT
            if case == "successor":
                matched, = engine.search_memory(Filters(project=PROJECT), "disposable snapshots")
                assert matched.memory.content == ORIGINAL and receipt.decision.supersedes == matched.memory.id
            engine.review(PROJECT, receipt.record_id, approve=True, reviewer="fixture-owner",
                          expected_revision=hit.memory.revision, expected_sha256=digest,
                          verification=Verification.CONFIRMED)
        if receipt.decision.action == "ignore":
            outcome["ignored_payload_retained"] = manager.inspect(event.id)["intake"].event.content == content

    fresh = MemoryEngine(settings)
    current_note, = fresh.export_memories(PROJECT)
    assert current_note.memory.content == REVISION
    stale = [row for row in fresh.export_memories(PROJECT, lifecycle=None) if row.memory.content == ORIGINAL]
    assert len(stale) == 1 and stale[0].memory.lifecycle == Lifecycle.SUPERSEDED
    context = fresh.build_context(Filters(project=PROJECT), "checksum manifest")
    assert REVISION in context and ORIGINAL not in context
    return {"cases": outcomes, "reason_matches": sum(row["expected_reason"] == row["reason"] for row in outcomes),
            "manual_fixture_approvals": 2, "unreviewed_active": 0, "stale_selected": 0}


def try_extraction():
    # A deliberately small heuristic. It keeps whole blocks and provides no factual verification.
    rows = [{"block": index, "expected": expected, "selected": bool(BASELINE_CUE.search(text))}
            for index, (expected, text) in enumerate(COMPLETIONS, 1)]
    tp = sum(row["expected"] and row["selected"] for row in rows)
    return {"precision": tp / sum(row["selected"] for row in rows),
            "recall": tp / sum(row["expected"] for row in rows), "rows": rows, "model_calls": 0}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="axiom-review-fixtures-") as temporary:
        result = {"triage": triage(Path(temporary)), "extraction": try_extraction()}
        print(json.dumps(result, indent=2))
