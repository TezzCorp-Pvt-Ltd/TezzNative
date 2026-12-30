"""Render and compare the actual narrow TezzKit gallery, without a desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import tempfile
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/devkit"))
from preview import png
EXPECTED = {
    "activity": "11cde7d899a0182015c9401bc3ad83bce0a255d26f9f2bd5415b92554e72c259",
    "conflict": "84f6a6a9672b5961c054f500717ec4bfd2886ff488ddecebc2b095744327eb70",
    "dialog": "d0903edb7a6a8a9ed057afe37008857a086d0ca8f00b1a7ead1e85e8364b08f4",
    "library": "7e1725b94211e5017e5ccc8c46eaadb3928938edf49a30c4dfb176a427159d13",
    "playlist": "cfccfbb2b51e7d2d7b5487d2d1e5e337b598e6161dd55242e2bbc95e301de592",
}
GLASS = {
    "activity": "73a8a3a2c2fe4e32c9f4811f1f11758fc94500297e363d0174cb4d070a88a447",
    "conflict": "af3b95ab52330379d032fc91cea8d7006a2502895f2632a81b2d5b9f7db04365",
    "dialog": "6fe6627c56892df6461002d86dd84e887bd45d12f32eb58d7a45c3c785102308",
    "library": "91db3902d42f8c7bff3293c26ec97a3536a491a0e9133a60bac783c884cea2cd",
    "playlist": "178247f57ddb211372073255b1d4839c1ed145116e79c7af771cc0667d2075ac",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--glass", action="store_true")
    parser.add_argument("--uncached", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "gallery-tests")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=args.out.resolve()))
    print("Gallery output", work, flush=True)
    sdk = work / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"))
    compiler = args.tezzc.resolve(strict=True)
    shutil.copyfile(args.runtime_dir / "tnrt.dll", work / "tnrt.dll")
    for source in (HERE / "gallery.tn", ROOT / "TEZZ/examples/dx/gallery_window.tn"):
        shutil.copyfile(source, work / source.name)
        if source.name == "gallery.tn" and not args.glass:
            (work / source.name).write_bytes(source.read_bytes().replace(b"glass = true", b"glass = false"))
        elif source.name == "gallery.tn" and args.uncached:
            (work / source.name).write_bytes(source.read_bytes().replace(b"cached = true", b"cached = false"))
        subprocess.run([compiler, "buildexe", source.name, source.stem + ".exe",
                        "--target", "x86_64", "--verify", "--repro", "--ir-opt=all"],
                       env=env, cwd=work, check=True, timeout=120)
    subprocess.run([work / "gallery.exe"], env=env, cwd=work, check=True, timeout=45)
    actual = {}
    for name, expected in (GLASS if args.glass else EXPECTED).items():
        pixels = (work / (name + ".xrgb")).read_bytes()
        actual[name] = hashlib.sha256(pixels).hexdigest()
        (work / (name + ".png")).write_bytes(png(pixels, 312, 272))
        if len(pixels) != 312 * 272 * 4 or actual[name] != expected:
            raise ValueError(f"Unexpected gallery frame {name} ({actual[name]})")
    size, *times = struct.unpack("<21q", (work / "gallery.ns").read_bytes())
    if size <= 0 or min(times) <= 0:
        raise ValueError("Incomplete timing or memory measurement")
    report = dict(target="x86_64", width=312, height=272, glass=args.glass,
                  cached=args.glass and not args.uncached, hashes=actual,
                  compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
                  buffer_bytes=size, conflict_frames_ns=times[7:], median_ns=median(times[7:]))
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Checked five gallery frames. Median conflict frame (ms)", report["median_ns"] / 1e6)


if __name__ == "__main__":
    main()
