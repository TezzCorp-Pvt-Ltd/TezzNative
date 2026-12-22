"""Collect a paired T0 run from the layout documented in docs/TEZX_FEATURE_MATRIX.md."""
from collections import Counter
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OS = ROOT / "TEZZ-OS"
COMPILER = ("CMakeLists.txt", "include", "src", "runtime", "lib", "tests", "third_party", "tools")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def tree(base, names):
    manifest = {}
    for name in names:
        item = base / name
        for path in (item.rglob("*") if item.is_dir() else [item]):
            if path.is_file() and "__pycache__" not in path.parts:
                manifest[path.relative_to(base).as_posix()] = sha(path)
    return dict(files=len(manifest), sha256=digest(manifest))


def source_trees():
    return {
        "TEZZC": tree(ROOT / "TEZZC", COMPILER),
        "TEZZ": tree(ROOT, ["TEZZ/lib", "tezz.mod", "tezz.lock", "version.json"]),
        "sdk": tree(OS, ["sdk/v1"]),
    }


def conformance():
    base = ROOT / "TEZZ/tests/conformance"
    patterns = ["run.ps1", "run.sh", "stdlib/*.tn"]
    for group in ("", "parser/", "typecheck/"):
        patterns.extend([group + "valid/*.tn", group + "invalid/*.tn", "diagnostics/" + group + "*.diag.txt"])
    files = sorted(p.relative_to(ROOT).as_posix() for pat in patterns for p in base.glob(pat))
    lines = "".join(sha(ROOT / p) + "  " + p + "\n" for p in files)
    return hashlib.sha256(lines.encode()).hexdigest()


def revision(base):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=base, text=True).splitlines()
    changes = git("status", "--porcelain", "--untracked-files=normal")
    if base == ROOT:
        changes = [s for s in changes if s[3:] not in
                   (".gitignore", "TEZZ/tests/tezx_audit/", "docs/TEZX_FEATURE_MATRIX.csv",
                    "docs/TEZX_FEATURE_MATRIX.md")]
    return dict(commit=git("rev-parse", "HEAD")[0], changes=Counter(s[:2] for s in changes),
                status_sha256=digest(changes))


def offline_tests():
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "ops.exe"
        subprocess.run(["clang", "-std=c11", "-O2", "-I", ROOT / "TEZZC/include", HERE / "opcodes.c",
                        ROOT / "TEZZC/src/ir_x64_tezx.c", "-o", exe], check=True, timeout=90)
        run = subprocess.run([exe], text=True, capture_output=True, check=True, timeout=30)
    entries = [line.split() for line in run.stdout.splitlines()]
    ops = dict(entries)
    declared = re.findall(r"^\s*(I_\w+),", (ROOT / "TEZZC/include/ir.h").read_text(), re.M)
    assert len(ops) == len(entries) and list(ops) == declared + ["load_f64"]
    errors = Counter(run.stderr.splitlines())
    assert errors["TEZX: unsupported IR operation for the integer ABI"] == 30
    assert errors["TEZX: unsupported load"] == 2
    dispatch = {}
    for name in ("test_tezx_n7_services", "test_tezx_n8_gui"):
        script = OS / "scratch" / (name + ".py")
        result = subprocess.run([sys.executable, "-B", script], check=True, timeout=100)
        dispatch[name] = result.returncode
    return dict(opcodes=ops, errors=errors, dispatch_exit=dispatch)


def suite_signature(doc):
    n3 = doc["differential"]
    n3.pop("compiler_sha256")
    for case in n3["measurements"].values():
        for mode in case["modes"].values():
            mode.pop("median_app_ns")
            mode.pop("median_compiler_ns")
    return digest(doc)


def probes(folder):
    report = load(folder / "report.json")
    one, two = report.pop("runs")
    assert one.keys() == two.keys() and len(one) == 136
    for name, expected in report["fixtures"].items():
        assert sha(HERE / name) == expected
    targets = load(folder / "targets.json")
    samples = {}
    for key, first in one.items():
        second = two[key]
        assert first.keys() == second.keys()
        assert first["result"] in ("ran", "rejected", "emitted")
        rec = {}
        for field, value in first.items():
            if field.endswith(("_ms", "_kib")):
                rec[field] = [value, second[field]]
            else:
                assert value == second[field], (key, field)
                rec[field] = value
        target, case = key.split("/")
        if target == "tezzos-x86_64":
            assert rec["sdk_match"]
            if rec["result"] == "ran":
                assert targets["console"][case]["value"] == rec["application_exit"]
                for run in ("1", "2"):
                    assert sha(folder / run / key / "app.tezx") == rec["sha256"]
                    assert sha(folder / run / "staged" / case / "app.tezx") == rec["sha256"]
        samples[key] = rec
    report.update(samples=samples, targets=targets)
    return report


