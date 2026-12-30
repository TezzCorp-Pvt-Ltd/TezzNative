"""Check callback dispatch and capture behavior independently of clock timing."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from run import WORKLOADS, reference

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--tezzc", type=Path, help="candidate compiler overriding the kit compiler")
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    cc = (args.tezzc or sdk / "bin/tezzc.exe").resolve(strict=True)
    guard = HERE.parents[1] / "TEZZ/tests/concurrency_t4/portable/bound_calls.tn"
    tests = [(WORKLOADS[key].with_suffix(".tn"), reference(key), 0) for key in ("callbacks", "layout")]
    tests.append((guard, "", 42))
    temp = TemporaryDirectory(prefix="Tezz callbacks ")
    try:
        cwd = Path(temp.name)
        env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                   TEZZ_PACKAGE_CACHE=str(cwd / "packages"), TEZZ_BUILD_CACHE="0")
        shutil.copyfile(sdk / "bin/tnrt.dll", cwd / "tnrt.dll")
        for path, expected, code in tests:
            ir = subprocess.run([cc, "ir", path], cwd=cwd, env=env, text=True,
                                capture_output=True, check=True, timeout=90).stdout
            indirect = len(re.findall(r"(?m)^\s*callptr\s+", ir))
            # The two mutable loop and escaped targets must stay indirect.
            if indirect != (2 if path == guard else 0):
                raise RuntimeError((path, "unexpected indirect calls", indirect))
            if path.stem == "callbacks" and re.search(r"(?m)^\s*call\s+.*= step\(", ir):
                raise RuntimeError("scalar callback was not inlined")
            if path.stem == "layout" and not re.search(r"(?m)^\s*call\s+.*= offset\(", ir):
                raise RuntimeError("missing aggregate callback")
            for mode in ("none", "default", "all"):
                exe = cwd / f"{path.stem}-{mode}.exe"
                command = [cc, "buildexe", path, exe, "--target", "x86_64", "--verify", "--repro"]
                if mode != "default":
                    command.append("--ir-opt=" + mode)
                subprocess.run(command, cwd=cwd, env=env, timeout=120, check=True)
                outcome = subprocess.run([exe], cwd=cwd, env=env, capture_output=True, timeout=30)
                if (outcome.returncode != code or outcome.stderr or
                        outcome.stdout.decode("ascii").strip() != expected):
                    raise RuntimeError((path, mode, outcome.returncode, outcome.stdout, outcome.stderr))
        print("Passed 3 IR dispatch checks and 9 Windows x64 executions")
    finally:
        for attempt in range(21):
            try:
                temp.cleanup()
                break
            except PermissionError:
                if attempt == 20:
                    raise
                time.sleep(.1)


if __name__ == "__main__":
    main()
