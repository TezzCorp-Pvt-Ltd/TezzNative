"""Time reactive and forced display-list updates on the same Windows x64 host."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True, help="SDK root containing lib and bin")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pairs", type=int, default=11)
    args = parser.parse_args()
    if os.name != "nt" or args.pairs < 3:
        parser.error("Use Windows and at least three measured pairs")
    folder = args.out.resolve()
    folder.mkdir(parents=True)
    sdk = args.sdk.resolve(strict=True)
    compiler = args.tezzc.resolve(strict=True)
    env = dict(os.environ, TEZZ_SDK_DIR=str(sdk), TEZZ_SDK_ROOT=str(sdk),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(folder / "cache"))
    source = (HERE / "scene_updates.tn").read_text(encoding="utf-8")
    if source.count("ret measure(false)") != 1:
        raise ValueError("Policy switch changed")
    times = {"forced": [], "reactive": []}
    flags = ["--target", "x86_64", "--verify", "--repro", "--ir-opt=all"]
    for key in times:
        data = source if key == "reactive" else source.replace("ret measure(false)", "ret measure(true)")
        (folder / (key + ".tn")).write_text(data, encoding="utf-8")
        subprocess.run([compiler, "buildexe", key + ".tn", key + ".exe", *flags],
                       env=env, cwd=folder, check=True, timeout=60)
    runtime = folder / "tnrt.dll"
    if not runtime.is_file():
        runtime.write_bytes((sdk / "bin/tnrt.dll").read_bytes())
    for pair in range(args.pairs + 1):
        for name in (reversed(times) if pair % 2 else times):
            start = perf_counter_ns()
            subprocess.run([folder / (name + ".exe")], cwd=folder, check=True,
                           capture_output=True, timeout=20)
            elapsed = perf_counter_ns() - start
            if pair:
                times[name].append(elapsed)
    files = [compiler, runtime, folder / "forced.exe", folder / "reactive.exe"]
    report = dict(host=platform.machine(), flags=flags, runs_ns=times,
                  sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                  median_ns={k: median(v) for k, v in times.items()})
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report["host"], report["median_ns"])


if __name__ == "__main__":
    main()