def collect(folder):
    report = probes(folder / "p2")
    assert sha(folder / "ms/TEZZC/tezzc.exe") == report["fresh"]
    assert sha(OS / "build/tezx-n10/sdk/bin/tezzc.exe") == report["staged"]
    assert sha(ROOT / "TEZZC/tezzc.exe") == report["targets"]["old_compiler_sha256"]
    for name, expected in report["x64_async"].items():
        base = folder / "x64/TEZZC"
        assert sha((base if name == "tezzc.exe" else base / "bin") / name) == expected
    report["arm64_async_dll"] = sha(folder / "p2/1/arm64/async_await/tnrt.dll")
    assert report["arm64_async_dll"] == sha(folder / "p2/2/arm64/async_await/tnrt.dll")

    report["sources"] = source_trees()
    for build in ("ms", "x64"):
        assert tree(folder / build / "TEZZC", COMPILER) == report["sources"]["TEZZC"]
    report["repositories"] = {name: revision(ROOT / name) for name in (".", "TEZZC", "TEZZ-OS")}
    report["passes"] = 2
    report["conformance_sha256"] = conformance()
    assert report["conformance_sha256"] in (HERE / "conformance.txt").read_text(encoding="utf-8")
    report["offline"] = offline_tests()
    assert report["offline"] == offline_tests()
    n2 = folder / "n2-1/conformance.json"
    assert sha(n2) == sha(folder / "n2-2/conformance.json")
    report["n2"] = load(n2)
    assert report["n2"]["compiler_sha256"] == report["fresh"]
    report["n2_sha256"] = sha(n2)
    n10 = OS / "docs/tezx/n10-sdk.json"
    assert sha(n10) == sha(folder / "n10-1.json") == sha(folder / "n10-2.json")
    report["n10_sha256"] = sha(n10)
    baseline = load(n10)
    assert baseline["stage"]["compiler_sha256"] == report["staged"]
    assert baseline["n6_reproduced"]["report_sha256"] == sha(OS / "docs/tezx/n6-conformance.json")
    assert sha(OS / "build/tezx-n10/sdk/scratch/test_tezx_n10_sdk.py") == sha(OS / "scratch/test_tezx_n10_sdk.py")
    report["signed"] = baseline["candidate"]
    assert report["signed"]["update_sha256"] == sha(OS / "build/preview100/TEZZOS.UPD")
    assert sorted(report["signed"]["packages"].values()) == sorted(
        sha(path) for path in (OS / "build/tezx-n9/packages").glob("*.tez"))
    staged = load(HERE / "suites.json")
    fresh = load(folder / "fresh.json")
    assert staged["readers"]["images"] == baseline["kernel_compiler_sdk"]
    assert staged["differential"]["compiler_sha256"] == report["staged"]
    assert fresh["differential"]["compiler_sha256"] == report["fresh"]
    report["suite_signature"] = suite_signature(staged)
    assert report["suite_signature"] == suite_signature(fresh)
    with (HERE / "inventory.csv").open(encoding="utf-8") as f:
        paths = {row[col] for row in csv.DictReader(f) for col in ("test", "evidence")}
    paths.update(["TEZZ/tests/hardware/core.tn", "TEZZ/tests/hardware/uno_float_rejected.tn",
                  "TEZZ-OS/scratch/test_tezx_n2.py", "TEZZ-OS/scratch/test_tezx_n10_sdk.py"])
    paths.update(p.relative_to(ROOT).as_posix() for p in HERE.iterdir()
                 if p.is_file() and p.name != "evidence.json")
    report["other_inputs"] = {p: sha(ROOT / p) for p in sorted(paths)}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, default=HERE / "evidence.json")
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions must be enabled")
    data = collect(args.folder.resolve())
    args.out.write_bytes((json.dumps(data, indent=2) + "\n").encode())
    print("Published two matching runs to", args.out)
