"""Two independent, uncached T0 runs on Windows ARM64 with WSL and QEMU user mode.

Only runs this repository's trusted audit programs. Keeps all generated binaries
and logs under a new --out directory. Run with python -B from the checkout.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OS = ROOT / "TEZZ-OS"
SDK = OS / "build/tezx-n10/sdk/bin/tezzc.exe"
CASES = HERE / "cases"
TEZX = "tezzos-x86_64"
sys.path.insert(0, str(OS / "scratch"))
import test_tezx_n2 as n2

PE = {"x86_64": 0x8664, "arm64": 0xaa64, "x86": 0x14c}
ELF = {"linux": 62, "linux-arm64": 183}
MACH = {"macos": 0x1000007, "macos-arm64": 0x100000c}
FLAGS = ["--verify", "--repro"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(command, work, env):
    start = time.perf_counter_ns()
    with subprocess.Popen(command, cwd=work, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL) as p:
        try:
            output = p.communicate(timeout=60)[0]
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise
        elapsed = round((time.perf_counter_ns() - start) / 1e6, 3)
        # Windows PROCESS_MEMORY_COUNTERS has two DWORDs and eight SIZE_Ts.
        counters = (ctypes.c_size_t * 9)()
        counters[0] = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(int(p._handle)), ctypes.byref(counters), ctypes.sizeof(counters)):
            raise ctypes.WinError()
        return p.returncode, output.decode("utf-8", "replace").strip(), elapsed, counters[1] // 1024


def check_header(target, image):
    if target in PE:
        off, = struct.unpack_from("<I", image, 60)
        return image[:2] == b"MZ" and struct.unpack_from("<4sH", image, off) == (b"PE\0\0", PE[target])
    if target in ELF:
        return image[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", image, 18)[0] == ELF[target]
    if target in MACH:
        magic, cpu, _, kind = struct.unpack_from("<4I", image)
        return (magic, cpu, kind) == (0xfeedfacf, MACH[target], 2)
    return target == TEZX and isinstance(n2.inspect(image), dict)


def execute(target, work, path, status, env, run):
    if target in PE:
        return measure([path], work, env)
    command = ["wsl.exe", "--exec", "/usr/bin/time", "-q", "-f", "RSS=%M"]
    if target == TEZX:
        (work / "launch.bin").write_bytes(n2.launch_record())
        n2.assemble(work, n2.FIXTURES / "probe.S", "host")
        n2.link_fixture(work, path.read_bytes(), n2.BASES[run - 1], ["host.o"],
                        dict(app_status=status, service_limit=4096))
        command.extend(["qemu-x86_64", "./probe"])
    elif target == "linux":
        command.extend(["qemu-x86_64", "-L", "/usr/x86_64-linux-gnu",
                        "-E", "LD_LIBRARY_PATH=.", "./" + path.name])
    else:
        command.append("./" + path.name)
    rc, log, ms, _ = measure(command, work, env)
    rss = re.search(r"(?m)^RSS=(\d+)$", log)
    if not rss:
        raise RuntimeError(log)
    return rc, log[:rss.start()].strip(), ms, int(rss[1])


def build(compiler, target, case, work, run, env, staged=False):
    work.mkdir(parents=True)
    shutil.copytree(CASES / "support", work / "support")
    src = case["source"]
    shutil.copyfile(CASES / src, work / src)
    if target == "macos-arm64":
        # The target gate also uses library mode to suppress the hosted prelude.
        (work / "lib").mkdir()
        src = "lib/" + src
        shutil.copyfile(CASES / case["source"], work / src)
    ext = ".exe" if target in PE else ".tezx" if target == TEZX else ".bin"
    path = work / ("app" + ext)
    flags = FLAGS + (["--tezx-opt=none"] if target == TEZX else [])
    cmd = [compiler, "buildexe", src, path.name, "--target", target, *flags]
    rc, log, ms, peak = measure(cmd, work, env)
    (work / "build.log").write_text(log, encoding="utf-8")
    expected = case["tezx" if target == TEZX else "host"]
    data = dict(compile_ms=ms, compiler_peak_kib=peak, compiler_exit=rc)
    if rc:
        if isinstance(expected, str) and expected in log and not path.exists():
            return dict(data, result="rejected", diagnostic=expected)
        short = log[-500:].replace(str(ROOT), "<root>")
        return dict(data, result="build failed", diagnostic=short)
    if not path.exists() or not check_header(target, path.read_bytes()):
        return dict(data, result="invalid image")
    data.update(size=path.stat().st_size, sha256=sha(path))
    if isinstance(expected, str):
        return dict(data, result="unexpected acceptance")
    if staged or target in MACH:
        return dict(data, result="emitted")
    rc, output, elapsed, memory = execute(target, work, path, expected, env, run)
    data.update(runtime_ms=elapsed, peak_kib=memory, runner_exit=rc)
    if rc != (0 if target == TEZX else expected) or output:
        return dict(data, result="run failed", diagnostic=output[:300] or f"exit {rc}")
    return dict(data, result="ran", application_exit=expected)


def signature(record):
    return {k: v for k, v in record.items() if not k.endswith(("_ms", "_kib"))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--x64-sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        parser.error("use Windows 64-bit Python with assertions enabled")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    fresh = args.tezzc.resolve(strict=True)
    x64 = args.x64_sdk.resolve(strict=True)
    x64cc = x64 / "TEZZC/tezzc.exe"
    providers = [x64cc, x64 / "TEZZC/bin/tnrt.dll", x64 / "TEZZC/bin/libtnrt-native.so"]
    cases = json.loads((CASES / "cases.json").read_text())
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT))
    env.pop("TEZZ_MACOS_CC", None)
    env["PATH"] = str(fresh.parent) + os.pathsep + env["PATH"]
    inputs = {p.relative_to(HERE).as_posix(): sha(p) for p in sorted(CASES.rglob("*")) if p.is_file()}
    report = dict(flags=FLAGS, scalar="--tezx-opt=none", fresh=sha(fresh), staged=sha(SDK),
                  x64_async={p.name: sha(p) for p in providers}, fixtures=inputs, runs=[])
    for run in (1, 2):
        env["TEZZ_PACKAGE_CACHE"] = str(out / str(run) / "cache")
        results = {}
        report["runs"].append(results)
        for target in [TEZX, "x86_64", "linux", "arm64", "linux-arm64", "x86", *MACH]:
            for case in cases:
                if target not in (TEZX, "x86_64", "linux", "arm64") and case["id"] not in (
                        "int_call", "float_call", "result_owned", "numeric_invalid"):
                    continue
                key = target + "/" + case["id"]
                work = out / str(run) / key
                if case["id"] == "async_await" and target in ("x86_64", "linux"):
                    cross_env = dict(env, TEZZ_SDK_ROOT=str(x64), TEZZ_SDK_DIR=str(x64))
                    cc = x64cc if target == "x86_64" else fresh
                    rec = build(cc, target, case, work, run, cross_env)
                else:
                    rec = build(fresh, target, case, work, run, env)
                if target == TEZX:
                    prev = build(SDK, target, case, out / str(run) / "staged" / case["id"], run, env, True)
                    rec["sdk_match"] = (rec.get("sha256") == prev.get("sha256") and
                                        rec.get("diagnostic") == prev.get("diagnostic") and
                                        prev["result"] == ("emitted" if rec["result"] == "ran" else rec["result"]))
                if rec["result"] not in ("ran", "rejected", "emitted") or rec.get("sdk_match") is False:
                    print(run, key, rec, flush=True)
                results[key] = rec
            print(run, target, "complete", flush=True)
            (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    first, second = report["runs"]
    if (any(sha(HERE / k) != h for k, h in inputs.items()) or sha(fresh) != report["fresh"]
            or sha(SDK) != report["staged"] or any(sha(p) != report["x64_async"][p.name] for p in providers)):
        raise SystemExit("Inputs changed during the runs")
    drift = [k for k in first if signature(first[k]) != signature(second[k])]
    if drift:
        raise SystemExit(f"Two runs differ for {drift}")
    if any(v.get("sdk_match") is False or v["result"] not in ("ran", "rejected", "emitted")
           for v in first.values()):
        raise SystemExit("Review compiler or runtime differences in report.json")


if __name__ == "__main__":
    main()
