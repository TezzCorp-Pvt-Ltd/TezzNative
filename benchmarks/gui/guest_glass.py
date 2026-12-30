"""Exercise the 96 x 48 TezzKit material in an extracted private SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--stress", action="store_true",
                        help="also require the unoptimized full workload in a single guest launch")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("repeat must be positive")
    kit = args.sdk.resolve(strict=True)
    sys.path.insert(0, str(kit / "tools"))
    from tezsdk import guest
    source = Path(__file__).with_suffix(".tn").read_text(encoding="utf8")
    args.out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="guest-glass-", dir=args.out.resolve()))
    compiler = kit / "bin/tezzc.exe"
    env = dict(os.environ, TEZZ_SDK_ROOT=str(kit), TEZZ_SDK_DIR=str(kit), TEZZ_BUILD_CACHE="0")
    passes = [("damage", "fallback", []), ("fallback", "damage", []),
              ("combined", None, ["--ir-opt=all", "--tezx-opt=all"])]
    if args.stress:
        passes.append(("stress", None, []))
    report = dict(compiler=hashlib.sha256(compiler.read_bytes()).hexdigest(), variants={})
    print(work, flush=True)
    failed = False
    for name, omit, flags in passes:
        code = source
        if omit:
            assignment = f"let {omit} = true"
            if code.count(assignment) != 1:
                raise ValueError(f"missing pass switch for {omit}")
            code = code.replace(assignment, f"let {omit} = false")
        (work / f"{name}.tn").write_text(code, encoding="utf8")
        target = work / f"{name}.tezx"
        subprocess.run([compiler, "buildexe", f"{name}.tn", target.name, "--target",
                        "tezzos-x86_64", "--verify", "--repro", *flags],
                       check=True, timeout=90, env=env, cwd=work)
        image = target.read_bytes()
        runs = []
        report["variants"][name] = dict(sha256=hashlib.sha256(image).hexdigest(), runs=runs)
        for _ in range(args.repeat):
            result = guest.run(image, kit / "bin/sdk.iso")
            runs.append(result)
            if (result["reason"], result["value"], result["stdout_hex"]) != ("exit", 0, ""):
                failed = True
            (work / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print(name, [(r["reason"], r["value"]) for r in runs], flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
