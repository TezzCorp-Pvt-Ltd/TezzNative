"""Run the local source and clean-SDK release checks."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "TEZZ/tests"
CONFORMANCE = TESTS / "conformance"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True, help="source-built tezzc")
    parser.add_argument("--out", type=Path, default=ROOT / "build/verification/local-phase1")
    parser.add_argument("--package", type=Path, help="MSI or Linux SDK archive with SHA-256 sidecar")
    parser.add_argument("--arch", choices=("x64", "arm64"))
    parser.add_argument("--require-http3-client", action="store_true", help="require HTTP/3 client coverage in the SDK")
    parser.add_argument("--ir", action="store_true", help="also run regressions in the IR interpreter")
    args = parser.parse_args()
    if bool(args.package) != bool(args.arch):
        parser.error("--package and --arch must be supplied together")
    if args.require_http3_client and not args.package:
        parser.error("--require-http3-client requires --package")
    compiler, out = args.compiler.resolve(), args.out.resolve()
    if not compiler.is_file():
        parser.error(f"compiler does not exist: {compiler}")
    package = args.package.resolve() if args.package else None
    if package and not package.is_file():
        parser.error(f"SDK package does not exist: {package}")

    env = dict(os.environ, TEZZ_SDK_ROOT=str(ROOT / "TEZZ"))
    for name in ("TEZZ_SDK_DIR", "TEZZ_LIB_PATH"):
        env.pop(name, None)

    for suite in ("run", "run-dx", "run-abi"):
        if os.name == "nt":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                       "-File", CONFORMANCE / f"{suite}.ps1", "-Tezzc", compiler]
        else:
            command = ["bash", CONFORMANCE / f"{suite}.sh", compiler]
        subprocess.run(command, cwd=ROOT, env=env, check=True)

    subprocess.run(
        [sys.executable, TESTS / "regression/package/check_sources.py",
         "--compiler", compiler, "--out", out / "library-sources"],
        cwd=ROOT, env=env, check=True,
    )
    subprocess.run(
        [sys.executable, TESTS / "regression/async/check_blocking_process.py",
         "--compiler", compiler, "--out", out / "blocking-process"],
        cwd=ROOT, env=env, check=True,
    )

    for backend in ("both", "ir") if args.ir else ("both",):
        subprocess.run(
            [sys.executable, TESTS / "run.py", "--compiler", compiler, "--suite", "regression",
             "--backend", backend, "--out", out / backend],
            cwd=ROOT, env=env, check=True,
        )

    if package:
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT / "TEZZC", text=True,
        ).strip()
        command = [sys.executable, CONFORMANCE / "check_sdk_install.py", "--package", package,
                   "--arch", args.arch, "--revision", revision, "--out", out / "sdk-install"]
        if args.require_http3_client:
            command.append("--require-http3-client")
        subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode or 1) from None
