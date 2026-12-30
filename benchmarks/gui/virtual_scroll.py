"""Time paired retained-list workloads using one extracted Windows SDK."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MODULES = ("ui.tn", "kit.tn", "frames.tn")
CHECKS = {8: 162939, 32: 531814, 128: 2096291}
FLAGS = ["--target", "x86_64", "--verify", "--repro", "--ir-opt=all"]


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def compile_fixture(sdk, work, overlay=None):
    work.mkdir()
    kit = work / "sdk"
    shutil.copytree(sdk / "lib", kit / "lib")
    gui = kit / "lib/gui"
    if overlay:
        for module in MODULES:
            shutil.copyfile(overlay / module, gui / module)
    (kit / "bin").mkdir()
    compiler = kit / "bin/tezzc.exe"
    shutil.copyfile(sdk / "bin/tezzc.exe", compiler)
    shutil.copyfile(sdk / "bin/tnrt.dll", kit / "bin/tnrt.dll")
    shutil.copyfile(sdk / "bin/tnrt.dll", work / "tnrt.dll")
    shutil.copyfile(HERE / "virtual_scroll.tn", work / "scroll.tn")
    env = dict(os.environ, TEZZ_HOME=str(kit), TEZZ_SDK_ROOT=str(kit), TEZZ_SDK_DIR=str(kit),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"))
    subprocess.run([compiler, "buildexe", "scroll.tn", "scroll.exe", *FLAGS],
                   cwd=work, env=env, check=True, timeout=120)
    return dict(modules={name: digest(gui / name) for name in MODULES},
                executable=digest(work / "scroll.exe"), runs_ns={r: [] for r in CHECKS})


def sample(path, report, warmup):
    raw = subprocess.check_output([path / "scroll.exe"], cwd=path, timeout=60, text=True)
    sizes, *batches = [list(map(int, line.split())) for line in raw.splitlines()]
    if len(sizes) != 2 or min(sizes) <= 0 or sizes != report.setdefault("tree_view_bytes", sizes):
        raise ValueError(f"Invalid instance sizes {sizes}")
    if [r for r, _, _ in batches] != list(CHECKS):
        raise ValueError(f"Invalid batch order {batches}")
    for rows, checksum, ns in batches:
        if CHECKS[rows] != checksum or ns <= 0:
            raise ValueError(f"Invalid batch {rows} {checksum} {ns}")
        if not warmup:
            report["runs_ns"][rows].append(ns)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sdk", type=Path, help="Baseline extracted SDK")
    mode.add_argument("--archives", nargs=4, metavar=("BASE", "BASE_SHA", "NEXT", "NEXT_SHA"),
                      help="Use two pinned ZIPs and overlay only the three changed modules")
    parser.add_argument("--gui", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="New working directory")
    parser.add_argument("--pairs", type=int, default=9)
    parser.add_argument("--cpu", type=int, help="Pin this benchmark and children to one Windows logical CPU")
    args = parser.parse_args()
    if os.name != "nt" or args.pairs < 3:
        parser.error("Use a Windows host and at least three pairs")
    if args.cpu is not None:
        import ctypes as c
        if not 0 <= args.cpu < 8*c.sizeof(c.c_size_t):
            parser.error("CPU outside the current processor group")
        k = c.WinDLL("kernel32", use_last_error=True)
        k.SetProcessAffinityMask.argtypes = [c.c_void_p, c.c_size_t]
        if not k.SetProcessAffinityMask(c.c_void_p(-1), 1 << args.cpu):
            raise c.WinError(c.get_last_error())
    out = args.out.resolve()
    if args.archives and args.gui:
        parser.error("Use --gui with --sdk only")
    if args.archives:
        if out.exists():
            raise FileExistsError(out)
        out.parent.mkdir(parents=True, exist_ok=True)
    else:
        out.mkdir(parents=True)
        out = out / "report.json"
        sdk = args.sdk.resolve(strict=True)
        gui = args.gui or HERE.parents[1] / "TEZZ/lib/gui"
    # Source discovery can prefer an enclosing checkout over the SDK.
    with TemporaryDirectory(prefix="Tezz scroll ") as tmp:
        work = Path(tmp)
        if args.archives:
            for label, path, expected in (("old", *args.archives[:2]), ("new", *args.archives[2:])):
                if digest(Path(path)) != expected:
                    raise ValueError(f"{label} ZIP hash mismatch")
                with ZipFile(path) as z:
                    z.extractall(work / label)
            sdk = work / "old/TEZZOS-SDK"
            gui = work / "new/TEZZOS-SDK/lib/gui"
        elif work.is_relative_to(HERE.parents[1]):
            raise ValueError("Set TEMP outside this checkout")
        compiler = digest(sdk / "bin/tezzc.exe")
        runtime = digest(sdk / "bin/tnrt.dll")
        reports = {"baseline": compile_fixture(sdk, work / "baseline"),
                   "candidate": compile_fixture(sdk, work / "candidate", gui)}
        if reports["baseline"]["executable"] == reports["candidate"]["executable"]:
            raise ValueError("Benchmark binaries are identical. Check SDK and overlay resolution.")
        for i in range(args.pairs + 1):
            for key in (reversed(reports) if i % 2 else reports):
                sample(work / key, reports[key], i == 0)
    for run in reports.values():
        run["median_us_per_frame"] = {rows: round(median(seq)/1001000, 3)
                                      for rows, seq in run["runs_ns"].items()}
    report = dict(architecture=platform.machine(), cpu=args.cpu, flags=FLAGS, checksums=CHECKS,
                  compiler=compiler, runtime=runtime,
                  fixture=digest(HERE / "virtual_scroll.tn"), frames_per_batch=1001, **reports)
    if args.archives:
        report["archives"] = args.archives[1::2]
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["architecture"])
    for key, result in reports.items():
        print(key, result["tree_view_bytes"], result["median_us_per_frame"])


if __name__ == "__main__":
    main()
