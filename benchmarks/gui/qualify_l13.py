"""Combine three desktop runs per case and a paired x64 software replay."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def stats(samples):
    ordered = sorted(samples)
    if len(samples) != 72 or ordered[0] <= 0:
        raise ValueError("expected three complete positive timing series")
    return [round(ns / 1e6, 4) for ns in
            (median(ordered), ordered[math.ceil(.95 * len(samples)) - 1], ordered[-1])]


def group(folder, case, inventory):
    metrics = {key: [] for key in ("draw_ns", "key_to_ack_ns", "key_to_marker_ns")}
    sources = set()
    refresh = set()
    for trial in range(1, 4):
        path = folder / f"{case}-{trial}.json"
        data = json.loads(path.read_text(encoding="utf8"))
        obs = data["feedback"]
        backdrop = case if case in ("static", "moving", "refresh") else None
        full = case == "full" or bool(backdrop)
        if (data["logical_size"] != [1366, 768] or data["warmups"] != 4
                or data["modes"] != [int(case != "gdi")]
                or data["damage"] != ("full" if full else "button")
                or data.get("backdrop") != backdrop
                or data.get("device", False) != (case == "refresh")
                or data["inventory_sha256"] != inventory
                or (case != "full" and data["pixel_comparisons"] != 2)):
            raise ValueError(f"{path}: incompatible measurement")
        sources.add(data["source_sha256"])
        refresh.add(tuple(obs["refresh_ratio"]))
        for name, samples in metrics.items():
            table = obs if name == "key_to_marker_ns" else data
            if len(table["samples"]) != 28:
                raise ValueError(f"{path}: incomplete sample")
            index = table["columns"].index(name)
            samples.extend(row[index] for row in table["samples"][4:])
    if len(sources) != 1 or len(refresh) != 1:
        raise ValueError(f"{case}: mixed sources or refresh rates")
    return dict(source=sources.pop(), refresh=refresh.pop(),
                **{k[:-3]: stats(v) for k, v in metrics.items()})


def compare(before, after, intel_before, intel_after):
    report = dict(units="median, nearest-rank p95 and peak in ms", desktop={}, software={})
    common = ("full", "retained", "gdi")
    for label, folder, cases, replay in [
            ("r16", before, common, intel_before),
            ("r17", after, common + ("static", "moving", "refresh"), intel_after)]:
        key = json.loads((folder / "full-1.json").read_text())["inventory_sha256"]
        results = {c: group(folder, c, key) for c in cases}
        report["desktop"][label] = dict(inventory=key, cases=results)
        cpu = json.loads(replay.read_text(encoding="utf8"))
        for size in ("1366x768", "1920x1080"):
            case = cpu["cases"][size]
            if len(set(case["frames"])) != 3 or len(case["ns"]) != 48 or min(case["ns"]) <= 0:
                raise ValueError(f"{label}: stale frame or incomplete replay")
        report["software"][label] = cpu
    if len({case["refresh"] for r in report["desktop"].values() for case in r["cases"].values()}) != 1:
        raise ValueError("inconsistent refresh rate")
    left, right = report["software"].values()
    for key in ("cpu", "compiler", "runtime", "os"):
        if left[key] != right[key]:
            raise ValueError(f"mixed {key}")
    for size in left["cases"]:
        for key in ("source", "frames"):
            if left["cases"][size][key] != right["cases"][size][key]:
                raise ValueError(f"{size}: changed {key}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("before", "after", "intel_before", "intel_after", "out"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    summary = compare(args.before, args.after, args.intel_before, args.intel_after)
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
