"""T5 portable provider tests. Use large/check.py for the hosted dense-file run."""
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
import run as t2
from limits import launch


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    tests = {path.parent.name + "_" + path.stem: path
             for group in ("files", "streams", "transfer", "processes", "picked")
             for path in sorted((HERE / group).glob("*.tn"))}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--guest", type=Path, help="SDK ISO for default and combined TEZX launches")
    parser.add_argument("--case", action="append", choices=tests)
    parser.add_argument("--full", action="store_true", help="also run every IR pass individually")
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out.mkdir(parents=True)
    sdk = args.out / "sdk"
    shutil.copytree(t2.ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(t2.ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    report = dict(passed=False, compiler=digest(args.tezzc), runtimes={}, checks=0, failures=0,
                  targets={name: {} for name in t2.TARGETS}, guest=[],
                  core={p.name: digest(p) for p in sorted((sdk / "lib/core").glob("*.tn"))})
    for name in ("tnrt.dll", "libtnrt-native.so"):
        report["runtimes"][name] = digest(shutil.copyfile(args.runtime_dir / name, sdk / "bin" / name))
    cases = [(name, tests[name].read_text(encoding="utf-8"), 42, b"")
             for name in dict.fromkeys(args.case or tests)]
    assert cases
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [(target, case[0], pool.submit(t2.verify, args, target, case))
                    for case in cases for target in t2.TARGETS]
            for target, name, job in jobs:
                row = report["targets"][target][name] = job.result()
                report["checks"] += len(row["modes"])
                report["failures"] += sum("failure" in item for item in row["modes"].values())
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
        print(f"T5 passed {len(cases)} programs, {report['checks']} differential checks,"
              f" {len(report['guest'])} guest executions")
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
