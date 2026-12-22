"""Replay portable GUI tests across PE, ELF and an optional unchanged TEZX guest."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "abi_t2"))
sys.path.insert(0, str(HERE.parent / "core_t3"))
import run as t2
from limits import launch
from inventory import checksum

GROUPS = ("viewport", "session", "typography", "frames", "replay",
          "glass", "glassux", "face", "liquid")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_package(lib):
    index = (lib / "gui.tn").read_bytes()
    expected = [f"// package-file gui/{p.name} {checksum(p.read_bytes())}"
                for p in sorted((lib / "gui").glob("*.tn"))]
    assert [line for line in index.decode().splitlines() if line.startswith("// package-file")] == expected
    header, payload = (t2.ROOT / "tezz.lock").read_bytes().split(b"\n", 1)
    assert f"payload={checksum(payload)}".encode() in header
    assert f"lines={len(payload.splitlines())} ".encode() in header
    pins = [row.split()[1] for row in payload.decode().splitlines() if row.startswith("gui@")]
    assert pins == [checksum(index)], pins


def program(path):
    source = path.read_text(encoding="utf-8")
    if path.parent.name == "replay":
        return (HERE / "scenario.tn").read_text(encoding="utf-8") + "\n" + source
    return source


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    inputs = {group + "_" + path.stem: path for group in GROUPS
              for path in sorted((HERE / group).glob("*.tn"))}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--guest", type=Path)
    parser.add_argument("--case", action="append", choices=inputs)
    parser.add_argument("--full", action="store_true", help="also run each IR pass alone")
    args = parser.parse_args()
    if not args.case:
        assert {p.parent.name for p in inputs.values()} == set(GROUPS)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    args.tezzc = args.tezzc.resolve(strict=True)
    sdk = args.out / "sdk"
    shutil.copytree(t2.ROOT / "TEZZ/lib", sdk / "lib")
    check_package(sdk / "lib")
    shutil.copyfile(t2.ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    report = dict(passed=False, compiler=digest(args.tezzc), runtimes={}, checks=0, failures=0,
                  targets={name: {} for name in t2.TARGETS}, guest=[],
                  modules={str(p.relative_to(sdk)): digest(p) for p in (sdk / "lib").rglob("*.tn")})
    for name in ("tnrt.dll", "libtnrt-native.so"):
        report["runtimes"][name] = digest(shutil.copyfile(args.runtime_dir / name, sdk / "bin" / name))
    cases = [(name, program(inputs[name]), 42, b"")
             for name in dict.fromkeys(args.case or inputs)]
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [(target, case[0], pool.submit(t2.verify, args, target, case))
                    for target in t2.TARGETS for case in cases]
            for target, name, job in jobs:
                row = report["targets"][target][name] = job.result()
                report["checks"] += len(row["modes"])
                for mode, result in row["modes"].items():
                    if "failure" in result:
                        print(target, name, mode, result["failure"], flush=True)
                        report["failures"] += 1
        assert not report["failures"], report["failures"]
        if args.guest:
            report["vm"] = digest(args.guest)
            for name, row in report["targets"][t2.n2.TARGET].items():
                for mode in ("default", "combined"):
                    path = args.out / t2.n2.TARGET / name / (mode + ".tezx")
                    assert digest(path) == row["modes"][mode]["sha256"]
                    launch(path.read_bytes(), args.guest, 42, b"")
                    report["guest"].append(name + "/" + mode)
                    print("PASS guest", name, mode, flush=True)
        assert report["compiler"] == digest(args.tezzc)
        report["passed"] = True
        print(f"T7 passed {len(cases)} programs, {report['checks']} differential checks,"
              f" {len(report['guest'])} guest executions")
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
