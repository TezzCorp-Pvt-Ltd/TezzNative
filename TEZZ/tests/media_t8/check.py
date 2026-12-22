"""T8 portable matrix. Use fresh output directories and an unchanged T2 SDK VM."""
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
import run as abi
from limits import launch
from inventory import checksum, check_index

GROUPS = {"audio": ("filter", "stream", "wave"),
          "graphics": ("playback", "queue", "surface"),
          "video": ("clock", "y4m"),
          "system": ("layout", "ownership")}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def packages(lib):
    check_index()
    lines = (lib / "media.tn").read_text().splitlines()
    parts = sorted((lib / "media").glob("*.tn"))
    assert parts and [s for s in lines if s.startswith("// package-file")] == [
        f"// package-file media/{p.name} {checksum(p.read_bytes())}" for p in parts]
    assert [s for s in lines if s.startswith("import")] == [
        f'import "media.{p.stem}"' for p in parts]
    lock = (abi.ROOT / "tezz.lock").read_text().splitlines()
    for name in ("media", "gui", "core"):
        assert f"dep.{name} = 0.1.0" in (abi.ROOT / "tezz.mod").read_text().splitlines()
        assert [s.split()[:2] for s in lock if s.startswith(name + "@")] == [
            [name + "@0.1.0", checksum((lib / (name + ".tn")).read_bytes())]]


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    found = {group + "_" + file.stem: file for group in GROUPS
             for file in sorted((HERE / group).glob("*.tn"))}
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("tezzc", "runtime-dir", "out"):
        cli.add_argument("--" + option, type=Path, required=True)
    cli.add_argument("--case", action="append", choices=found)
    cli.add_argument("--guest", type=Path)
    cli.add_argument("--full", action="store_true", help="exercise each individual IR pass too")
    args = cli.parse_args()
    for group, programs in GROUPS.items():
        for program in programs:
            assert group + "_" + program in found, (group, program)
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    sdk = args.out / "sdk"
    shutil.copytree(abi.ROOT / "TEZZ/lib", sdk / "lib")
    packages(sdk / "lib")
    shutil.copyfile(abi.ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    report = dict(passed=False, compiler=digest(args.tezzc), runtimes={}, checks=0,
                  targets={t: {} for t in abi.TARGETS}, guest=[],
                  fixtures={name: digest(file) for name, file in found.items()},
                  modules={p.relative_to(sdk).as_posix(): digest(p)
                           for p in (sdk / "lib").rglob("*.tn")})
    for name in ("tnrt.dll", "libtnrt-native.so"):
        report["runtimes"][name] = digest(shutil.copyfile(args.runtime_dir / name, sdk / "bin" / name))
    cases = [(name, found[name].read_text(encoding="utf-8"), 42, b"")
             for name in dict.fromkeys(args.case or found)]
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [(target, case[0], pool.submit(abi.verify, args, target, case))
                    for target in abi.TARGETS for case in cases]
            for target, name, job in jobs:
                row = report["targets"][target][name] = job.result()
                report["checks"] += len(row["modes"])
                for mode, result in row["modes"].items():
                    assert "failure" not in result, (target, name, mode, result)
        if args.guest:
            report["vm"] = digest(args.guest)
            target = abi.n2.TARGET
            for name, row in report["targets"][target].items():
                for mode in ("default", "combined"):
                    path = args.out / target / name / (mode + ".tezx")
                    assert digest(path) == row["modes"][mode]["sha256"]
                    launch(path.read_bytes(), args.guest, 42, b"")
                    report["guest"].append(name + "/" + mode)
                    print("PASS guest", name, mode, flush=True)
            assert digest(args.guest) == report["vm"]
        assert digest(args.tezzc) == report["compiler"]
        assert report["fixtures"] == {name: digest(file) for name, file in found.items()}
        report["passed"] = True
        print(f"T8 passed {len(cases)} programs, {report['checks']} differential checks,"
              f" {len(report['guest'])} guest executions")
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
