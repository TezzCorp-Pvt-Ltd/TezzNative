"""Check Linux ARM64 standalone reclamation and imported allocator routing."""
import argparse
from pathlib import Path
import platform
import resource
import struct
import subprocess
import sys
import tempfile

from run import WORKLOADS, native, reference


def dynamic(image):
    data = image.read_bytes()
    start, = struct.unpack_from("<Q", data, 32)
    width, count = struct.unpack_from("<HH", data, 54)
    if width != 56 or count < 2 or start + width * count > len(data):
        raise ValueError("invalid ELF program headers")
    return any(struct.unpack_from("<I", data, start + width * i)[0] == 3 for i in range(count))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tezzc", required=True, type=Path)
    ap.add_argument("--static-files", action="store_true",
                    help="expect an isolated compiler with built-in file stubs")
    args = ap.parse_args()
    if sys.platform != "linux" or platform.machine() != "aarch64":
        ap.error("requires native ARM64 Linux")
    compiler = args.tezzc.resolve(strict=True)
    native(compiler)
    here = Path(__file__).resolve().parent
    checks = {key: (path.with_suffix(".tn"), reference(key))
              for key, path in WORKLOADS.items()}
    checks.update(heap_reuse=(here / "heap_reuse.tn", "65792"),
                  heap_files=(here / "heap_files.tn", "1\n4096" if args.static_files else "2\n4096"),
                  memcpy_bounds=(here / "memcpy_bounds.tn", "6784"),
                  arm64_lowering=(here / "arm64_lowering.tn", "512"))
    with tempfile.TemporaryDirectory(prefix="tezz-arm64-") as scratch:
        for mode in ("default", "none", "all"):
            flags = [] if mode == "default" else ["--ir-opt=" + mode]
            for name, (src, answer) in checks.items():
                image = Path(scratch) / (name + "-" + mode)
                subprocess.run([compiler, "buildexe", src, image, "--target", "linux-arm64",
                                "--verify", "--repro", *flags], cwd=scratch, timeout=90, check=True)
                native(image)
                if name in ("heap_reuse", "heap_files", "allocation"):
                    if dynamic(image) != (name == "heap_files" and not args.static_files):
                        raise ValueError(f"allocator mode mismatch for {image}")
                result = subprocess.check_output([image], text=True, timeout=15, cwd=scratch)
                if result.strip() != answer:
                    raise ValueError((name, mode, result, answer))
    print(f"Passed {len(checks) * 3} ARM64 workload checks")


if __name__ == "__main__":
    # Keep the descriptor limit low enough to catch leaks in the fallback test.
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft == resource.RLIM_INFINITY or soft > 64:
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, hard))
    main()
