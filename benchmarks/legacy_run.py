"""Compare literal retrieval and a fixed project glossary on held-out synthetic phrasing."""

from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from axiom.context import estimated_tokens
from axiom.engine import MemoryEngine
from axiom.models import Filters
from axiom.storage import initialize

REPEATS = 7
BUDGET = 1000


def evaluate(engine, root, fixtures):
    rows = []
    for project, case in fixtures.items():
        folder = engine.vault / project
        folder.mkdir()
        approvals = []
        for name, (heading, text) in case["notes"].items():
            path = folder / f"{name}.md"
            body = f"# {heading}\n{text}\n".encode()
            path.write_bytes(body)
            approvals.append({
                "path": path.relative_to(engine.vault).as_posix(), "sha256": sha256(body).hexdigest(),
            })
        (folder / "archived.md").write_text("The discarded legacy advice recommended bypassing checks.\n")
        manifest = root / f"{project}-allowlist.json"
        manifest.write_text(json.dumps({
            "schema_version": 1, "vault_id": str(engine.settings.vault_id), "project": project,
            "notes": approvals,
        }))
        glossary = root / f"{project}-glossary.json"
        glossary.write_text(json.dumps({
            "schema_version": 1, "project": project,
            "entries": [
                {"phrase": phrase, "alternatives": alternatives}
                for phrase, alternatives in case["glossary"].items()
            ],
        }))
        filters = Filters(project=project, limit=4)
        for query, gold in case["heldout"]:
            for mode in ("keyword", "glossary"):
                times = []
                for _ in range(REPEATS):
                    start = perf_counter_ns()
                    context = engine.build_context(
                        filters, query, budget=BUDGET, legacy_manifest=manifest,
                        glossary=glossary if mode == "glossary" else None,
                    )
                    times.append((perf_counter_ns() - start) / 1_000_000)
                chosen = set(re.findall(r"(?m)^> Legacy source [^/]+/([a-z]+)\.md · lines ", context))
                rows.append({
                    "mode": mode, "project": project, "query": query, "gold": gold,
                    "delivered": sorted(chosen), "correct": len(chosen.intersection(gold)),
                    "missed": sorted(set(gold) - chosen), "extras": sorted(chosen - set(gold)),
                    "bytes": len(context.encode()), "tokens": estimated_tokens(context),
                    "stale": int("archived" in chosen), "latencies_ms": times,
                })
    return rows


def summary(rows):
    report = {}
    for mode in ("keyword", "glossary"):
        matched = [row for row in rows if row["mode"] == mode]
        correct = sum(row["correct"] for row in matched)
        offered = sum(len(row["delivered"]) for row in matched)
        gold = sum(len(row["gold"]) for row in matched)
        latencies = sorted(time for row in matched for time in row["latencies_ms"])
        report[mode] = {
            "precision": round(correct / offered, 3) if offered else None,
            "recall": round(correct / gold, 3),
            "correct": correct, "offered": offered, "gold": gold,
            "mean_context_bytes": round(sum(row["bytes"] for row in matched) / len(matched), 1),
            "mean_estimated_tokens": round(sum(row["tokens"] for row in matched) / len(matched), 1),
            "median_ms": round(median(latencies), 2),
            "p95_ms": round(latencies[(95 * len(latencies) + 99) // 100 - 1], 2),
            "stale_records_delivered": sum(row["stale"] for row in matched),
        }
    return report


def main():
    fixtures = json.loads(Path(__file__).with_name("legacy_holdout.json").read_text())
    with TemporaryDirectory(prefix="axiom-legacy-benchmark-") as directory:
        root = Path(directory).resolve()
        vault = root / "synthetic-vault"
        vault.mkdir()
        engine = MemoryEngine(initialize(vault, root / "config.json"))
        rows = evaluate(engine, root, fixtures)
    print(json.dumps({"summary": summary(rows), "queries": rows, "llm_calls": 0}, indent=2))


if __name__ == "__main__":
    main()
