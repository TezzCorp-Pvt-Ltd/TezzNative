"""Verify executable targets and their runtime-import boundaries."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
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
    macos = sys.platform == "darwin"
    arm64_compiler = False
    if windows:
        with compiler.open("rb") as image:
            image.seek(0x3c)
            image.seek(struct.unpack("<I", image.read(4))[0])
            arm64_compiler = image.read(6) == b"PE\0\0\x64\xaa"
    env = os.environ.copy()
    env["TEZZ_SDK_ROOT"] = str(root)
    env["TEZZ_SDK_DIR"] = str(root)
    env.pop("TEZZ_MACOS_CC", None)
    env.pop("TEZZ_MACOS_RUNTIME_DIR", None)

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

        def build_verified(target, fixture, output):
            command = [str(compiler), "buildexe", str(fixture), str(output), "--target", target, "--verify"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
            if result.returncode or not output.is_file() or "VERIFY:" not in result.stdout:
                raise AssertionError(f"{target} build/verify failed for {fixture}:\n{result.stdout}{result.stderr}")

        def run_executable(output):
            result = subprocess.run([str(output)], env=env, capture_output=True, text=True, timeout=60)
            if result.returncode:
                raise AssertionError(
                    f"{output.name} exited with {result.returncode}:\n{result.stdout}{result.stderr}"
                )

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

        restricted = ("x86",) if macos else ("x86", "macos", "macos-arm64")
        for target in restricted:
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

        # SDK library sources are compiled without the automatic hosted prelude.
        bare_dir = output_dir / "lib"
        bare_dir.mkdir()
        smoke_targets = (
            ("macos", 0x01000007, output_dir),
            ("macos-arm64", 0x0100000C, bare_dir),
        )
        if macos:
            import platform
            machine = platform.machine()
            smoke_targets = tuple(row for row in smoke_targets
                                  if row[0] == ("macos-arm64" if machine == "arm64" else "macos"))
        for target, cpu, source_dir in smoke_targets:
            smoke_source = source_dir / "macho-smoke.tn"
            smoke_source.write_text("fn main() -> int:\n  ret 0\n", encoding="utf-8")
            output = output_dir / (target + "-smoke")
            build_verified(target, smoke_source, output)
            magic, machine, _, file_type = struct.unpack_from("<IIII", output.read_bytes())
            if (magic, machine, file_type) != (0xFEEDFACF, cpu, 2):
                raise AssertionError(f"{target} did not emit the expected Mach-O executable type")
            print(f"PASS target={target} verified Mach-O format and architecture (cross-emission)", flush=True)

        if windows:
            output = output_dir / "x86-unsigned64.exe"
            build_verified("x86", unsigned64_source, output)
            image = output.read_bytes()
            header_offset, = struct.unpack_from("<I", image, 0x3c)
            if image[header_offset:header_offset + 6] != b"PE\0\0\x4c\x01":
                raise AssertionError("Expected an x86 PE executable")
            run_executable(output)
            print("PASS target=x86 verified and executed 64-bit integer arithmetic", flush=True)
        else:
            print("SKIP x86 unsigned 64-bit emitter check; PE emitter is Windows-only", flush=True)

        if arm64_compiler:
            output = output_dir / "windows-arm64-async.exe"
            build_verified("arm64", source, output)
            run_executable(output)
            print("PASS target=windows-arm64 verified and executed async with shared runtime imports", flush=True)
        else:
            print("SKIP Windows ARM64 executable check; requires an ARM64 compiler and its matching runtime", flush=True)

    passes = 2 + len(restricted) + len(smoke_targets) + windows + arm64_compiler
    print(f"BACKEND_GATE_SUMMARY pass={passes} skip={9 - passes} fail=0", flush=True)


if __name__ == "__main__":
    main()
