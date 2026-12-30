"""Check a virtual list workload, then time native launches on one architecture."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import time

HERE = Path(__file__).resolve().parent


def oracle():
    total = 1
    for frame in range(20_000):
        first = frame * 137 % (1_000_000 - 32 + 1)
        for index in range(first, first + 32):
            key = (17 + 31 * index) % (2 ** 20)
            y = (index - first) * 24 - frame % 24
            total = (33 * total + key + y) % (2 ** 30)
    return str(total)


def architecture(path):
    # The shell's machine type may describe an ARM host emulating x64.
    with path.open("rb") as f:
        header = f.read(64)
        if header.startswith(b"MZ"):
            f.seek(int.from_bytes(header[60:64], "little"))
            pe = f.read(6)
            if pe.startswith(b"PE\0\0"):
                return {0x8664: "x64", 0xaa64: "arm64"}.get(int.from_bytes(pe[4:], "little"))
        if header[:6] == b"\x7fELF\x02\x01":
            return {62: "x64", 183: "arm64"}.get(int.from_bytes(header[18:20], "little"))
        if header[:4] == b"\xcf\xfa\xed\xfe":
            return {0x1000007: "x64", 0x100000c: "arm64"}.get(int.from_bytes(header[4:8], "little"))
    return None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--tezzc", type=Path)
    source.add_argument("--prebuilt", type=Path, help="trusted TezzNative layout executable from a build host")
    parser.add_argument("--swiftc", type=Path, help="default: swiftc on PATH")
    parser.add_argument("--out", required=True, type=Path, help="new output directory")
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if args.trials < 3:
        parser.error("use at least three trials")
    expected = oracle()
    out = args.out.resolve()
    out.mkdir(parents=True)
    os.environ["TEZZ_BUILD_CACHE"] = "0"
    builds = {}
    if args.tezzc:
        builds["tezznative"] = (args.tezzc, "tn", ["buildexe"], ["--verify", "--ir-opt=all"])
    swift = args.swiftc or shutil.which("swiftc")
    if swift:
        builds["swift"] = (Path(swift), "swift", ["-O"], [])
    else:
        print("SKIP Swift: no swiftc on PATH")
    results = {}
    report = dict(host=platform.platform(), machine=platform.machine(), expected=expected,
                  boundary="process start through exit, including stdout",
                  swift="present" if swift else "skipped: compiler unavailable", results=results)
    binaries = {}
    try:
        if args.prebuilt:
            exe = args.prebuilt.resolve(strict=True)
            binaries["tezznative"] = exe
            results["tezznative"] = dict(prebuilt=True, bytes=exe.stat().st_size,
                                          architecture=architecture(exe), binary_sha256=digest(exe),
                                          runs_ns=[])
        for name, (compiler, extension, prefix, suffix) in builds.items():
            # Keep the swiftc driver name when it is a symlink to swift-driver.
            compiler = compiler.absolute()
            source = HERE / ("layout." + extension)
            exe = out / (name + (".exe" if os.name == "nt" else ""))
            cmd = [str(compiler), *prefix, str(source)]
            if name == "swift":
                cmd.append("-o")
            cmd.extend([str(exe), *suffix])
            version = subprocess.run([compiler, "--version"], capture_output=True,
                                     text=True, check=True, timeout=30)
            result = results[name] = dict(command=cmd, compiler_sha256=digest(compiler),
                                          version=(version.stdout + version.stderr).strip(),
                                          source_sha256=digest(source), runs_ns=[])
            start = time.perf_counter_ns()
            subprocess.run(cmd, check=True, cwd=out, timeout=120)
            result.update(build_ns=time.perf_counter_ns() - start, bytes=exe.stat().st_size,
                          architecture=architecture(exe), binary_sha256=digest(exe))
            binaries[name] = exe
        targets = {r["architecture"] for r in results.values()}
        if None in targets or len(targets) != 1:
            raise SystemExit("Unknown or mismatched binary architectures. Comparison refused.")
        for trial in range(args.trials + 1):
            order = list(binaries)
            if trial % 2:
                order.reverse()
            for name in order:
                start = time.perf_counter_ns()
                run = subprocess.run([binaries[name]], cwd=out, check=True, capture_output=True,
                                     text=True, timeout=30)
                elapsed = time.perf_counter_ns() - start
                if run.stdout.strip() != expected or run.stderr:
                    raise SystemExit(f"{name}: expected {expected}, got {run.stdout!r} {run.stderr!r}")
                if trial:
                    results[name]["runs_ns"].append(elapsed)
        for name, result in results.items():
            if result["binary_sha256"] != digest(binaries[name]):
                raise SystemExit(f"{name} executable changed during timing")
            result["median_ns"] = median(result["runs_ns"])
            print(name, result["architecture"], expected, result["median_ns"], "ns")
        report["complete_pair"] = len(results) == 2
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
