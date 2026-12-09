"""Summarize an ignored local contextual benchmark run."""

import json
from pathlib import Path
from statistics import mean, median, quantiles
import sys

from contextual_run import BUDGETS, CUTOFFS


def mean_field(rows, key):
    seen = [row[key] for row in rows if row.get(key) is not None]
    return round(mean(seen), 5) if seen else None


def latency(samples):
    if not samples:
        return None
    return {"p50": round(median(samples), 3),
            "p95": round(quantiles(samples, n=20, method="inclusive")[18], 3) if len(samples) > 1 else samples[0]}


def summarize(report):
    methods = {}
    cases = report["results"]
    for name in cases[0]["methods"]:
        rows = [case["methods"][name] for case in cases]
        result = {key: mean_field(rows, key) for key in (
            *(f"{metric}{k}" for k in CUTOFFS for metric in ("p", "r")), "mrr", "ndcg", "span_recall", "all_clauses",
        )}
        result["multilingual_r5"] = {language: mean_field(
            [row for row, case in zip(rows, cases, strict=True) if case["category"] == f"multilingual-{language}"], "r5"
        ) for language in ("de", "tr", "es")}
        for field in ("cold_ms", "warm_ms", "approx_build_ms"):
            result[field] = latency([row[field] for row in rows if row.get(field) is not None])
        result["warm_cpu_ms"] = mean_field(rows, "warm_cpu_ms")
        result["budgets"] = {}
        for budget in map(str, BUDGETS):
            packets = [row["packets"][budget] for row in rows]
            summary = {field: mean_field(packets, field) for field in (
                "span_recall", "all_clauses", "packet_tokens", "pack_cpu_ms", "status_correct",
                "unsupported_rejected", "supported_false_abstention",
            )}
            summary["pack_ms"] = latency([p["pack_ms"] for p in packets if "pack_ms" in p])
            summary["warm_with_pack_ms"] = latency([
                row["warm_ms"] + p["pack_ms"] for row, p in zip(rows, packets, strict=True) if "warm_ms" in row
            ])
            answers = [packet["model"] for packet in packets if "model" in packet]
            if answers:
                summary["answers"] = {"n": len(answers)} | {
                    field: mean_field(answers, field) for field in (
                        "correct", "all_values_literal", "prompt_tokens", "output_tokens", "model_ms",
                    )
                }
            result["budgets"][budget] = summary
        methods[name] = result
    return {key: report[key] for key in (
        "fixture_hash", "count", "peak_process_rss_mib", "index_bytes", "scored_model_combinations", "prompt_cache_entries",
    )} | {"methods": methods}


if __name__ == "__main__":
    print(json.dumps(summarize(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
