"""Run the T9 private SDK, compiler and hosted loader checks in a new directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "guest", "runtime-dir", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--archive", type=Path, default=ROOT / "TEZZ-OS/build/tezx-n10/sdk")
    args = parser.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    vm = args.guest.resolve(strict=True)
    archive = args.archive.resolve(strict=True)
    rt = args.runtime_dir.resolve(strict=True)
    out = args.out.resolve()
    if out.is_relative_to(archive):
        parser.error("choose an output outside the archived SDK")
    out.mkdir(parents=True)
    report = dict(passed=False, compiler=digest(compiler), vm=digest(vm), suites={})

    def run(name, *options, script=None):
        print("Running", name, flush=True)
        dest = out / name
        started = monotonic()
        job = report["suites"][name] = dict(passed=False)
        runner = HERE / (script or name + "/check.py")
        subprocess.run([sys.executable, "-B", runner, "--tezzc", compiler,
                        "--out", dest, *options], cwd=ROOT, timeout=900, check=True)
        path = dest / "report.json"
        data = json.loads(path.read_bytes())
        assert data["passed"] is True and data["compiler"] == report["compiler"], name
        if "--guest" in options:
            assert data["vm"] == report["vm"], name
        job.update(passed=True, sha256=digest(path), seconds=round(monotonic() - started, 3))
        return data

    try:
        apps = run("packages", "--guest", vm)["examples"]
        assert set(apps) == {"local.calculator", "local.reminder", "local.textfind"}
        cross = out / "packages"
        files = cross / "packages"
        run("baseline", "--sdk", archive, "--cross", cross)
        run("readers", *(arg for app in sorted(apps) for arg in ("--image", files / (app + ".tezx"))))
        run("stack", "--guest", vm, script="readers/stack.py")
        run("lifecycle", "--packages", files)
        run("static", "--guest", vm)
        run("bridges")
        run("providers", "--guest", vm, "--runtime-dir", rt, "--full")
        run("inventory", script="../core_t3/inventory.py")
        assert digest(compiler) == report["compiler"] and digest(vm) == report["vm"]
        report["passed"] = True
        print("PASS T9", len(report["suites"]), "suites")
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
