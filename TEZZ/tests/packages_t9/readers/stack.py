"""Exercise two live 60 KiB locals in the console guest and reject a 64 KiB local at build."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
OS = HERE.parents[3] / "TEZZ-OS"
sys.path.insert(0, str(OS / "tools"))
from tezsdk import guest


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    if not __debug__:
        raise SystemExit("Python assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("tezzc", "guest", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    vm = args.guest.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(out), TEZZ_SDK_DIR=str(out),
               TEZZ_PACKAGE_CACHE=str(out / "cache"), TEZZ_BUILD_CACHE="0")
    source = (HERE / "stack.tn").read_text(encoding="ascii")
    assert source.count("61440") == 1
    report = dict(passed=False, vm=digest(vm), compiler=digest(compiler),
                  source=digest(HERE / "stack.tn"), modes={})
    try:
        for mode, flags in (("default", []), ("combined", ["--ir-opt=all", "--tezx-opt=all"])):
            work = out / mode
            work.mkdir()
            shutil.copytree(OS / "sdk/v1/os", work / "os")
            (work / "main.tn").write_text(source, encoding="ascii")
            (work / "large.tn").write_text(source.replace("61440", "65536"), encoding="ascii")
            options = ["--target", "tezzos-x86_64", "--verify", "--repro", *flags]
            failed = subprocess.run([compiler, "buildexe", "large.tn", "large.tezx", *options],
                                    cwd=work, env=env, capture_output=True, timeout=60)
            assert failed.returncode == 1 and b"64 KiB stack" in failed.stderr, failed
            assert not (work / "large.tezx").exists()
            subprocess.run([compiler, "buildexe", "main.tn", "main.tezx", *options],
                           cwd=work, env=env, check=True, timeout=60)
            file = work / "main.tezx"
            result = guest.run(file.read_bytes(), vm)
            assert (result["reason"], result["value"], result["stdout_hex"]) == ("exit", 42, ""), result
            report["modes"][mode] = dict(image=digest(file), guest=result, rejected_local_bytes=65536)
            print("PASS", mode, "dual 60 KiB stacks and oversized frame rejection")
        assert digest(vm) == report["vm"] and digest(compiler) == report["compiler"]
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
