"""Run the T5 copy and verification loop on a real dense file on Windows x64."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CHUNK = 65536


def make_file(path, length):
    digest = sha256()
    unit = bytearray((i * 113 + 39) & 255 for i in range(CHUNK))
    with path.open("xb") as stream:
        for offset in range(0, length, CHUNK):
            struct.pack_into("<Q", unit, 0, offset)
            buf = memoryview(unit)[:min(CHUNK, length - offset)]
            stream.write(buf)
            digest.update(buf)
    return digest.hexdigest()


def check_file(path, length, expected):
    if path.stat().st_size != length:
        raise ValueError(f"wrong length for {path.name}")
    digest = sha256()
    with path.open("rb") as stream:
        for buf in iter(lambda: stream.read(CHUNK), b""):
            digest.update(buf)
    if digest.hexdigest() != expected:
        raise ValueError(f"content mismatch for {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", required=True, type=Path)
    parser.add_argument("--runtime-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--small", action="store_true", help="1 MiB smoke run only")
    args = parser.parse_args()
    root = args.out.resolve()
    root.mkdir(parents=True)
    compiler = args.tezzc.resolve(strict=True)
    length = (2**20 if args.small else 2**31) + 19
    if shutil.disk_usage(root).free < length * 2 + 512 * 1024**2:
        raise SystemExit("Insufficient space for both files and 512 MiB headroom")
    sdk = root / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    runtime = sdk / "bin/tnrt.dll"
    shutil.copyfile(args.runtime_dir / runtime.name, runtime)
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk),
               TEZZ_SDK_DIR=str(sdk), TEZZ_PACKAGE_CACHE=str(root / "cache"))
    source = root / "input.tn"
    shutil.copyfile(HERE / "dense.tn", source)
    exe = root / "dense.exe"
    subprocess.run([compiler, "buildexe", source.name, exe.name, "--target", "x86_64",
                    "--verify", "--repro", "--ir-opt=all"], cwd=root, env=env,
                   check=True, timeout=120)
    with tempfile.TemporaryDirectory(dir=root) as work:
        src, dst = Path(work) / "source.bin", Path(work) / "stage.bin"
        expected = make_file(src, length)
        result = subprocess.run([exe], cwd=work, env=env, capture_output=True, timeout=900)
        if result.returncode != 42 or result.stdout or result.stderr:
            raise RuntimeError(result)
        for path in (src, dst):
            check_file(path, length, expected)
    report = dict(passed=True, bytes=length, exit=42, file_sha256=expected,
                  hashes={p.name: sha256(p.read_bytes()).hexdigest()
                          for p in (compiler, runtime, source, sdk / "lib/core/pump.tn", exe)})
    (root / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"PASS {length} bytes read back and independently verified for both files")


if __name__ == "__main__":
    main()
