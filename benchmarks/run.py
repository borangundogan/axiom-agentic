"""Evaluate deterministic retrieval using synthetic projects and labeled queries."""

from collections import defaultdict
import json
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from axiom.context import estimated_tokens, render_context
from axiom.engine import MemoryEngine
from axiom.models import Filters, Lifecycle, MemoryInput, Verification
from axiom.storage import initialize


def evaluate(engine, fixture):
    identities = {}
    memory_ids = {}
    for entry in fixture["memories"]:
        fields = {k: v for k, v in entry.items() if k not in {
            "key", "project", "lifecycle", "verification", "supersedes",
        }}
        if "supersedes" in entry:
            fields["supersedes"] = identities[entry["supersedes"]]
        lifecycle = Lifecycle(entry.get("lifecycle", "active"))
        row = engine.create_memory(
            entry["project"], MemoryInput.model_validate(fields),
            verification=Verification(entry["verification"]),
            lifecycle=Lifecycle.DRAFT if lifecycle == Lifecycle.ARCHIVED else lifecycle,
        )
        identities[entry["key"]] = row.memory.id
        memory_ids[row.memory.id] = entry["key"]
        if lifecycle == Lifecycle.ARCHIVED:
            engine.update_memory(entry["project"], row.memory.id, expected_revision=1, lifecycle=lifecycle)

    metrics = defaultdict(list)
    tasks = []
    for task in fixture["tasks"]:
        project = task["project"]
        gold = set(task["gold"])
        filters = Filters(project=project, domain=task["domain"], limit=4)
        broad = [
            row for row in engine.export_memories(project, lifecycle=None)
            if row.memory.lifecycle != Lifecycle.DRAFT
        ]
        keyword = engine.search_memory(filters, task["query"])
        selected = {}
        for mode, records in (("B0", []), ("B1", broad), ("B2", keyword)):
            keys = [memory_ids[row.memory.id] for row in records]
            match = len(gold.intersection(keys))
            metrics[mode].append({
                "precision": match / len(keys) if keys else None,
                "recall": match / len(gold),
                "stale_records": sum(row.memory.lifecycle in {Lifecycle.ARCHIVED, Lifecycle.SUPERSEDED}
                                     for row in records),
                "estimated_tokens": estimated_tokens(
                    render_context(project, records, 20_000 if mode == "B1" else 1_800)
                ) if mode != "B0" else 0,
            })
            selected[mode] = sorted(keys)
        tasks.append({"query": task["query"], "project": project, "gold": sorted(gold), "selected": selected})
    summary = {}
    for mode, rows in metrics.items():
        precision = [row["precision"] for row in rows if row["precision"] is not None]
        summary[mode] = {
            "mean_precision": round(mean(precision), 3) if precision else None,
            "mean_recall": round(mean(row["recall"] for row in rows), 3),
            "stale_records": sum(row["stale_records"] for row in rows),
            "mean_estimated_tokens": round(mean(row["estimated_tokens"] for row in rows), 1),
        }
    return {"tasks": tasks, "summary": summary}


def main():
    fixture = json.loads(Path(__file__).with_name("fixtures.json").read_text())
    with TemporaryDirectory(prefix="axiom-benchmark-") as directory:
        root = Path(directory)
        vault = root / "synthetic-vault"
        vault.mkdir()
        engine = MemoryEngine(initialize(vault, root / "config.json"))
        print(json.dumps(evaluate(engine, fixture), indent=2))


if __name__ == "__main__":
    main()
