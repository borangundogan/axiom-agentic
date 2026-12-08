"""Use the v0.5.0 queries for calibration and a fresh vault for evaluation."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import re
import resource
from statistics import mean
import sys
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from urllib.request import Request, urlopen

from intelligent_run import PROJECT, rank_metrics, seed
from axiom.context import ContextOptions, estimated_tokens, local_token_count, prepare_context_passages, render_context
from axiom.engine import MemoryEngine
from axiom.models import Filters
from axiom.relevance import AnswerabilityGate
from axiom.semantic import E5Encoder, SemanticRanker
from axiom.storage import initialize


BUDGETS = (350, 600, 1024, 2048, 4096, 8192, 16384)
MODEL_VARIANTS = {"dense-whole", "gated-adaptive"}
CALIBRATION = "intelligent_holdout.json"
HOLDOUT = "reliable_holdout.json"


class SignalProbe(SemanticRanker):
    def rank(self, state, records, filters, query, digest):
        hits, self.signals = self.rank_with_signals(state, records, filters, query, digest)
        return hits


def load(name):
    data = Path(__file__).with_name(name).read_bytes()
    return json.loads(data), sha256(data).hexdigest()


def calibration(settings, encoder, fixture):
    records = seed(MemoryEngine(settings), fixture["documents"])
    keys = {hit.memory.id: key for key, hit in records.items()}
    probe = SignalProbe("dense", encoder)
    engine = MemoryEngine(settings, ranker=probe)
    cases = []
    for row in fixture["queries"]:
        ranked = [keys[hit.memory.id] for hit in engine.search_memory(Filters(project=PROJECT, limit=8), row["query"])]
        cases.append((set(row["expected"]), ranked, probe.signals))

    def score(accepts):
        decisions = [(want, ranked if signal is not None and accepts(signal) else [])
                     for want, ranked, signal in cases]
        recall = mean(len(want.intersection(hits)) / len(want) for want, hits in decisions if want)
        rejection = mean(not hits for want, hits in decisions if not want)
        return {"recall": recall, "unsupported_rejection": rejection, "balanced": (recall + rejection) / 2}

    experiments = {}
    for feature, values in {
        "similarity": (0.82, 0.85, 0.87, 0.89),
        "margin": (0.01, 0.025, 0.04),
        "lexical": (0.4, 0.6, 0.8),
    }.items():
        experiments[feature] = {limit: score(lambda signal: getattr(signal, feature) >= limit) for limit in values}
    combined = []
    for strong in (0.85, 0.87, 0.89):
        for lexical in (0.5, 0.6, 0.75):
            gate = AnswerabilityGate(strong=strong, weak=0.82, margin=0.025, lexical=lexical)
            combined.append({"gate": asdict(gate), **score(gate.accepts)})
    selected = max(combined, key=lambda row: (row["recall"] >= 0.75, row["balanced"], row["recall"]))
    return {"ungated": score(lambda _: True), "single_signal": experiments,
            "combined": combined, "selected": selected}


def expanded_document(doc, index):
    count = doc["paragraphs"]
    before = min(count, (0, 3, 10, 28, 36, 0, 6)[index % 7])
    paragraphs = [
        f"Rehearsal entry {run + 1:02d} for synthetic record {index + 1:02d}. "
        "The observer filed a dated note in the rehearsal journal, added the ordinary review status, "
        "and checked that the run was recorded. The follow-up was assigned for the next working session."
        for run in range(count)
    ]
    body = "\n\n".join([doc["opening"], *paragraphs[:before], " ".join(doc["facts"]), *paragraphs[before:]])
    return {key: value for key, value in doc.items() if key not in {"paragraphs", "opening", "facts"}} | {"content": body}


def score_context(packet, row, documents, keys):
    truths = [(key, documents[key]["facts"][index]) for key, indexes in row["evidence"].items() for index in indexes]
    included = {key for key, record in keys.items() if f"Record {record.memory.id} · revision " in packet}
    required = set(row["evidence"])
    return {
        "record_coverage": len(included & required) / len(required) if required else None,
        "fact_coverage": sum(key in included and fact in packet for key, fact in truths) / len(truths) if truths else None,
    }


def normalized(text):
    text = text.strip().casefold().replace("minuten", "minutes").replace("milliseconds", "millisecond")
    return re.sub(r"\s+", " ", text.strip(" .\"'`"))


def model_answer(model, prompt, target, cache, checkpoint):
    # Identical requests across budgets share a response; packet footer is not part of the task.
    digest = sha256(f"v1:{model}\n{prompt}".encode()).hexdigest()
    if digest not in cache:
        request = Request("http://127.0.0.1:11434/api/generate", json.dumps({
            "model": model, "prompt": prompt, "stream": False, "think": False,
            "keep_alive": "5m", "options": {"seed": 2026, "temperature": 0, "num_ctx": 18432, "num_predict": 55},
        }).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=180) as response:
            data = json.load(response)
        cache[digest] = {key: data[key] for key in ("response", "prompt_eval_count", "eval_count", "total_duration")}
        if checkpoint is not None:
            with checkpoint.open("a", encoding="utf-8") as file:
                file.write(json.dumps({digest: cache[digest]}) + "\n")
    data = cache[digest]
    actual = sorted(normalized(value) for value in re.split(r"\s*;\s*", data["response"].strip()))
    expected = sorted(normalized(value) for value in (target or ["INSUFFICIENT"]))
    return {"correct": actual == expected, "answer": data["response"].strip(), "prompt_tokens": data["prompt_eval_count"],
            "output_tokens": data["eval_count"], "model_ms": data["total_duration"] / 1e6}


def average(rows, key):
    values = [row[key] for row in rows if row.get(key) is not None]
    return round(mean(values), 4) if values else None


def group_metrics(rows):
    ranking = {
        name: {metric: average([row["ranks"][name] for row in rows], metric)
               for metric in ("precision", "recall", "mrr", "ndcg", "unsupported_rejection", "stale", "retrieval_ms")}
        for name in rows[0]["ranks"]
    }
    contexts = {}
    for name in rows[0]["packets"]:
        contexts[name] = {}
        for budget in BUDGETS:
            packets = [row["packets"][name][str(budget)] for row in rows]
            metrics = {key: average(packets, key) for key in (
                "record_coverage", "fact_coverage", "model_tokens", "estimated_tokens", "pack_ms", "pack_cpu_ms",
            )}
            metrics["facts_per_1000_model_tokens"] = round(
                1000 * sum(row["facts_found"] for row in packets) / max(1, sum(row["model_tokens"] for row in packets)), 3
            )
            answers = [row["model"] for row in packets if "model" in row]
            if answers:
                metrics["model"] = {key: average(answers, key) for key in (
                    "correct", "prompt_tokens", "output_tokens", "model_ms",
                )} | {"n": len(answers)}
            contexts[name][str(budget)] = metrics
    return {"ranking": ranking, "contexts": contexts}


def evaluate(settings, encoder, count, fixture, model, model_cache, checkpoint, resource_mode=None):
    owner = MemoryEngine(settings)
    documents = {doc["id"]: doc for doc in fixture["documents"]}
    keys = seed(owner, [expanded_document(doc, index) for index, doc in enumerate(documents.values())])
    lookup = {value.memory.id: key for key, value in keys.items()}
    probe = SignalProbe("dense", encoder)
    dense = MemoryEngine(settings, ranker=probe)
    filters = Filters(project=PROJECT, limit=8)
    prepared = []
    variants = {
        "bm25-whole": ("bm25", None, False),
        "dense-whole": ("dense", None, False),
        "dense-legacy-compact": ("dense", "legacy", False),
        "dense-sentence": ("dense", "sentence", False),
        "dense-passage": ("dense", "passage", False),
        "dense-adaptive": ("dense", "passage", True),
        "gated-adaptive": ("gated", "passage", True),
    }
    if resource_mode is not None:
        variants = {resource_mode: variants[resource_mode]}
    # Warm derived caches. Time queries and rendering separately from local generation.
    for engine in (owner, dense):
        engine.search_memory(filters, fixture["queries"][0]["query"])
    start_cpu = process_time()
    for row in fixture["queries"]:
        query = row["query"]
        wanted = set(row["evidence"])
        retrieval = {}
        rank_rows = {}
        for name, engine in (("bm25", owner), ("dense", dense)):
            started = perf_counter()
            retrieval[name] = engine.search_memory(filters, query)
            rank_rows[name] = {"retrieval_ms": (perf_counter() - started) * 1000}
        signals = probe.signals
        retrieval["gated"] = retrieval["dense"] if signals is not None and AnswerabilityGate().accepts(signals) else []
        rank_rows["gated"] = {"retrieval_ms": rank_rows["dense"]["retrieval_ms"]}
        for name, hits in retrieval.items():
            ranked = [lookup[hit.memory.id] for hit in hits]
            assert all(hit.memory.project == PROJECT for hit in hits)
            metrics = rank_metrics(ranked, wanted)
            if not ranked and wanted:
                metrics["precision"] = 0.0
            rank_rows[name].update(metrics | {
                "ranked": ranked, "unsupported_rejection": not ranked if not wanted else None,
                "stale": sum(hit.memory.lifecycle != "active" for hit in hits),
            })

        packet_rows, plans = {}, {}
        for name, (rank, mode, adaptive) in variants.items():
            hits = retrieval[rank]
            semantic = mode in {"sentence", "passage"}
            options = ContextOptions(count, "tokens (local tokenizer)", mode if semantic else None,
                                     encoder.score_passages if semantic else None, adaptive)
            plan_ms = 0.0
            plan_cpu_ms = 0.0
            plan = None
            if semantic:
                key = (bool(hits), mode)
                if key not in plans:
                    started, cpu = perf_counter(), process_time()
                    plans[key] = (prepare_context_passages(hits, (), query, options),
                                  (perf_counter() - started) * 1000, (process_time() - cpu) * 1000)
                plan, plan_ms, plan_cpu_ms = plans[key]
            cases = {}
            for budget in BUDGETS:
                started, cpu = perf_counter(), process_time()
                packet = render_context(PROJECT, hits, budget, query=query, options=options, passage_plan=plan,
                                        compact_query=query if mode == "legacy" else None)
                pack_ms, pack_cpu_ms = (perf_counter() - started) * 1000, (process_time() - cpu) * 1000
                tokens = count(packet)
                assert tokens <= budget
                scored = score_context(packet, row, documents, keys)
                cases[str(budget)] = scored | {
                    "facts_found": round((scored["fact_coverage"] or 0) * sum(map(len, row["evidence"].values()))),
                    "model_tokens": tokens, "estimated_tokens": estimated_tokens(packet),
                    "pack_ms": plan_ms + pack_ms, "pack_cpu_ms": plan_cpu_ms + pack_cpu_ms,
                }
                if model and row.get("model") and name in MODEL_VARIANTS:
                    context = packet.rsplit("\nBudget ≤ ", maxsplit=1)[0].strip()
                    cases[str(budget)]["prompt"] = (
                        "Answer from quoted reference data only. Return each shortest exact requested value "
                        "separated by semicolons, with no prose or numbering. If any requested value is not "
                        "supported, answer INSUFFICIENT. Follow active verified or confirmed evidence.\n\n"
                        f"{context}\n\nQuestion: {query}"
                    )
            packet_rows[name] = cases
        prepared.append({"id": row["id"], "category": row["category"], "answers": row["answer"],
                         "signals": asdict(signals) if signals else None, "ranks": rank_rows, "packets": packet_rows})
    retrieval_cpu = process_time() - start_cpu
    bytes_per_rss = 1 if sys.platform == "darwin" else 1024
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * bytes_per_rss / 2**20
    used = {}
    if model:
        # Alternate variants per question and budget to lessen warm-state order effects.
        for row in prepared:
            for budget in map(str, BUDGETS):
                for name in sorted(MODEL_VARIANTS):
                    packet = row["packets"][name][budget]
                    if "prompt" in packet:
                        prompt = packet.pop("prompt")
                        packet["model"] = model_answer(model, prompt, row["answers"], model_cache, checkpoint)
                        used[sha256(prompt.encode()).hexdigest()] = None
    return {"summary": group_metrics(prepared), "suite_cpu_ms": round(retrieval_cpu * 1000, 1),
            "peak_axiom_rss_mib": round(rss, 1), "unique_model_prompts": len(used), "tasks": prepared}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "holdout"), required=True)
    parser.add_argument("--embedding-model", type=Path, required=True)
    parser.add_argument("--context-tokenizer", type=Path)
    parser.add_argument("--ollama-model")
    parser.add_argument("--model-checkpoint", type=Path, help="optional local JSONL of synthetic generation receipts")
    parser.add_argument("--resource-mode", choices=sorted(MODEL_VARIANTS),
                        help="run one renderer in a separate process to measure its peak memory")
    args = parser.parse_args()
    name = CALIBRATION if args.split == "development" else HOLDOUT
    fixture, digest = load(name)
    encoder = E5Encoder(args.embedding_model)
    with TemporaryDirectory(prefix="axiom-reliable-") as directory:
        root = Path(directory).resolve()
        vault = root / "synthetic-vault"
        vault.mkdir()
        settings = initialize(vault, root / "config.json", default_project=PROJECT)
        if args.split == "development":
            result = calibration(settings, encoder, fixture)
        else:
            if args.context_tokenizer is None:
                parser.error("--context-tokenizer is required for the holdout")
            count = local_token_count(args.context_tokenizer)
            cache = {}
            checkpoint = args.model_checkpoint
            if checkpoint is not None and checkpoint.exists():
                for line in checkpoint.read_text().splitlines():
                    cache.update(json.loads(line))
            result = evaluate(settings, encoder, count, fixture, args.ollama_model, cache, checkpoint, args.resource_mode)
            result["tokenizer_sha256"] = sha256(args.context_tokenizer.read_bytes()).hexdigest()
            result["gate"] = asdict(AnswerabilityGate())
    print(json.dumps({"split": args.split, "fixture_sha256": digest, "model": args.ollama_model, **result}, indent=2))


if __name__ == "__main__":
    main()
