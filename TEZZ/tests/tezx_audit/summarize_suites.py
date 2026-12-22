"""Publish path-independent T0 evidence from a successful suites.py output.

    python -B TEZZ/tests/tezx_audit/summarize_suites.py build/t0-suites

The private report has absolute command lines. Publish the relative input
manifest, deterministic evidence and two sets of median times only.
"""
import argparse
import json
from pathlib import Path, PureWindowsPath
from statistics import median


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(folder):
    report = load(folder / "report.json")
    first, second = report["runs"]
    if not report["inputs_unchanged"]:
        raise ValueError("compiler or source inputs changed during the run")
    for name in ("lowering", "readers", "differential"):
        if (not report["reproduced"][name] or
                first[name]["status"] != "pass" or second[name]["status"] != "pass" or
                first[name]["evidence"] != second[name]["evidence"]):
            raise ValueError(f"{name} failed, skipped or differed between passes")

    lower = first["lowering"]["evidence"]
    readers = first["readers"]["evidence"]
    n3 = first["differential"]["evidence"]
    if n3["compiler_sha256"] != report["compiler_sha256"] or n3["host"] != report["host"]:
        raise ValueError("N3 compiler or host does not match the suite")

    # Verify the raw reports match their deterministic copies before adding
    # timing data. Recompute medians rather than trusting the printed values.
    timings = {}
    for index in (1, 2):
        raw = load(folder / f"run-{index}/differential/measurements.json")
        for case, benchmark in raw["measurements"].items():
            for mode, row in benchmark["modes"].items():
                values = timings.setdefault((case, mode), {})
                for field in ("compiler_ns", "app_ns"):
                    samples = row.pop(field)
                    if len(samples) != n3["trials"] or min(samples) <= 0:
                        raise ValueError(f"invalid sample count or duration for {case}/{mode}")
                    key = "median_" + field
                    duration = row.pop(key)
                    if duration != median(samples):
                        raise ValueError(f"invalid {key} for {case}/{mode}")
                    values.setdefault(key, []).append(duration)
        if raw != n3:
            raise ValueError(f"measurements for pass {index} do not match report.json")
    for (case, mode), times in timings.items():
        n3["measurements"][case]["modes"][mode].update(times)

    # Keep the WSL invocation portable if the runner includes a full path.
    n3["runner"] = [PureWindowsPath(arg).name for arg in n3["runner"]]
    accepted = list(readers["images"].values()).count("OK")
    return {
        "passes": 2,
        "reproduced": report["reproduced"],
        "inputs_unchanged": True,
        "python": report["python"],
        "tools_sha256": {tool: item["sha256"] for tool, item in report["tools"].items()},
        "per_pass": {
            "ir_cases": len(lower["ir_cases"]),
            "ir_modes": len(lower["modes"]),
            "emission_checks": lower["emission_checks"],
            "reader_cases": len(readers["images"]),
            "accepted": accepted,
            "rejected_as_expected": len(readers["images"]) - accepted,
            "programs": len(n3["programs"]),
            "modes": len(n3["modes"]),
            "program_mode_pairs": len(n3["programs"]) * len(n3["modes"]),
            "bad_options": len(n3["errors"]["invalid_options"]),
            "same_diagnostics_across_modes": len(n3["errors"]["same_diagnostics"]),
        },
        "lowering": lower,
        "readers": {
            "implementations": ["tezzc inspect-tezx", "tezsdk.image.inspect", "hosted kernel validator"],
            **readers,
        },
        "timing_note": ("Median arrays are in pass order. QEMU user-mode application times "
                        "and host compilation times are excluded from the reproducibility check."),
        "differential": n3,
        "inputs_sha256": report["inputs"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("suites.json"))
    args = parser.parse_args()
    data = summarize(args.folder)
    args.out.write_bytes((json.dumps(data, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(data["per_pass"]))


if __name__ == "__main__":
    main()
