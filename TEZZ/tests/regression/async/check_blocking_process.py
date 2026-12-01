"""Prove that a running child process leaves the sole coroutine worker free."""

import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys


TEZZ = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parent / "support/blocking_process.tn"
CHILD = """from pathlib import Path
import sys
import time

Path("process-started").touch()
deadline = time.monotonic() + 8
while not Path("release-process").exists():
    if time.monotonic() >= deadline:
        raise SystemExit(1)
    time.sleep(0.01)
sys.stdout.write("process finished")
"""


def run(command, cwd, env):
    result = subprocess.run([str(arg) for arg in command], cwd=cwd, env=env, timeout=20,
                            capture_output=True, text=True)
    if result.returncode:
        raise AssertionError((command, result.returncode, result.stdout, result.stderr))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    compiler, out = args.compiler.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    python = Path(sys.executable)
    child_command = [python.name, "process-helper.py"]
    command = subprocess.list2cmdline(child_command) if os.name == "nt" else shlex.join(child_command)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(TEZZ), TN_ASYNC_THREADS="1", TN_BLOCKING_THREADS="1",
               TN_TEST_PROCESS_COMMAND=command, PATH=str(python.parent) + os.pathsep + os.environ.get("PATH", ""))
    executable = out / ("blocking-process.exe" if os.name == "nt" else "blocking-process")
    run([compiler, "buildexe", FIXTURE, executable, "--verify"], out, env)
    for backend in ("bc", "ir", "native"):
        invocation = [executable] if backend == "native" else [compiler, "run", FIXTURE, f"--{backend}"]
        for operation in ("run", "system", "capture", "cancel", "offload"):
            cwd = out / backend / operation
            cwd.mkdir(parents=True, exist_ok=True)
            for marker in ("process-started", "release-process"):
                (cwd / marker).unlink(missing_ok=True)
            (cwd / "process-helper.py").write_text(CHILD, encoding="utf-8")
            run(invocation, cwd, dict(env, TN_TEST_PROCESS_OPERATION=operation))
            print(f"PASS {backend} blocking process {operation}", flush=True)


if __name__ == "__main__":
    main()
