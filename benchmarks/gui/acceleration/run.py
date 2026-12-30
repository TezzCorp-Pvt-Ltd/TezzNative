"""Benchmark real TezzNative tiles vs a hardware D3D11 compute pass on Windows."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FRAME_HASH = "a86da31158d79774174f274a7adacd6bafbba3ec472c595ce30f2fc54dde78e0"


def timings(samples):
    if len(samples) != 12 or min(samples) <= 0:
        raise ValueError("Invalid or incomplete frame timings")
    return {"samples_ns": samples, "median_ns": median(samples)}


def gpu_pass(work):
    host = work / "host"
    subprocess.run(["cmake", "-S", HERE, "-B", host, "-A", "x64"],
                   check=True, timeout=90)
    subprocess.run(["cmake", "--build", host, "--config", "Release"],
                   check=True, timeout=120)
    result = subprocess.run([host / "Release/parity.exe"], cwd=work, timeout=45,
                            stdout=subprocess.PIPE, encoding="utf-8")
    if result.returncode == 77:
        return {"status": "unavailable"}
    result.check_returncode()
    name, metadata, *samples = result.stdout.splitlines()
    vendor, device, dedicated, shared, buffers = map(int, metadata.split())
    return {"status": "matched", "adapter": name, "vendor_id": vendor,
            "device_id": device, "adapter_dedicated_bytes": dedicated,
            "adapter_shared_bytes": shared, "buffer_bytes": buffers,
            "frames_compared": 13, "dispatch_to_map": timings(list(map(int, samples)))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", required=True, type=Path)
    parser.add_argument("--runtime-dir", required=True, type=Path, help="x64 tnrt.dll directory")
    parser.add_argument("--out", type=Path, default=ROOT / "build/lang-acceleration")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cpu-only", action="store_true")
    mode.add_argument("--require-gpu", action="store_true")
    args = parser.parse_args()
    cc = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=out))
    print("Benchmark directory", work, flush=True)
    sdk = work / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    shutil.copyfile(dll, work / dll.name)
    shutil.copyfile(HERE / "reference.tn", work / "reference.tn")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"))
    subprocess.run([cc, "buildexe", "reference.tn", "reference.exe", "--target",
                    "x86_64", "--verify", "--repro", "--ir-opt=all"],
                   env=env, cwd=work, check=True, timeout=90)
    subprocess.run([work / "reference.exe"], env=env, cwd=work, check=True, timeout=45)
    frame = (work / "frame.xrgb").read_bytes()
    if len(frame) != 1366 * 768 * 4 or hashlib.sha256(frame).hexdigest() != FRAME_HASH:
        raise ValueError("CPU frame differs from expected XRGB output")
    surface, *samples = struct.unpack("<13q", (work / "timings.bin").read_bytes())
    report = {"host": platform.platform(), "machine": platform.machine(),
              "target": "x86_64", "size": [1366, 768], "frame_sha256": FRAME_HASH,
              "cpu": {"buffer_bytes": surface + len(frame), "render_to_submit": timings(samples)},
              "gpu": {"status": "skipped"} if args.cpu_only else gpu_pass(work)}
    text = json.dumps(report, indent=2)
    (work / "report.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.require_gpu and report["gpu"]["status"] != "matched":
        raise SystemExit("Hardware D3D11 provider required")


if __name__ == "__main__":
    main()
