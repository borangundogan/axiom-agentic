"""Compare a frozen v0.6.1 selector with context-aware exact-span extraction."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
import resource
from statistics import median, quantiles
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from uuid import uuid4

from axiom.engine import MemoryEngine
from axiom.memory_events import Policy, Profile
from axiom.memory_extraction import extract, stop_events
from axiom.memory_manager import MemoryManager
from axiom.storage import initialize
from memory_pilot_run import BASELINE_CUE


FIXTURE = Path(__file__).with_name("memory_extraction_holdout.json")
DUPLICATE_CASES = (
    ("seed", False, "We decided to use two checksums for staging snapshots, with the original manifest preserved throughout the replay."),
    ("verbatim", True, "We decided to use two checksums for staging snapshots, with the original manifest preserved throughout the replay."),
    ("minor-edit", True, "We decided to use two checksums for staging snapshots, with the original manifest preserved throughout the rehearsal."),
    ("paraphrase", True, "The owner chose paired integrity sums when rehearsing preproduction backups. Keep the first inventory until recovery finishes."),
    ("new-reference", False, "Reference: docs/OWNERS.md tracks the rotation and includes the escalation timetable."),
)


def baseline(message):
    for passage in message.split("\n\n"):
        match = BASELINE_CUE.match(passage)
        if match:
            cue = match[0].lower()
            category = {"implemented": "procedure", "completed": "procedure", "tests:": "finding"}.get(cue, "decision")
            yield passage, category


def improved(message):
    return [(span.text, span.category) for span in extract(message)]


def score(method, cases):
    rows = []
    for case in cases:
        expected = {case["parts"][int(key)]: category for key, category in case["gold"].items()}
        message = "\n\n".join(case["parts"])
        wall, cpu = perf_counter(), process_time()
        selected = dict(method(message))
        elapsed, cpu_ms = (perf_counter() - wall) * 1000, (process_time() - cpu) * 1000
        overlap = expected.keys() & selected.keys()
        rows.append({"case": case["id"], "selected": len(selected), "gold": len(expected), "true_positive": len(overlap),
                     "type_correct": sum(expected[key] == selected[key] for key in overlap),
                     "incorrect_completion_claims": sum(
                         case.get("incomplete", False) and category in {"procedure", "finding"} and key not in expected
                         for key, category in selected.items()), "wall_ms": elapsed, "cpu_ms": cpu_ms})
    count = lambda key: sum(row[key] for row in rows)
    tp, candidates, gold = count("true_positive"), count("selected"), count("gold")
    wall = [row["wall_ms"] for row in rows]
    unit = 1 if sys.platform == "darwin" else 1024
    return {"cases": len(rows), "gold_passages": gold, "review_candidates": candidates,
            "false_review_candidates": candidates - tp, "precision": tp / candidates, "recall": tp / gold,
            "classification_on_matches": count("type_correct") / tp,
            "incorrect_completion_claims": count("incorrect_completion_claims"),
            "cpu_ms": count("cpu_ms"), "p50_ms": median(wall), "p95_ms": quantiles(wall, n=20, method="inclusive")[18],
            "peak_process_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit / 2**20,
            "model_calls": 0, "model_tokens": 0, "rows": rows}


def duplicates(root):
    workspace = root / "workspace"
    workspace.mkdir()
    vault = root / "vault"
    vault.mkdir()
    settings = initialize(vault, root / "settings.json")
    policy_path = root / "policy.json"
    policy_path.write_text(Policy(vault_id=settings.vault_id, routes={"axiom": Profile(project="demo", domain="architecture",
        enabled=True, origins=("codex-stop",), stop_workspace=workspace)}).model_dump_json())
    manager = MemoryManager(MemoryEngine(settings), policy_path)
    session = str(uuid4())
    rows = []
    for key, expected, message in DUPLICATE_CASES:
        envelope = {"hook_event_name": "Stop", "cwd": str(workspace), "session_id": session,
                    "turn_id": str(uuid4()), "stop_hook_active": False, "last_assistant_message": message}
        event, = stop_events(envelope, workspace, "axiom", "synthetic", settings.vault_id)
        start = perf_counter()
        manager.enqueue(event)
        receipt, = manager.process(event_id=event.id)
        rows.append({"case": key, "expected": expected, "reason": receipt.decision.reason,
                     "detected": receipt.decision.reason in {"exact-duplicate", "near-duplicate", "semantic-overlap"},
                     "action": receipt.decision.action, "queue_ms": (perf_counter() - start) * 1000})
    hits = sum(row["expected"] and row["detected"] for row in rows)
    return {"precision": hits / max(1, sum(row["detected"] for row in rows)),
            "recall": hits / sum(row["expected"] for row in rows), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=("baseline", "improved", "duplicates"))
    method = parser.parse_args().method
    if method == "duplicates":
        with TemporaryDirectory(prefix="axiom-extraction-duplicates-") as temporary:
            result = duplicates(Path(temporary).resolve())
    else:
        raw = FIXTURE.read_bytes()
        result = score(baseline if method == "baseline" else improved, json.loads(raw))
        result["fixture_sha256"] = sha256(raw).hexdigest()
    print(json.dumps(result, indent=2))
