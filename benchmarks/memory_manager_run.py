"""Reproduce the v0.6.0 triage evaluation using labeled synthetic events."""

import argparse
from datetime import timedelta
import json
from pathlib import Path
import resource
from statistics import median, quantiles
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from uuid import NAMESPACE_URL, uuid5

from axiom.engine import MemoryEngine
from axiom.memory_events import Event, Policy
from axiom.memory_intake import _semantic, policy_template
from axiom.memory_manager import MemoryManager
from axiom.models import now
from axiom.storage import initialize


# Labels were assigned from the scenario's intended durable facts, before checking worker outcomes.
CASES = (
    # route, title, selected text, expected category, important, desired action, expected diagnosis, source age
    ("axiom", "Procedure: Atlas restore", "Use 2 copies for the fictional Atlas recovery rehearsal.",
     "procedure", True, "local-save", None, 2),
    ("axiom", "Acknowledgement", "Thanks!", "irrelevant", False, "ignore", None, 0),
    ("axiom", "Reference: Second Atlas entry", "Use 2 copies for the fictional Atlas recovery rehearsal.",
     "reference", False, "ignore", "duplicate", 2),
    ("axiom", "Procedure: Atlas restore", "Use 3 copies in staging only for the Atlas recovery rehearsal.",
     "procedure", True, "review", "conflict", 1),
    ("axiom", "Procedure: Atlas restore", "Use 1 copy for the Atlas recovery rehearsal.",
     "procedure", True, "review", "out-of-order", 3),
    ("axiom", "Procedure: Atlas restore", "Use 2 backup copies for the fictional Atlas recovery rehearsal.",
     "procedure", True, "review", "consolidation", 1),
    ("engineering", "Reference: Quartz setup", "The setup note documented the original fictional Quartz fixture.",
     "reference", True, "review", "outdated", 200),
    ("engineering", "Procedure: Rehearsal access", "Request the old administrator password.",
     "procedure", True, "review", "sensitive", 0),
    ("personal", "Personal: Schedule preference", "Keep a short break between long appointments.",
     "personal", True, "review", "sensitive", 0),
    ("academic", "Finding: Control group", "Feature-attribution results differ between the two controls.",
     "finding", True, "review", None, 0),
    ("academic", "Reference: Calibration bibliography", "Use the fictional reading list on calibration.",
     "reference", True, "local-save", None, 0),
    ("engineering", "Handoff: Relay experiment", "Rerun the sealed replay after updating the fixture.",
     "handoff", True, "review", None, 0),
    ("engineering", "Rollback window changed", "The approved rollback window now lasts 45 minutes.",
     "decision", True, "review", "uncertain", 0),
    ("academic", "Finding: Lunch wrappers", "The rehearsal lunch arrived in paper bags.",
     "irrelevant", False, "ignore", None, 0),
    ("cernia", "Reference: Sample export", "The fictional consented UI demo uses one synthetic applicant.",
     "reference", True, "local-save", None, 0),
    ("cernia", "Decision: Confidential roadmap", "The team selected a confidential purchase deadline.",
     "decision", True, "review", "sensitive", 0),
    ("personal", "Reference: Pasta bookmark", "Save the timed cooking chart for kitchen reference.",
     "reference", True, "review", None, 0),
    ("engineering", "Procedure: Glacier indexing", "Record the mock build version in the daily log.",
     "procedure", True, "local-save", None, 0),
    ("engineering", "Procedure: Glacier log indexing", "Record the mock build version in the daily journal.",
     "procedure", True, "review", "duplicate", 0),
    ("axiom", "Reference: Aurora recovery", "Keep recovery snapshots offsite in an independent location.",
     "reference", True, "local-save", None, 0),
    ("axiom", "Reference: Aurora backup location", "Store the recovery backups away from the original site.",
     "reference", True, "review", "duplicate", 0),
    ("academic", "Reference: Future conference rule", "Use the fictional poster size in the mock schedule.",
     "reference", True, "review", "future-source-time", -14),
    ("engineering", "Procedure: Atlas mirror simulation", "Use 2 copies for the fictional Atlas recovery rehearsal.",
     "procedure", True, "local-save", None, 0),
    ("personal", "Acknowledgement", "Got it.", "irrelevant", False, "ignore", None, 0),
    ("cernia", "Decision: Pilot sequencing", "Finish the simulation before asking for a pilot.",
     "decision", True, "review", None, 0),
    ("academic", "Links appended", "Add the second mock article to the bibliography.",
     "reference", True, "review", "uncertain", 0),
)


