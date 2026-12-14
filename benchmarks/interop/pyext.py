"""Build and exercise a real tezzc extension in disposable CPython processes."""
import argparse
import gc
import importlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "TEZZ/tests/conformance/python_bridge/native_values.tn"


def expect(error, operation, *args):
    try:
        operation(*args)
    except error:
        return
    raise AssertionError(f"expected {error} from {operation.__name__}")


def exercise(directory):
    sys.path.insert(0, str(directory))
    module = importlib.import_module("tn_values")
    assert Path(module.__file__).resolve().parent == directory
    assert not hasattr(module, "no_count")
    assert module.toggle(False) is True and module.toggle(True) is False
    expect(TypeError, module.toggle, 0)
    expect(TypeError, module.call_helper)
    assert module.call_helper(40) == 42
    assert module.call_helper(2**63 - 1) == -(2**63) + 1
    expect(OverflowError, module.increment, 2**63)
    for value in (0, 2**63, 2**64 - 1):
        assert module.echo_u64(value) == value
    for value in (-1, 2**64):
        expect(OverflowError, module.echo_u64, value)
    for function, low, high in ((module.echo_i8, -128, 127), (module.echo_u8, 0, 255)):
        assert function(low) == low and function(high) == high
        expect(ValueError, function, high + 1)
        expect((OverflowError, ValueError), function, low - 1)
    assert module.scale_single(16777217, 1) == 16777216
    assert module.scale_double(16777217, 1) == 16777217
    for function in (module.scale_single, module.scale_double):
        assert function(1.25, -2) == -2.5
        assert math.copysign(1, function(-0.0, 1)) == -1
        assert math.isnan(function(float("nan"), 1))
        assert function(float("inf"), -1) == -math.inf
    original = bytes([11, 22, 33])
    assert module.exchange(original, 3, 255) == 33 and original[-1] == 33
    assert module.exchange(b"", 0, 0) == -1
    data = bytearray(b"abc")
    assert module.exchange(data, 2, 255) == 98 and data == b"a\xffc"
    assert module.reset(data, 3) is None and data[0] == 0
    expect(BufferError, module.reset, memoryview(data)[::2], 2)
    expect(ValueError, module.exchange, original, -1, 0)
    expect(ValueError, module.exchange, data, 4, 1)
    gc.collect()
    before = sys.getrefcount(data), sys.getrefcount(original)
    for _ in range(1000):
        assert module.sum_last(data, 3, original, 2) == 121
        expect(TypeError, module.sum_last, data, 3, None, 1)
        expect(ValueError, module.sum_last, original, 1, data, 4)
        expect(ValueError, module.exchange, data, 1, 256)
        # Resizing a bytearray with a leaked buffer export raises BufferError.
        data.append(0)
        data.pop()
    gc.collect()
    assert before == (sys.getrefcount(data), sys.getrefcount(original))
    start = time.perf_counter_ns()
    total = sum(module.increment(i) for i in range(100000))
    elapsed = time.perf_counter_ns() - start
    assert total == 5000050000
    print(json.dumps({"ns_per_call_including_python_loop": elapsed / 100000}))


def roundtrip(compiler, cc, folder):
    fixture = ROOT / "TEZZ/tests/conformance/abi/support/roundtrip.tn"
    subprocess.run([compiler, "buildir", fixture, "roundtrip.c", "--target", "hosted-c",
                    "--freestanding"], cwd=folder, check=True, timeout=60)
    binary = folder / ("roundtrip.exe" if os.name == "nt" else "roundtrip")
    subprocess.run([cc, "-std=c11", "-O2", "-I.", "roundtrip.c", fixture.with_suffix(".c"),
                    "tn_values_native.c", "-o", binary], check=True, cwd=folder, timeout=90)
    subprocess.run([binary], cwd=folder, check=True, timeout=30)


def install_wheel(folder):
    """Exercise the installer and test only the files shipped in the wheel."""
    pip = [sys.executable, "-m", "pip", "--disable-pip-version-check", "--no-cache-dir"]
    subprocess.run([*pip, "wheel", "--no-index", "--no-deps", "--no-build-isolation",
                    "--wheel-dir", "dist", "."], cwd=folder, check=True, timeout=180)
    wheel, = (folder / "dist").glob("tn_values-*.whl")
    target = folder / "installed"
    subprocess.run([*pip, "install", "--no-index", "--no-deps", "--target", target, wheel],
                   cwd=folder, check=True, timeout=90)
    return target, wheel.name


def main():
    if not __debug__:
        raise SystemExit("Run without Python assertion stripping")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--processes", type=int, default=3)
    parser.add_argument("--wheel", action="store_true",
                        help="build and install a wheel offline, then test the installed extension")
    parser.add_argument("--keep-wheel", action="store_true",
                        help="retain the verified wheel in the report directory")
    parser.add_argument("--cc", help="also compile a C callback and returned-buffer test with Clang or GCC")
    args = parser.parse_args()
    if args.keep_wheel and not args.wheel:
        parser.error("--keep-wheel requires --wheel")
    if args.processes < 1:
        parser.error("--processes must be positive")
    args.out.mkdir(parents=True, exist_ok=True)
    compiler = args.compiler.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="tn extension ", dir=args.out.resolve()) as temp:
        folder = Path(temp)
        subprocess.run([compiler, "pyext", FIXTURE, folder, "--module", "tn_values",
                        "--emit-native", "--freestanding"], check=True, cwd=folder, timeout=60,
                       env=dict(os.environ, TEZZ_SDK_ROOT=str(ROOT / "TEZZ")))
        manifest = (folder / "pyext_manifest.tnx").read_text(encoding="utf-8")
        assert "fn.no_count=skipped reason=byte buffer requires" in manifest
        if args.cc:
            roundtrip(compiler, args.cc, folder)
        if args.wheel:
            location, wheel = install_wheel(folder)
        else:
            location, wheel = folder, None
            subprocess.run([sys.executable, "setup.py", "build_ext", "--inplace"], cwd=folder,
                           check=True, timeout=180)
        samples = []
        for _ in range(args.processes):
            run = subprocess.run([sys.executable, "-I", "-X", "dev", Path(__file__).resolve(),
                                  "--child", location], cwd=location, capture_output=True,
                                 text=True, timeout=60)
            if run.returncode or run.stderr:
                raise RuntimeError((run.returncode, run.stdout, run.stderr))
            samples.append(json.loads(run.stdout)["ns_per_call_including_python_loop"])
        summary = {"python": sys.version, "processes": len(samples), "status": "pass",
                   "callback_compiler": args.cc, "wheel": wheel,
                   "buffer_iterations": len(samples) * 1000,
                   "median_ns_per_call_including_python_loop": statistics.median(samples)}
        if args.keep_wheel:
            shutil.copy2(folder / "dist" / wheel, args.out / wheel)
        (args.out / "results.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(summary))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        exercise(Path(sys.argv[2]))
    else:
        main()
