"""Paired offscreen glass timing. Use an extracted SDK or a pinned private ZIP."""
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
import sys
import tempfile
from zipfile import ZipFile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stats(ns):
    ordered = sorted(v / 1e6 for v in ns)
    return dict(samples=len(ns), median_ms=median(ordered),
                p95_ms=ordered[math.ceil(.95 * len(ns)) - 1], peak_ms=max(ordered))


def present(kit, work, env, width, height):
    source = Path(__file__).with_name("window_present.tn").read_text(encoding="utf-8")
    source = source.replace("3147264", str(3 * width * height)).replace(
        "let w = 1366", f"let w = {width}").replace("let h = 768", f"let h = {height}")
    (work / "present.tn").write_text(source, encoding="utf-8")
    subprocess.run([kit / "bin/tezzc.exe", "buildexe", "present.tn", "present.exe",
                    "--target", "x86_64", "--windows-gui", "--verify", "--repro", "--ir-opt=all"],
                   cwd=work, env=env, check=True, timeout=120)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    subprocess.run([work / "present.exe"], cwd=work, env=env, check=True,
                   startupinfo=startup, timeout=60)
    rows = list(struct.iter_unpack("<5q", (work / "present.ns").read_bytes()))
    if len(rows) != 24 or any(r[0] not in (0, 1, 2) or min(r[1:]) < 0 for r in rows):
        raise ValueError("invalid presentation timings")
    return dict(rows=rows, modes=sorted(set(r[0] for r in rows)),
                paint_callbacks=sum(bool(r[3] or r[4]) for r in rows),
                copy=stats([r[1] for r in rows[1:]]), submit=stats([r[2] for r in rows[1:]]))


def measure(kit, work, width, height, preview, replay):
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
    ns = struct.unpack("<48q", (work / "timing.ns").read_bytes())
    frames = (work / "frames.xrgb").read_bytes()
    stride = width * height * 4
    if min(ns) <= 0 or len(frames) != 3 * stride:
        raise ValueError("invalid sample")
    hashes = [sha(frames[i:i+stride]) for i in range(0, len(frames), stride)]
    if len(set(hashes)) != 3:
        raise ValueError("stale backdrop")
    if preview:
        sys.path.insert(0, str(kit / "tools/devkit"))
        from preview import png
        preview.mkdir(parents=True, exist_ok=True)
        (preview / f"glass-{width}.png").write_bytes(png(frames[:stride], width, height))
    # Discard the first pair. Full updates at 8 and 16 must never be
    # misreported as sparse refreshes or buried in the local-motion p95.
    return dict(source=sha(source.encode()), frames=hashes, ns=ns,
                presentation=present(kit, work, env, width, height) if replay else None,
                reference=stats(ns[2::2]), refresh=stats([ns[17], ns[33]]),
                motion=stats([ns[2*i+1] for i in range(1, 24) if i % 8]))


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--sdk", type=Path)
    g.add_argument("--archive", type=Path)
    p.add_argument("--sha256")
    p.add_argument("--preview-dir", type=Path)
    p.add_argument("--present", action="store_true", help="Also submit 24 frames in a hidden Windows host")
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
            case = measure(kit, root / str(w), w, h, args.preview_dir, args.present)
            result["cases"][f"{w}x{h}"] = case
            print(w, case["reference"], case["motion"], flush=True)
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
