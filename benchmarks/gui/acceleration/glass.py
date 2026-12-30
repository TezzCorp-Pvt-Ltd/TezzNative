"""Compare TezzNative lens raster with the Windows hardware compute pass."""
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
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def timings(samples):
    if len(samples) != 12 or min(samples) <= 0:
        raise ValueError("Incomplete timings")
    return dict(ns=samples, median_ms=median(samples) / 1e6, max_ms=max(samples) / 1e6)


def capture(work, size):
    hashes = []
    with work.open("rb") as f:
        for _ in range(2):
            frame = f.read(size)
            if len(frame) != size:
                raise ValueError("Short frame")
            hashes.append(digest(frame))
        if f.read(1) or hashes[0] == hashes[1]:
            raise ValueError("Invalid frame pair")
    return hashes


def run_tn(work, sdk, name, width, height):
    source = (HERE / (name + ".tn")).read_text(encoding="utf-8")
    source = source.replace("1049088", str(width*height)).replace(
        "let width = 1366", f"let width = {width}").replace(
        "let height = 768", f"let height = {height}")
    (work / (name + ".tn")).write_text(source, encoding="utf-8")
    env = dict(os.environ, TEZZ_SDK_DIR=str(sdk), TEZZ_SDK_ROOT=str(sdk),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "packages"))
    subprocess.run([sdk / "bin/tezzc.exe", "buildexe", name + ".tn", name + ".exe", "--target",
                    "x86_64", "--verify", "--repro", "--ir-opt=all"],
                   env=env, cwd=work, check=True, timeout=120)
    subprocess.run([work / (name + ".exe")], env=env, cwd=work, check=True, timeout=90)
    return digest(source.encode())


def dispatch(work, provider, width, size, save):
    option = "--glass-readback" if save else "--glass"
    result = subprocess.run([provider, option, str(width)], cwd=work,
                            stdout=subprocess.PIPE, encoding="utf-8", timeout=90)
    if result.returncode == 77:
        return dict(status="unavailable")
    result.check_returncode()
    name, metadata, *samples = result.stdout.splitlines()
    vendor, device, dedicated, shared, buffers = map(int, metadata.split())
    if buffers != 3 * size + 16:
        raise ValueError("Unexpected GPU buffer sizes")
    return dict(status="matched", adapter=name, vendor=vendor, device=device,
                dedicated_bytes=dedicated, shared_bytes=shared, buffer_bytes=buffers,
                frames_compared=14, upload_to_map=timings(list(map(int, samples))))


def measure(work, sdk, provider, width, height, finish, material):
    work.mkdir()
    shutil.copyfile(HERE / "glass.hlsl", work / "glass.hlsl")
    shutil.copyfile(sdk / "bin/tnrt.dll", work / "tnrt.dll")
    source = run_tn(work, sdk, "glass", width, height)
    cpu = struct.unpack("<14q", (work / "cpu.ns").read_bytes())
    size = width*height*4
    inputs = capture(work / "sources.xrgb", size)
    expected = capture(work / "expected.xrgb", size)
    if not set(inputs).isdisjoint(expected):
        raise ValueError("Unfiltered reference")
    report = dict(inputs=inputs, expected=expected, source_sha256=source,
                  cpu_raster=timings(cpu[2:]), gpu=dispatch(work, provider, width, size, finish))
    if finish and report["gpu"]["status"] == "matched":
        if capture(work / "gpu.xrgb", size) != expected:
            raise ValueError("Readback differs from the CPU optics reference")
        code = run_tn(work, sdk, "finish", width, height)
        ns = struct.unpack("<42q", (work / "finish.ns").read_bytes())
        report["kit"] = dict(source_sha256=code, frames_compared=14,
                             prepared=capture(work / "finished.xrgb", size),
                             cpu_prepare=timings(ns[6::3]), copy=timings(ns[7::3]),
                             finish=timings(ns[8::3]))
        if material:
            full = work / "material"
            full.mkdir()
            shutil.copyfile(work / "sources.xrgb", full / "sources.xrgb")
            shutil.copyfile(work / "finished.xrgb", full / "expected.xrgb")
            shader = b"#define KIT_MATERIAL 1\n" + (work / "glass.hlsl").read_bytes()
            (full / "glass.hlsl").write_bytes(shader)
            result = dispatch(full, provider, width, size, True)
            if result["status"] != "matched" or capture(full / "gpu.xrgb", size) != report["kit"]["prepared"]:
                raise ValueError("Full material did not match TezzKit")
            result["shader"] = digest(shader)
            report["material"] = result
            print(width, "TezzKit CPU and GPU medians (ms)",
                  report["kit"]["cpu_prepare"]["median_ms"], result["upload_to_map"]["median_ms"])
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--sdk", type=Path)
    group.add_argument("--archive", type=Path)
    p.add_argument("--sha256")
    p.add_argument("--provider", type=Path, help="Use a prebuilt trusted x64 parity.exe")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--require-gpu", action="store_true")
    p.add_argument("--finish", action="store_true", help="Compare accelerated TezzKit material with full preparation")
    p.add_argument("--material", action="store_true", help="Also compare a complete GPU tray with TezzKit, implies --finish")
    args = p.parse_args()
    if args.material:
        args.finish = True
    if args.out.exists():
        raise FileExistsError(args.out)
    with TemporaryDirectory(prefix="Tezz Optics ") as folder:
        root = Path(folder)
        sdk = args.sdk
        if args.archive:
            if digest(args.archive.read_bytes()) != args.sha256:
                raise ValueError("SDK hash mismatch")
            with ZipFile(args.archive) as archive:
                archive.extractall(root)
            sdk = root / "TEZZOS-SDK"
        sdk = sdk.resolve(strict=True)
        if args.provider:
            provider = args.provider.resolve(strict=True)
        else:
            host = root / "host"
            subprocess.run(["cmake", "-S", HERE, "-B", host, "-A", "x64"],
                           check=True, timeout=90)
            subprocess.run(["cmake", "--build", host, "--config", "Release"],
                           check=True, timeout=120)
            provider = host / "Release/parity.exe"
        report = dict(host=platform.platform(), machine=platform.machine(),
                      compiler=digest((sdk / "bin/tezzc.exe").read_bytes()),
                      runtime=digest((sdk / "bin/tnrt.dll").read_bytes()),
                      shader=digest((HERE / "glass.hlsl").read_bytes()),
                      provider=digest(provider.read_bytes()), cases={})
        for w, h in ((1366, 768), (1920, 1080)):
            case = measure(root / str(w), sdk, provider, w, h, args.finish, args.material)
            report["cases"][f"{w}x{h}"] = case
            print(w, case["cpu_raster"]["median_ms"], case["gpu"]["status"],
                  case["gpu"].get("upload_to_map", {}).get("median_ms"), flush=True)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        if (args.require_gpu or args.finish) and any(c["gpu"]["status"] != "matched" for c in report["cases"].values()):
            raise SystemExit("Hardware D3D11 provider required")


if __name__ == "__main__":
    main()