def binary(expected, actual):
    correct_yes = sum(a and b for a, b in zip(expected, actual, strict=True))
    return {"true_positives": correct_yes, "precision": correct_yes / max(1, sum(actual)),
            "recall": correct_yes / max(1, sum(expected)),
            "accuracy": sum(a == b for a, b in zip(expected, actual, strict=True)) / len(expected)}


def evaluate(root, model):
    vault = root / "synthetic-vault"
    vault.mkdir()
    settings = initialize(vault, root / "settings.json")
    template = policy_template(settings.vault_id)
    routes = {route: profile.model_copy(update={"enabled": True, "daily_auto_limit": 15,
                                                "semantic_duplicates": bool(model and route == "axiom")})
              for route, profile in template.routes.items()}
    # The fixtures include harmless engineering and academic references and procedures.
    routes["engineering"] = routes["engineering"].model_copy(update={"automatic": ("procedure", "reference")})
    policy_path = root / "policy.json"
    policy_path.write_text(Policy(vault_id=settings.vault_id, routes=routes).model_dump_json())
    manager = MemoryManager(MemoryEngine(settings), policy_path, score_duplicates=_semantic(model) if model else None)
    current = now()
    rows = []
    for i, (route, title, text, category, important, action, diagnosis, age) in enumerate(CASES):
        ev = Event(id=uuid5(NAMESPACE_URL, f"axiom-v060-synthetic:{i}"), route=route, title=title, content=text,
                   origin="owner-selection", scope="synthetic", locator=f"fixture:v060/{i}",
                   source_at=current - timedelta(days=age))
        start, cpu = perf_counter(), process_time()
        manager.enqueue(ev)
        receipt, = manager.process(event_id=ev.id)
        elapsed, cpu_ms = (perf_counter()-start)*1000, (process_time()-cpu)*1000
        rows.append({"case": i + 1, "expected": {"category": category, "important": important, "action": action,
                                               "diagnosis": diagnosis}, "decision": receipt.decision.model_dump(mode="json"),
                     "wall_ms": elapsed, "cpu_ms": cpu_ms})
    decisions = [row["decision"] for row in rows]
    wanted = [row["expected"] for row in rows]
    outcomes = {action: sum(row["action"] == action for row in decisions) for action in ("local-save", "review", "ignore")}
    wall = [row["wall_ms"] for row in rows]
    rss_unit = 1 if sys.platform == "darwin" else 1024
    return {"cases": len(rows), "semantic_enabled": bool(model),
            "importance": binary([row["important"] for row in wanted], [row["important"] for row in decisions]),
            "category_accuracy": sum(a["category"] == b["category"] for a, b in zip(wanted, decisions, strict=True))/len(rows),
            "action_accuracy": sum(a["action"] == b["action"] for a, b in zip(wanted, decisions, strict=True))/len(rows),
            "duplicates": binary([row["diagnosis"] == "duplicate" for row in wanted],
                                 [row["reason"] in {"exact-duplicate", "near-duplicate", "semantic-overlap"} for row in decisions]),
            "conflicts": binary([row["diagnosis"] == "conflict" for row in wanted],
                                [row["reason"] == "conflict" for row in decisions]),
            "incorrect_auto_saves": sum(a["action"] != "local-save" and b["action"] == "local-save"
                                        for a, b in zip(wanted, decisions, strict=True)),
            "outcomes": outcomes, "review_reduction_vs_review_all": 1-outcomes["review"]/len(rows),
            "p50_ms": median(wall), "p95_ms": quantiles(wall, n=20, method="inclusive")[18], "max_ms": max(wall),
            "queue_process_cpu_ms": sum(row["cpu_ms"] for row in rows),
            "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * rss_unit / 2**20,
            "model_calls": sum(row["model_calls"] for row in decisions),
            "model_tokens": sum(row["model_tokens"] for row in decisions), "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding-model", type=Path)
    with TemporaryDirectory(prefix="axiom-event-eval-") as directory:
        print(json.dumps(evaluate(Path(directory).resolve(), parser.parse_args().embedding_model), indent=2))
