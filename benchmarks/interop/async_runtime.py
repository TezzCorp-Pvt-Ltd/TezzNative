"""Build once, then repeat native async fixtures with fixed worker counts."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CASES = {
    "async_http_request": "conformance/native",
    "async_contention": "conformance/native",
    "http_request_boundaries": "conformance/native",
    "reactor_suspend": "regression/async",
    "listener_ownership": "regression/net",
}
SERVER_FAILURES = {
    70: "server task failed", 71: "accept failed", 72: "request missing",
    73: "response send failed", 74: "path missing", 75: "unexpected path",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT / "TEZZ")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    args = parser.parse_args()
    if args.runs < 1 or not 1 <= args.parallel <= 16:
        parser.error("use positive runs and 1 to 16 simultaneous processes")
    compiler = args.compiler.resolve(strict=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve(strict=True)))
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    report = {"compiler": str(compiler), "parallel": args.parallel, "results": []}
    failures = 0
    for name in args.cases:
        source = ROOT / "TEZZ/tests" / CASES[name] / (name + ".tn")
        binary = folder / (name + (".exe" if os.name == "nt" else ""))
        subprocess.run([compiler, "buildexe", source, binary, "--verify"],
                       cwd=folder, env=env, timeout=90, check=True)
        for workers in (1, 2, None):
            run_env = env.copy()
            if workers is None:
                run_env.pop("TN_ASYNC_THREADS", None)
            else:
                run_env["TN_ASYNC_THREADS"] = str(workers)

            def run_once(_):
                try:
                    result = subprocess.run([binary], cwd=folder, env=run_env,
                                            capture_output=True, timeout=20)
                except subprocess.TimeoutExpired:
                    return "timeout"
                if result.returncode == 0:
                    return "pass"
                reason = SERVER_FAILURES.get(result.returncode) if name == "async_http_request" else None
                detail = reason or result.stderr.decode(errors="replace")[-300:]
                return f"exit {result.returncode} {detail}".strip()

            with ThreadPoolExecutor(max_workers=args.parallel) as pool:
                counts = Counter(pool.map(run_once, range(args.runs)))
            failures += args.runs - counts["pass"]
            row = {"case": name, "workers": workers or "default", "counts": dict(counts)}
            report["results"].append(row)
            print(json.dumps(row), flush=True)
            (folder / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    return int(failures != 0)


if __name__ == "__main__":
    sys.exit(main())
