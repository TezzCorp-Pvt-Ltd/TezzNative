"""Compare the packaged device path with portable glass, including readback."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import struct
import subprocess
import tempfile
import time
from zipfile import ZipFile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stats(ns):
    ordered = sorted(v / 1e6 for v in ns)
    return dict(samples=len(ns), median_ms=median(ordered),
                p95_ms=ordered[math.ceil(.95 * len(ns)) - 1], peak_ms=max(ordered))


def measure(kit, work, width, height, require_gpu):
    work.mkdir()
    source = Path(__file__).with_suffix(".tn").read_text(encoding="utf-8")
    source = source.replace("1049088", str(width * height)).replace(
        "let w = 1366", f"let w = {width}").replace("let h = 768", f"let h = {height}")
    (work / "test.tn").write_text(source, encoding="utf-8")
    shutil.copyfile(kit / "bin/tnrt.dll", work / "tnrt.dll")
    env = dict(os.environ, TEZZ_SDK_DIR=str(kit), TEZZ_SDK_ROOT=str(kit),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "packages"))
    subprocess.run([kit / "bin/tezzc.exe", "buildexe", "test.tn", "bench.exe",
                    "--target", "x86_64", "--verify", "--repro", "--ir-opt=all"],
                   cwd=work, env=env, check=True, timeout=120)
    subprocess.run([work / "bench.exe"], cwd=work, env=env, check=True, timeout=240)
    # Windows can briefly retain the image mapping after process exit.
    for attempt in range(21):
        try:
            (work / "bench.exe").unlink()
            break
        except PermissionError:
            if attempt == 20:
                raise
            time.sleep(.05)
    rows = struct.unpack("<32q", (work / "timing.ns").read_bytes())
    gpu, cpu, failed, reused = rows[28:]
    if min(rows[:28]) <= 0 or gpu + cpu != 14 or failed > 1 or reused:
        raise ValueError("inconsistent timings or path counts")
    if require_gpu and gpu != 14:
        raise ValueError(f"only {gpu} of 14 hardware frames")
    return dict(hardware=gpu, software=cpu, failures=failed,
                reference=stats(rows[4:28:2]), retained=stats(rows[5:28:2]),
                source=sha(source.encode()), ns=rows[:28])


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--sdk", type=Path)
    g.add_argument("--archive", type=Path)
    p.add_argument("--sha256")
    p.add_argument("--require-gpu", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    with tempfile.TemporaryDirectory(prefix="TezzGlass ") as folder:
        root = Path(folder)
        kit = args.sdk
        if args.archive:
            if sha(args.archive.read_bytes()) != args.sha256:
                raise ValueError("archive hash mismatch")
            with ZipFile(args.archive) as package:
                package.extractall(root)
            kit = root / "TEZZOS-SDK"
        kit = kit.resolve(strict=True)
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        result = dict(cpu=cpu, os=platform.platform(), compiler=sha((kit / "bin/tezzc.exe").read_bytes()),
                      runtime=sha((kit / "bin/tnrt.dll").read_bytes()), cases={})
        for w, h in [(1366, 768), (1920, 1080)]:
            case = measure(kit, root / str(w), w, h, args.require_gpu)
            result["cases"][f"{w}x{h}"] = case
            print(w, case["reference"], case["retained"], case["hardware"], flush=True)
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
