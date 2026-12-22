"""Compare full TezzNative frames and optional hardware readback to a CPU oracle."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OPS = {1: "copy", 2: "cursor", 4: "triangles", 8: "video"}
W, H = 128, 96


def inside(x, y, points):
    for (a, b), (c, d) in zip(points, points[1:] + points[:1]):
        area = (c-a)*(y+0.5-b) - (d-b)*(x+0.5-a)
        if area < 0 or (area == 0 and not (d < b or (d == b and c > a))):
            return False
    return True


def reference():
    bg = 0x173451
    words = {op: [bg] * (W*H) for op in OPS.values()}
    planes = bytes((i*53 + i//127 + 7) % 256 for i in range(W*H*3//2))
    for i in range(W*H):
        y, x = divmod(i, W)
        if 12 <= x < 124 and 9 <= y < 82:
            words["copy"][i] = (0x654321 + (i-5*W-9)*13579) & 0xffffff
        if 21 <= x < 37 and 43 <= y < 59:
            alpha = (y-43)*16 + x-21
            fg = alpha*9867
            color = 0
            for shift in (16, 8, 0):
                total = ((fg >> shift) & 255)*alpha + ((bg >> shift) & 255)*(255-alpha)
                color |= ((total+127)//255) << shift
            words["cursor"][i] = color
        if inside(x, y, [(9, 5), (101, 83), (11, 80)]):
            words["triangles"][i] = 0x37EABC
        elif inside(x, y, [(23, 91), (39, 10), (124, 32)]):
            words["triangles"][i] = 0xD47809
        j = W*H + (y//2)*(W//2) + x//2
        c, d, e = 298*(planes[i]-16)+128, planes[j]-128, planes[j+W*H//4]-128
        rgb = (c+409*e, c-100*d-208*e, c+516*d)
        words["video"][i] = sum(max(0, min(255, n//256)) << shift
                                for n, shift in zip(rgb, (16, 8, 0)))
    return {name: struct.pack(f"<{W*H}I", *arr) for name, arr in words.items()}


def compare(work, suffix, frames):
    for name, expected in frames.items():
        actual = (work / (name + suffix)).read_bytes()
        assert len(actual) == len(expected), (work, name, len(actual))
        if actual != expected:
            at = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
            raise AssertionError((work, name, "pixel", at//4, actual[at], expected[at]))


def hardware(out, frames, required):
    shutil.copyfile(HERE / "d3d.cpp", out / "d3d.cpp")
    exe = out / "device.exe"
    subprocess.run(["clang++", "-std=c++17", "-O2", "-Wall", "-Wextra", "d3d.cpp",
                    "-o", exe.name, "-ld3d11", "-ld3dcompiler", "-ldxgi"],
                   cwd=out, timeout=90, check=True)
    device = subprocess.run([exe], cwd=out, stdout=subprocess.PIPE, text=True, timeout=30)
    if device.returncode == 77 and not required:
        return {"status": "unavailable", "reason": device.stdout.strip()}
    device.check_returncode()
    adapter, *rows = device.stdout.splitlines()
    assert adapter.startswith("adapter ") and len(rows) == len(OPS)
    times = {op: int(ns) for op, ns in map(str.split, rows)}
    assert set(times) == set(frames) and min(times.values()) >= 0
    compare(out, ".gpu", frames)
    return {"status": "matched", "adapter": adapter, "submit_to_map_ns": times}


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    gpu = cli.add_mutually_exclusive_group()
    gpu.add_argument("--software-only", action="store_true")
    gpu.add_argument("--require-gpu", action="store_true")
    args = cli.parse_args()
    cc = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    version = shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk))
    frames = reference()
    report = dict(passed=False, compiler=sha256(cc.read_bytes()).hexdigest(),
                  runtime=sha256(dll.read_bytes()).hexdigest(), software={},
                  reference={op: sha256(frame).hexdigest() for op, frame in frames.items()},
                  hardware={"status": "skipped"})
    try:
        for mode, flags in (("default", []), ("all", ["--ir-opt=all"])):
            work = out / mode
            work.mkdir()
            (work / "lib").mkdir()
            release = json.loads(version.read_text())["version"]
            (work / "tezz.mod").write_text("name = graphicshost\nversion = 0.1.0\nmodule_root = lib\n"
                                           f"sdk_version = {release}\n")
            shutil.copyfile(HERE / "software.tn", work / "software.tn")
            shutil.copyfile(dll, work / dll.name)
            exe = work / "software.exe"
            subprocess.run([cc, "buildexe", "software.tn", exe.name, "--target", "x86_64",
                            "--verify", "--repro", *flags], cwd=work, env=env, timeout=90, check=True)
            assert sha256((work / dll.name).read_bytes()).hexdigest() == report["runtime"]
            proc = subprocess.run([exe], cwd=work, stdout=subprocess.PIPE, text=True, timeout=30)
            assert proc.returncode == 42, (mode, proc.returncode, proc.stdout)
            rows = report["software"][mode] = {}
            for line in proc.stdout.splitlines():
                op, declined, first, mean = map(int, line.split())
                name = OPS[op]
                path = {0: "disabled", 1: "declined"}[declined]
                assert min(first, mean) >= 0 and path not in rows.setdefault(name, {})
                rows[name][path] = dict(first_ns=first, mean_warm_ns=mean)
            assert set(rows) == set(frames) and all(len(row) == 2 for row in rows.values())
            compare(work, ".rgb", frames)
            print("PASS", mode, "all four software frames, disabled and declined")
        if not args.software_only:
            report["hardware"] = hardware(out, frames, args.require_gpu)
        print("Hardware:", report["hardware"])
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
