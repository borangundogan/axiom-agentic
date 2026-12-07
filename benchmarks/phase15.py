"""Exercise the installed AXIOM CLI and score realistic, synthetic workflows."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter_ns
from uuid import NAMESPACE_URL, uuid5

from axiom.context import estimated_tokens, render_context
from axiom.engine import MemoryEngine
from axiom.models import Filters, Lifecycle
from axiom.storage import load_settings

BUDGET = 1200
LIMIT = 4
REPEATS = 7
RECORD_LINE = re.compile(r"(?m)^> Record ([0-9a-f-]{36}) · revision ")
CLI = Path(sys.executable).parent / "axiom"
FIXTURE = Path(__file__).with_suffix(".json")


def cli(config, *args):
    result = subprocess.run(
        [CLI, "--config", config, *args], check=True, text=True, capture_output=True,
        cwd=config.parent,
    )
    return result.stdout


def exercise(root, config, vault, fixture):
    project, domain = fixture["project"], fixture["domain"]
    note = vault / fixture["note"]
    note.write_text("# Mock legacy source\n\nlegacyonlycanary\n", encoding="utf-8")
    before = sha256(note.read_bytes()).digest()
    print(f"\n=== {project} ===", file=sys.stderr, flush=True)

    def invoke(verb, *args):
        return json.loads(cli(config, verb, *args, "--project", project))

    keys = {}

    def add(key, category, kind, title, body, *extra):
        created = invoke("add", "--type", kind, "--domain", category, "--title", title,
                         "--text", body, *extra)["memory"]
        keys[created["id"]] = key
        return created["id"]

    old_key, old_title, old_body = fixture["old"]
    original = add(old_key, domain, "decision", old_title, old_body, "--verification", "confirmed")
    revised = invoke("edit", original, "--revision", "1",
                     "--text", old_body + " Mark this as the initial pilot choice.")
    assert revised["memory"]["revision"] == 2
    assert len(invoke("history", original)) == 2
    print("Created decision r1, edited it to r2, and recovered both revisions.", file=sys.stderr)
    for key, category, kind, title, body in fixture["records"]:
        add(key, category, kind, title, body)
    update_key, title, content = fixture["update"]
    payload = root / f"{project}-update.json"
    payload.write_text(json.dumps({
        "schema_version": 1, "session_id": str(uuid5(NAMESPACE_URL, f"axiom-phase15/{project}")),
        "project": project, "originating_agent": "synthetic-pilot",
        "items": [{
            "title": title, "content": content, "memory_type": "decision", "domain": domain,
            "supersedes": original, "source_references": [{"kind": "note", "target": note.name}],
        }],
    }), encoding="utf-8")
    draft, = invoke("import", str(payload))
    pending = draft["memory"]["id"]
    keys[pending] = update_key
    assert pending not in cli(config, "context", "--project", project, "--task", title)
    print("Imported replacement as a draft. Context still omitted the proposed revision.", file=sys.stderr)
    approved = invoke("review", pending, "--revision", "1", "--approve", "--verification", "confirmed",
                      "--reviewer", "pilot-operator")
    assert approved["memory"]["revision"] == 2
    assert invoke("get", original)["memory"]["lifecycle"] == "superseded"
    print("Simulated approval 1/2: replacement active, preceding decision superseded.", file=sys.stderr)

    handoff_key, handoff_title, handoff_text = fixture["handoff"]
    handoff_body = root / f"{project}-handoff.md"
    handoff_body.write_text(handoff_text + "\n", encoding="utf-8")
    handoff = invoke("handoff", "--domain", domain, "--agent", "synthetic-pilot", "--title",
                     handoff_title, "--file", str(handoff_body), "--related", pending)["memory"]["id"]
    keys[handoff] = handoff_key
    assert handoff not in cli(config, "context", "--project", project, "--task", handoff_title)
    invoke("review", handoff, "--revision", "1", "--approve", "--reviewer", "pilot-operator")
    # Each CLI call launches a fresh process, so the receiving session reads from disk.
    context = cli(config, "context", "--project", project, "--task", handoff_title)
    assert handoff in context and handoff_text in context and original not in context
    assert not invoke("search", "legacyonlycanary")
    assert note.name in cli(config, "context", "--project", project, "--task", title)
    assert sha256(note.read_bytes()).digest() == before
    print("Simulated approval 2/2: fresh CLI process resumed from the handoff.", file=sys.stderr)
    print(context, file=sys.stderr, flush=True)
    (root / f"{project}-context.md").write_text(context, encoding="utf-8")
    return keys


def timed(call):
    start = perf_counter_ns()
    body = call()
    return body, (perf_counter_ns() - start) / 1_000_000


def evaluate(root, config, fixtures, identities):
    samples = []
    settings = load_settings(config)
    for mode in ("history", "fts", "fts+domain"):
        # An empty derived state makes the first search per project build its own index.
        engine = MemoryEngine(settings.model_copy(update={"state": root / mode}))
        for project_data in fixtures:
            project = project_data["project"]
            keys = identities[project]
            history = sorted(
                (row for row in engine.export_memories(project, lifecycle=None)
                 if row.memory.lifecycle != Lifecycle.DRAFT),
                key=lambda row: keys[str(row.memory.id)],
            )
            stale = {
                str(row.memory.id) for row in history
                if row.memory.lifecycle in {Lifecycle.SUPERSEDED, Lifecycle.ARCHIVED}
            }
            for index, task in enumerate(project_data["tasks"]):
                filters = Filters(project=project, limit=LIMIT,
                                  domain=project_data["domain"] if mode == "fts+domain" else None)

                def render():
                    if mode == "history":
                        rows = engine.export_memories(project, lifecycle=None)
                        published = sorted(
                            (row for row in rows if row.memory.lifecycle != Lifecycle.DRAFT),
                            key=lambda row: keys[str(row.memory.id)],
                        )
                        return render_context(project, published, BUDGET)
                    return engine.build_context(filters, task["query"], budget=BUDGET)

                first, first_ms = timed(render)
                warm_ms = []
                for _ in range(REPEATS):
                    body, duration = timed(render)
                    assert body == first
                    warm_ms.append(duration)
                ids = RECORD_LINE.findall(first)
                selected = sorted(keys[record_id] for record_id in ids)
                gold = sorted(task["gold"])
                samples.append({
                    "mode": mode, "project": project, "query": task["query"], "gold": gold,
                    "included": selected, "matches": len(set(selected).intersection(gold)),
                    "stale": sum(record_id in stale for record_id in ids),
                    "bytes": len(first.encode("utf-8")), "estimated_tokens": estimated_tokens(first),
                    "cold_ms": round(first_ms, 3) if index == 0 else None, "warm_ms": warm_ms,
                })
    return samples


def summarize(rows):
    results = {}
    for mode in ("history", "fts", "fts+domain"):
        selected = [row for row in rows if row["mode"] == mode]
        true = sum(row["matches"] for row in selected)
        offered = sum(len(row["included"]) for row in selected)
        gold = sum(len(row["gold"]) for row in selected)
        warm = sorted(ms for row in selected for ms in row["warm_ms"])
        results[mode] = {
            "precision": round(true / offered, 3), "recall": round(true / gold, 3),
            "correct": true, "offered": offered, "gold": gold,
            "stale": sum(row["stale"] for row in selected),
            "mean_bytes": round(sum(row["bytes"] for row in selected) / len(selected), 1),
            "mean_estimated_tokens": round(sum(row["estimated_tokens"] for row in selected) / len(selected), 1),
            "first_ms_median": round(median(row["cold_ms"] for row in selected if row["cold_ms"] is not None), 2),
            "warm_ms_median": round(median(warm), 2),
            "warm_ms_p95": round(warm[math.ceil(0.95 * len(warm)) - 1], 2),
        }
    return results


def run(root):
    root = root.resolve()
    vault = root / "synthetic-vault"
    vault.mkdir()
    config = root / "config.json"
    cli(config, "init", "--vault", str(vault))
    fixtures = json.loads(FIXTURE.read_text(encoding="utf-8"))
    identities = {
        project["project"]: exercise(root, config, vault, project)
        for project in fixtures
    }
    rows = evaluate(root, config, fixtures, identities)
    return {
        "queries": len(rows) // 3, "warm_repetitions_per_query": REPEATS,
        "simulated_approvals": 2 * len(fixtures), "actual_user_approvals": 0, "llm_calls": 0,
        "summary": summarize(rows), "queries_detail": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep-dir", type=Path, help="new directory for the disposable vault and demo files")
    args = parser.parse_args()
    if args.keep_dir:
        args.keep_dir.mkdir()
        results = run(args.keep_dir)
    else:
        with tempfile.TemporaryDirectory(prefix="axiom-phase15-") as directory:
            results = run(Path(directory))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
