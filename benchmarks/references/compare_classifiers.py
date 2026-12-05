#!/usr/bin/env python3
"""Measure the matched dense and CNN training fixtures and validate Tezz exports."""

import argparse
import csv
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

from compare_stories260k import p95, run_process


FIXTURES = {"dense_classifier": (12, 32), "cnn_classifier": (8, 16)}


@contextmanager
def gpu_memory(executable):
    measurements = {}
    if not executable:
        yield measurements
        return
    command = [executable, "--id=0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]
    baseline = int(subprocess.check_output(command, text=True, timeout=15).strip())
    with tempfile.TemporaryFile(mode="w+b") as output:
        monitor = subprocess.Popen([*command, "--loop-ms=25"], stdout=output, stderr=subprocess.DEVNULL)
        try:
            yield measurements
        finally:
            if monitor.poll() is None:
                monitor.terminate()
            monitor.wait(timeout=15)
            output.seek(0)
            rows = [int(line) for line in output if line.strip().isdigit()]
            if not rows:
                raise RuntimeError("nvidia-smi collected no device memory samples")
            growth = max(0, max(rows) - baseline)
            measurements.update(gpu_baseline_bytes=baseline * 1024**2,
                                gpu_peak_growth_bytes=growth * 1024**2, gpu_samples=len(rows))


def sample(command, rss_file, gpu_monitor=None, **metadata):
    with gpu_memory(gpu_monitor) as memory:
        stdout, wall_ns, rss = run_process(command, rss_file, measure_tree=metadata.get("engine") == "PyTorch")
    fields = defaultdict(list)
    for line in stdout.splitlines():
        name, *values = line.split()
        fields[name].append(" ".join(values))
    return {
        **metadata, "command": command, "wall_ns": wall_ns, "peak_host_bytes": rss,
        "fields": fields, **memory,
    }


def summarize(samples):
    groups = defaultdict(list)
    for row in samples:
        groups[row["fixture"], row["device"], row["engine"]].append(row)
    for (fixture, device, engine), rows in groups.items():
        yield {
            "fixture": fixture, "device": device, "engine": engine, "runs": len(rows),
            "time_to_target_ns_median": statistics.median(int(row["fields"]["time_to_target_ns"][0]) for row in rows),
            "warm_step_ns_median": statistics.median(int(n) for row in rows for n in row["fields"]["step_ns"][1:]),
            "warm_step_ns_p95": p95([int(n) for row in rows for n in row["fields"]["step_ns"][1:]]),
            "warm_samples_per_second": statistics.median(
                row["batch_size"] * 1e9 / int(n) for row in rows for n in row["fields"]["step_ns"][1:]),
            "cpu_samples": rows[0]["cpu_samples"],
            "cuda_samples": rows[0]["batch_size"] - rows[0]["cpu_samples"],
            "validation_ns_median": statistics.median(int(n) for row in rows for n in row["fields"]["validation_ns"]),
            "validation_ns_p95": p95([int(n) for row in rows for n in row["fields"]["validation_ns"]]),
            "cold_process_ns_median": statistics.median(row["wall_ns"] for row in rows),
            "peak_host_bytes": max(row["peak_host_bytes"] for row in rows),
            "peak_gpu_growth_bytes": max((row.get("gpu_peak_growth_bytes", 0) for row in rows), default=0),
            "batch_upload_ns_median": statistics.median([int(n) for row in rows for n in row["fields"].get("batch_upload_ns", [])] or [0]),
            "gradient_join_ns_median": statistics.median(
                [int(n) for row in rows for n in row["fields"].get("gradient_join_ns", [])] or [0]),
            "peak_framework_allocated_bytes": max(int(row["fields"].get("peak_framework_allocated_bytes", [0])[0]) for row in rows),
            "peak_framework_reserved_bytes": max(int(row["fields"].get("peak_framework_reserved_bytes", [0])[0]) for row in rows),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("tezz-dir", "libtorch-dir", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=15)
    parser.add_argument("--cuda", action="store_true")
    parser.add_argument("--combined", action="store_true",
                        help="also compare an even CPU/CUDA split with one update on CUDA")
    parser.add_argument("--sample-gpu", action="store_true", help="sample device-wide VRAM with nvidia-smi")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be positive")
    if args.combined and not args.cuda:
        parser.error("--combined requires --cuda")
    monitor = shutil.which("nvidia-smi") if args.sample_gpu else None
    if args.sample_gpu and (not args.cuda or not monitor):
        parser.error("--sample-gpu requires --cuda and nvidia-smi")
    args.out.mkdir(parents=True, exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    samples, checks = [], []
    with tempfile.TemporaryDirectory() as scratch:
        rss_file = Path(scratch) / "rss"
        for fixture, (steps, batch) in FIXTURES.items():
            tezz = str((args.tezz_dir / (fixture + suffix)).resolve(strict=True))
            libtorch = str((args.libtorch_dir / (fixture + "_libtorch" + suffix)).resolve(strict=True))
            reference = str(Path(__file__).with_name(fixture + ".py").resolve())
            for trial in range(1, args.iterations + 1):
                devices = ["cpu", "cuda"] if args.cuda else ["cpu"]
                if args.combined:
                    devices.append("combined")
                for device in devices if trial % 2 else reversed(devices):
                    export = (args.out / f"{fixture}-{device}.safetensors").resolve()
                    actual_device = "cpu" if device == "cpu" else "cuda"
                    split = batch // 2 if device == "combined" else (batch if device == "cpu" else 0)
                    split_args = ["--cpu-samples", str(split)] if device == "combined" else []
                    tezz_args = ["--cuda"] if actual_device == "cuda" else []
                    meta = {"fixture": fixture, "device": device, "trial": trial,
                            "cpu_samples": split, "batch_size": batch}
                    commands = [
                        ("TezzNative", [tezz, *tezz_args, *split_args, "--timing", "--export", str(export)]),
                        ("PyTorch", [sys.executable, reference, "--device", actual_device, *split_args, "--compare-export", str(export)]),
                        ("LibTorch", [libtorch, "--device", actual_device, *split_args]),
                    ]
                    if trial % 2 == 0:
                        commands[1:] = reversed(commands[1:])
                    gpu = monitor if actual_device == "cuda" else None
                    results = [sample(command, rss_file, gpu_monitor=gpu, engine=engine, **meta)
                               for engine, command in commands]
                    for row in results:
                        fields = row["fields"]
                        expected = f"{steps} {batch} {batch}"
                        if (fields[fixture] != [expected] or int(fields["placement_cuda"][0]) != int(actual_device == "cuda")
                                or len(fields["step_ns"]) != steps or len(fields["validation_ns"]) != 8):
                            raise RuntimeError(f"{row['engine']} {fixture} {device}: incomplete training baseline")
                        if device == "combined" and (fields["cpu_samples"] != [str(split)]
                                                      or fields["cuda_samples"] != [str(batch - split)]
                                                      or len(fields["gradient_join_ns"]) != steps):
                            raise RuntimeError(f"{row['engine']} {fixture}: CPU/CUDA sample split did not match")
                    loss = [float(row["fields"]["validation_loss"][0]) for row in results]
                    if max(loss) - min(loss) > 2e-6:
                        raise RuntimeError(f"{fixture} {device}: validation loss diverged")
                    verified = sample([tezz, "--timing", "--eval", str(export)], rss_file, **meta)
                    verified["artifact_bytes"] = export.stat().st_size
                    checks.append(verified)
                    samples.extend(results)
    rows = list(summarize(samples))
    with (args.out / "training-summary.csv").open("w", newline="", encoding="utf-8") as dst:
        writer = csv.DictWriter(dst, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    record = {"system": platform.platform(), "processor": platform.processor(), "samples": samples, "exports": checks}
    (args.out / "training-raw.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
