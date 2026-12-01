"""Assert runtime-import features fail before emission on restricted targets."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    source = root / "tests/regression/async/async_fn_await.tn"
    unsigned64_source = root / "tests/regression/floats/unsigned64_arithmetic.tn"
    hlsl_source = root / "tests/regression/codegen/support/hlsl_iterable_unsupported.tn"
    compiler = args.compiler.resolve()
    windows = os.name == "nt"
    arm64_compiler = False
    if windows:
        with compiler.open("rb") as image:
            image.seek(0x3c)
            image.seek(struct.unpack("<I", image.read(4))[0])
            arm64_compiler = image.read(6) == b"PE\0\0\x64\xaa"
    env = os.environ.copy()
    env["TEZZ_SDK_ROOT"] = str(root)
    env["TEZZ_SDK_DIR"] = str(root)

    for command in ([], ["--help"], ["-h"], ["help"]):
        result = subprocess.run([str(compiler), *command], env=env, capture_output=True,
                                text=True, timeout=10)
        if result.returncode or "tezzc usage:" not in result.stdout + result.stderr:
            raise AssertionError(f"CLI help failed for {command}: exit={result.returncode}")
    incomplete = subprocess.run([str(compiler), "run"], env=env, capture_output=True,
                                text=True, timeout=10)
    if incomplete.returncode != 1:
        raise AssertionError(f"CLI accepted an incomplete run: exit={incomplete.returncode}")
    print("PASS CLI help exits successfully and incomplete commands fail", flush=True)

    with tempfile.TemporaryDirectory(prefix="tezz-backend-gates-") as temporary:
        output_dir = Path(temporary)
        hlsl_output = output_dir / "hlsl-unsupported.hlsl"
        command = [str(compiler), "buildir", str(hlsl_source), str(hlsl_output), "--target", "hlsl", "--experimental-gpu"]
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
        diagnostic = result.stdout + result.stderr
        expected = f"{hlsl_source}:3:3: tezzc error: for-in array iteration is not supported by the HLSL backend"
        if result.returncode == 0 or hlsl_output.exists() or expected not in diagnostic or "    for value in values:" not in diagnostic or "    ^" not in diagnostic:
            raise AssertionError(
                "HLSL unsupported construct did not produce a source-located diagnostic before output emission:\n"
                f"exit={result.returncode} output_exists={hlsl_output.exists()}\n{diagnostic}"
            )
        print("PASS HLSL unsupported construct reports its source location and emits no artifact", flush=True)

        for target in ("x86", "macos", "macos-arm64"):
            output = output_dir / (target + ".bin")
            command = [str(compiler), "buildexe", str(source), str(output), "--target", target]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            diagnostic = result.stdout + result.stderr
            expected = "requires native runtime imports"
            if result.returncode == 0 or output.exists() or expected not in diagnostic:
                raise AssertionError(
                    f"{target} did not fail before emission:\n"
                    f"exit={result.returncode} output_exists={output.exists()}\n{diagnostic}"
                )
            print(f"PASS target={target} rejected runtime imports before emission", flush=True)

        if windows:
            output = output_dir / "x86-unsigned64.bin"
            command = [str(compiler), "buildexe", str(unsigned64_source), str(output), "--target", "x86"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            diagnostic = result.stdout + result.stderr
            expected = "x86 unsigned division, remainder, and right shift are not implemented"
            if result.returncode == 0 or output.exists() or expected not in diagnostic:
                raise AssertionError(
                    f"x86 unsigned 64-bit arithmetic did not fail before emission:\n"
                    f"exit={result.returncode} output_exists={output.exists()}\n{diagnostic}"
                )
            print("PASS target=x86 rejected unsupported unsigned 64-bit arithmetic before emission", flush=True)

        else:
            print("SKIP x86 unsigned 64-bit emitter check; PE emitter is Windows-only", flush=True)

        if arm64_compiler:
            output = output_dir / "windows-arm64-async.exe"
            command = [str(compiler), "buildexe", str(source), str(output), "--target", "arm64", "--verify"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            diagnostic = result.stdout + result.stderr
            if result.returncode != 0 or not output.is_file() or "VERIFY:" not in diagnostic:
                raise AssertionError(
                    f"Windows ARM64 async/runtime-import artifact did not build and verify:\n"
                    f"exit={result.returncode} output_exists={output.exists()}\n{diagnostic}"
                )
            print("PASS target=windows-arm64 emitted and verified async/runtime-import executable", flush=True)
        else:
            print("SKIP Windows ARM64 executable check; requires an ARM64 compiler and its matching runtime", flush=True)

    passes = 5 + windows + arm64_compiler
    print(f"BACKEND_GATE_SUMMARY pass={passes} skip={7 - passes} fail=0", flush=True)


if __name__ == "__main__":
    main()
