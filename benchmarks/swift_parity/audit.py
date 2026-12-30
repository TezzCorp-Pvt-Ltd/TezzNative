"""Recompute workload answers, timing summaries and paired wins from a saved run."""
import argparse
import json
import statistics
from pathlib import Path

from run import SUSTAINED, WORKLOADS, digest, paired, reference, summary


def check(ok, message):
    if not ok:
        raise ValueError(message)


def audit(report, sustained):
    check(report["complete"], "run did not finish")
    check(report["driver_sha256"] == digest(Path(__file__).with_name("run.py")), "driver changed")
    sources = WORKLOADS | SUSTAINED
    if sustained:
        check(set(report["cases"]) == set(sources), "expected all six cases")
    check(report["cases"] and report["trials"] >= 3 and report["builds"] >= 3, "missing trials")
    check({"tezz", "swift"} <= report["switches"].keys(), "missing comparison")
    if "copies" in report["cases"]:
        check(report["copy_checks"] == {key: 6784 for key in report["switches"] if key != "swift"},
              "missing copy checks")
    for name, case in report["cases"].items():
        check(case["expected"] == reference(name), f"{name} checksum")
        entries = case["variants"]
        check(entries.keys() == report["switches"].keys(), f"{name} missing variants")
        check(sorted(case["first_launch_order"]) == sorted(entries), f"{name} launch order")
        for key, entry in entries.items():
            source = sources[name].with_suffix(".swift" if key == "swift" else ".tn")
            check(entry["source_sha256"] == digest(source), f"{name} {key} changed source")
            check(len(entry["app_peak_kib"]) == 3 and entry["first_launch"]["ns"] > 0,
                  f"{name} {key} missing probes")
            if name == "reuse" and key != "swift" and report["machine"] == "aarch64":
                check(not entry["dynamic_loader"], f"{key} allocator routing")
            for series, count in (("runs", report["trials"]), ("builds", report["builds"])):
                sample = entry[series]
                check(len(sample) == count and all(run["ns"] > 0 for run in sample),
                      f"{name} {key} {series} missing measurements")
                for metric in ("ns", "peak_rss_kib"):
                    check(entry[series + "_" + metric] == summary([r[metric] for r in sample]),
                          f"{name} {key} {series} {metric} summary")
        check(case["paired"] == paired(entries), f"{name} paired results")
        times = " ".join(f"{k} {e['runs_ns']['median']/1e6:.3f}" for k, e in entries.items())
        memory = " ".join(f"{k} {statistics.median(e['app_peak_kib'])}" for k, e in entries.items())
        p = case["paired"]
        print(f"{name} {case['expected']} ms {times} KiB {memory} "
              f"paired {p['tezz_over_swift']['median']:.3f} wins {p['tezz_lower_ns']}/{report['trials']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--sustained", action="store_true", help="require the complete six-case matrix")
    args = parser.parse_args()
    audit(json.loads(args.report.read_text(encoding="utf8")), args.sustained)
