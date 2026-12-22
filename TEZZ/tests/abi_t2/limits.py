"""Check TEZX diagnostics, previously built ABI 1.0 images and the unchanged SDK VM."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from run import HERE, ROOT, PASSES, n2, arity, programs, verify

ENTRY = "fn main() -> int:\n  ret 42\n"
IMPORT = 'import "./helper"\nfn main() -> int:\n  ret helper.run(42)\n'
HOST = "extern fn host(x:int) -> int\n"
APP = """import "./helper"
fn app_main(launch:*u8) -> int:
  ret helper.run(2)
"""
PROVIDER = HOST + """extern fn tezzos_worker() -> int
static let base:int = seed()
fn seed() -> int:
  ret 40
fn host_path(x:int) -> int:
  ret host(x)
fn plus(x:int) -> int:
  ret x + base
fn run(x:int) -> int:
  if tezzos_worker() != 0: ret 1
  cb:fn(int) -> int = plus
  ret cb(x)
"""

NEGATIVES = {
    "args33": (arity(33), "", "32 arguments"),
    "unused_unsafe_declaration": (HOST + ENTRY, "", "portable module or TEZZOS service"),
    "intrinsic": ("extern fn tezzos_call(a:int,b:int,c:int,d:f64) -> int\n" + ENTRY, "", "arguments must be int"),
    "entry": ("fn main() -> f32:\n  ret 1.0\n", "", "main() -> int"),
    "entries": (ENTRY + "fn app_main(launch:*u8) -> int:\n  ret 42\n", "", "exactly one entry point"),
    "worker": ("extern fn tezzos_worker() -> int\nfn worker(x:f64) -> int:\n  ret 42\nfn main() -> int:\n  ret tezzos_worker()\n", "", "worker(arg: int)"),
    "callback": ("fn add(x:int) -> int:\n  ret x\nfn main() -> int:\n  p:fn(int,int) -> int = add\n  ret p(1,2)\n", "", "function pointer signature must match"),
    "provider_call": (IMPORT, HOST + "fn run(x:int) -> int:\n  ret host(x)\n", "TEZZOS service"),
    "provider_pointer": (IMPORT, HOST + "fn run(x:int) -> int:\n  p:fn(int) -> int = host\n  ret p(x)\n", "local wrapper"),
    "provider_init": (IMPORT, HOST + "static let seed:int = host(1)\nfn run(input:int) -> int:\n  ret input\n", "TEZZOS service"),
}


MODES = [[f"--ir-opt={mode}"] for mode in ("none", *PASSES, "all")]
MODES += [["--ir-opt=all", "--tezx-opt=all"]]


def portable(args):
    # Reach the provider, callback and initializer, but never the host-only function.
    work = args.out / "portable"
    work.mkdir()
    (work / "input.tn").write_bytes(APP.encode())
    (work / "helper.tn").write_bytes(PROVIDER.encode())
    hashes = []
    for i, mode in enumerate(MODES):
        path = work / f"provider{i}.tezx"
        n2.run([args.tezzc, "buildexe", "input.tn", path.name, "--target",
                n2.TARGET, "--verify", "--repro", *mode], work)
        image = path.read_bytes()
        n2.execute(work, n2.runner(), image, 42)
        hashes.append(sha256(image).hexdigest())
    return hashes


def rejections(args):
    for name, (source, provider, required) in NEGATIVES.items():
        work = args.out / name
        work.mkdir()
        (work / "input.tn").write_bytes(source.encode())
        (work / "helper.tn").write_bytes(provider.encode())
        expected = "helper.tn" if provider else "input.tn"
        files = [work / "app.tezx", work / "app.tezdbg"]
        for f in files:
            f.write_bytes(b"previous")
        first = None
        for mode in MODES:
            command = [args.tezzc, "buildexe", "input.tn", files[0].name, "--target",
                       n2.TARGET, "--tezdbg", files[1].name, "--verify", *mode]
            p = subprocess.run(command, cwd=work, capture_output=True, timeout=30)
            log = (p.stdout + p.stderr).decode("utf-8", "replace")
            assert p.returncode == 1 and required in log, (name, mode, log)
            assert re.search(re.escape(expected) + r":[1-9]\d*:", log), log
            assert first is None or first == log, (name, mode, log)
            assert all(f.read_bytes() == b"previous" for f in files), (name, mode)
            first = log
    return len(NEGATIVES) * len(MODES)


def launch(image, vm, status, output):
    sys.path.insert(0, str(ROOT / "TEZZ-OS/tools"))
    from tezsdk import guest
    result = guest.run(image, vm)
    assert (result["reason"], result["value"], result["stdout_hex"]) == (
        "exit", status, output.hex()), result


def compatibility(args):
    evidence = json.loads((HERE.parent / "tezx_audit/evidence.json").read_text())
    passed = {}
    for key, sample in evidence["samples"].items():
        if not key.startswith(n2.TARGET + "/") or sample.get("result") != "ran":
            continue
        name = key.split("/")[1]
        path = args.legacy / name / "app.tezx"
        image = path.read_bytes()
        assert sha256(image).hexdigest() == sample["sha256"], key
        assert isinstance(n2.inspect(image), dict), key
        subprocess.run([args.tezzc, "inspect-tezx", path], check=True, capture_output=True, timeout=30)
        work = args.out / "legacy" / name
        work.mkdir(parents=True)
        n2.execute(work, n2.runner(), image, sample["application_exit"])
        if args.guest:
            launch(image, args.guest, sample["application_exit"], b"")
        passed[name] = sample["sha256"]
    assert len(passed) == 10, list(passed)
    return passed


def current(args):
    # Compile fresh trusted inputs. Never execute an arbitrary supplied image.
    selected = {"packet", "fp_output", "fp_edges", "fp_globals", "effects", "args32_return",
                "class_virtual", "closure_return", "reduced_float", "result_owned",
                "trait_associated", "generic_twice", "stable_modules"}
    passed = {}
    for program in programs():
        name, _, status, output = program
        if name not in selected:
            continue
        row = verify(args, n2.TARGET, program)
        work = args.out / n2.TARGET / name
        for mode, build in row["modes"].items():
            assert "failure" not in build, (name, mode, build)
        for mode in ("default", "combined"):
            image = (work / (mode + ".tezx")).read_bytes()
            launch(image, args.guest, status, output)
            passed[name + "/" + mode] = row["modes"][mode]["sha256"]
    assert len(passed) == len(selected) * 2
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--legacy", type=Path, help="T0 staged directory with <case>/app.tezx")
    parser.add_argument("--guest", type=Path, help="local trusted SDK VM ISO")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to keep validation enabled")
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    args.full = False
    os.environ.update(TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    report = dict(compiler=sha256(args.tezzc.read_bytes()).hexdigest(), rejected=rejections(args))
    print("PASS rejections", report["rejected"], flush=True)
    report["portable"] = portable(args)
    print("PASS provider", len(report["portable"]), flush=True)
    if args.guest:
        report["vm"] = sha256(args.guest.read_bytes()).hexdigest()
    if args.legacy:
        report["legacy"] = compatibility(args)
        print("PASS legacy", len(report["legacy"]), flush=True)
    if args.guest:
        report["guest"] = current(args)
        print("PASS guest", len(report["guest"]), flush=True)
    assert sha256(args.tezzc.read_bytes()).hexdigest() == report["compiler"], "Compiler changed"
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
