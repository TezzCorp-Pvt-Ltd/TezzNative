#!/usr/bin/env python3
"""Measure matched FP32 stories260K generation on Windows or Linux."""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from pathlib import Path


MODEL_SHA256 = "047bf46455a544931cff6fef14d7910154c56afbc23ab1c5e56a72e69912c04b"
PROMPTS = ("Once upon a time", "One day a little girl")


def communicate_with_peak_tree(proc):
    import psutil

    root = psutil.Process(proc.pid)
    peak = 0
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(proc.communicate, timeout=120)
        while True:
            try:
                stdout, stderr = result.result(timeout=0.05)
                return stdout, stderr, peak
            except FutureTimeoutError:
                try:
                    children = root.children(recursive=True)
                except psutil.NoSuchProcess:
                    continue
                rss = 0
                for process in (root, *children):
                    try:
                        rss += process.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                peak = max(peak, rss)


def windows_peak_rss(handle):
    import ctypes
    from ctypes import wintypes

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("page_faults", wintypes.DWORD),
            ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
            ("peak_paged_pool", ctypes.c_size_t), ("paged_pool", ctypes.c_size_t),
            ("peak_nonpaged_pool", ctypes.c_size_t), ("nonpaged_pool", ctypes.c_size_t),
            ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t),
        ]

    query_memory = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query_memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD)
    counters = ProcessMemoryCounters()
    counters.size = ctypes.sizeof(counters)
    if not handle or not query_memory(handle, ctypes.byref(counters), counters.size):
        raise ctypes.WinError(ctypes.get_last_error())
    return counters.peak_working_set


def run_windows(command, measure_tree=False):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as proc:
        handle = kernel.OpenProcess(0x0410, False, proc.pid)
        try:
            tree_peak = 0
            if measure_tree:
                stdout, stderr, tree_peak = communicate_with_peak_tree(proc)
            else:
                stdout, stderr = proc.communicate(timeout=120)
            peak = max(tree_peak, windows_peak_rss(handle) if proc.returncode == 0 else 0)
            return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr), peak
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise
        finally:
            if handle:
                kernel.CloseHandle(handle)


def run_process(command, rss_path, measure_tree=False):
    start = time.perf_counter_ns()
    if os.name == "nt":
        result, rss = run_windows(command, measure_tree)
    else:
        result = subprocess.run(
            ["/usr/bin/time", "-f", "%M", "-o", str(rss_path), *command],
            capture_output=True, text=True, timeout=120,
        )
        rss = int(rss_path.read_text().splitlines()[-1]) * 1024
    wall_ns = time.perf_counter_ns() - start
    if result.returncode:
        raise RuntimeError(f"{command!r} exited {result.returncode}\n{result.stderr}\n{result.stdout}")
    return result.stdout, wall_ns, rss


def run(command, rss_path):
    stdout, wall_ns, rss = run_process(command, rss_path)
    fields = defaultdict(list)
    for line in stdout.splitlines():
        name, value = line.split()
        fields[name].append(int(value))
    return fields, wall_ns, rss


def p95(samples):
    return sorted(samples)[math.ceil(len(samples) * 0.95) - 1]


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["prompt"], row["output_count"], row["engine"]].append(row)
    output = []
    for (prompt, count, engine), samples in groups.items():
        summary = {"prompt": prompt, "output_count": count, "engine": engine}
        for field in ("wall_ns", "model_init_ns", "prefill_ns", "first_token_ns",
                      "decode_tokens_s", "peak_host_bytes"):
            values = [sample[field] for sample in samples]
            summary[field + "_median"] = statistics.median(values)
            summary[field + "_p95"] = p95(values)
        summary["inter_token_p95_ns"] = p95(
            [duration for sample in samples for duration in sample["decode_ns"]]
        )
        output.append(summary)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "tezz", "reference", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--tezz-cuda", type=Path, help="also compare CUDA on both engines")
    parser.add_argument("--iterations", type=int, default=15)
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be positive")
    model, tezz, reference = [path.resolve(strict=True) for path in (args.model, args.tezz, args.reference)]
    tezz_cuda = args.tezz_cuda.resolve(strict=True) if args.tezz_cuda else None
    if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA256:
        parser.error("model SHA-256 differs from the pinned stories260K fixture")
    rows = []
    with tempfile.TemporaryDirectory() as scratch:
        rss_path = Path(scratch) / "rss"
        for prompt in PROMPTS:
            warmup, _, _ = run([str(reference), str(model), "1", prompt], rss_path)
            prompt_ids = warmup["prompt_token"]
            for count in (32, 128 - len(prompt_ids)):
                commands = [
                    ("llama.cpp", [str(reference), str(model), str(count), prompt]),
                    ("TezzNative", [str(tezz), str(model), str(count), *map(str, prompt_ids)]),
                ]
                if tezz_cuda:
                    commands.extend([
                        ("llama.cpp CUDA", [str(reference), str(model), str(count), prompt, "--cuda"]),
                        ("TezzNative CUDA", [str(tezz_cuda), str(model), str(count), *map(str, prompt_ids)]),
                    ])
                expected = None
                for iteration in range(args.iterations):
                    pair = commands if iteration % 2 == 0 else commands[::-1]
                    for engine, command in pair:
                        fields, wall, rss = run(command, rss_path)
                        tokens, decode = fields["token"], fields["decode_ns"]
                        if (len(tokens) != count or len(decode) != count - 1 or min(decode) <= 0
                                or (engine.startswith("llama.cpp") and fields["prompt_token"] != prompt_ids)):
                            raise RuntimeError(f"{engine}: invalid samples for {prompt!r}, {count} tokens")
                        if expected is None:
                            expected = tokens
                        if tokens != expected:
                            index = next(i for i, (a, b) in enumerate(zip(tokens, expected)) if a != b)
                            raise RuntimeError(f"{engine}: token {index} differs for {prompt!r}, {count} tokens")
                        rows.append({
                            "prompt": prompt, "prompt_ids": prompt_ids, "output_count": count,
                            "engine": engine, "iteration": iteration + 1, "command": command,
                            "wall_ns": wall, "peak_host_bytes": rss, "tokens": tokens,
                            "decode_ns": decode, "decode_tokens_s": len(decode) * 1e9 / sum(decode),
                            **{name: fields[name][0] for name in ("model_init_ns", "prefill_ns", "first_token_ns")},
                        })
    args.out.mkdir(parents=True, exist_ok=True)
    summary = summarize(rows)
    with (args.out / "decoder-trained-summary.csv").open("w", newline="", encoding="utf-8") as dst:
        writer = csv.DictWriter(dst, fieldnames=summary[0].keys())
        writer.writeheader()
        writer.writerows(summary)
    record = {
        "system": platform.platform(), "processor": platform.processor(),
        "affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None,
        "model_sha256": MODEL_SHA256, "model_file_bytes": model.stat().st_size,
        "executables": {str(path): {"bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                        for path in (tezz, reference, tezz_cuda) if path},
        "iterations": args.iterations, "samples": rows,
    }
    (args.out / "decoder-trained-raw.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
