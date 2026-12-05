#!/usr/bin/env python3
"""Find the highest measured serving goodput that meets a common p95 latency budget."""

import argparse
import json
import math
from pathlib import Path


def fixtures(trace):
    by_prompt = {}
    for row in trace["samples"]:
        prompt = row["prompt"]
        ids = tuple(row["tokens"])
        previous = by_prompt.setdefault(prompt, ids)
        if previous != ids or not ids:
            raise ValueError("Token sequences differ for the same prompt")
    return by_prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-token-ms", type=float, required=True)
    parser.add_argument("--inter-token-ms", type=float, required=True)
    parser.add_argument("--minimum-seconds", type=float, default=20.0)
    parser.add_argument("trace", nargs="+", type=Path)
    args = parser.parse_args()
    bounds = (args.first_token_ms, args.inter_token_ms, args.minimum_seconds)
    if any(not math.isfinite(value) or value <= 0 for value in bounds):
        parser.error("latency bounds and minimum duration must be positive and finite")

    workloads = [(path, json.loads(path.read_text(encoding="utf-8"))) for path in args.trace]
    baseline = workloads[0][1]
    expected = fixtures(baseline)
    comparable = ("concurrency", "gpu_memory_fraction", "gpu_memory_total_bytes", "context", "fixture_sha256")
    engines = {}
    for path, trial in workloads:
        if any(trial.get(key) != baseline.get(key) for key in comparable) or fixtures(trial) != expected:
            raise ValueError(f"Workload or GPU configuration differs in {path}")
        if len(trial["samples"]) != trial["requests"]:
            raise ValueError(f"Incomplete workload in {path}")
        duration = trial["duration_s"]
        first = trial["first_token_ms_p95"]
        gap = trial["inter_token_ms_p95"]
        if any(not math.isfinite(value) or value <= 0 for value in (duration, first, gap)):
            raise ValueError(f"Invalid measurements in {path}")
        warm_enough = duration >= args.minimum_seconds
        first_ok = first <= args.first_token_ms
        gap_ok = gap <= args.inter_token_ms
        engines.setdefault(trial["engine"], []).append({
            "trace": str(path), "requests": trial["requests"], "arrival_rate": trial["arrival_rate"],
            "duration_s": duration, "p95_first_token_ms": first, "p95_inter_token_ms": gap,
            "tokens_per_second": trial["aggregate_tokens_s"],
            "peak_added_gpu_memory_bytes": trial["gpu_memory_peak_bytes"] - trial["gpu_memory_baseline_bytes"],
            "meets_budget": warm_enough and first_ok and gap_ok,
        })

    for engine, trials in engines.items():
        eligible = [trial for trial in trials if trial["meets_budget"]]
        print(json.dumps({
            "engine": engine,
            "maximum_measured_goodput": max(eligible, key=lambda row: row["tokens_per_second"], default=None),
            "trials": trials,
        }))


if __name__ == "__main__":
    main()
