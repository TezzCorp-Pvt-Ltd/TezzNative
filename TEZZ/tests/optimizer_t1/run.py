"""Offline T1 differential gate. Runs only the trusted programs listed here."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from random import Random
from statistics import median
import struct
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OS = ROOT / "TEZZ-OS"
AUDIT = HERE.parent / "tezx_audit/cases"
sys.path[:0] = [str(OS / "scratch"), str(OS / "tools")]
import test_tezx_n2 as n2
import test_tezx_n3 as n3
from tezsdk import guest

TARGETS = {n2.TARGET: ".tezx", "x86_64": ".exe", "linux": ".bin"}
PASSES = ("fold", "promote", "copy", "gvn", "dce", "licm", "inline")
SEED = 0x54455A58


def programs():
    rng = Random(SEED)
    name, source, status, output = n3.arithmetic(rng)
    # PE and ELF cannot report a signed 64-bit process exit code.
    yield name, source.replace(f"ret {status}", "ret 42"), 42, output
    yield n3.control_flow(rng)
    yield n3.tails()
    yield "edges", (HERE / "edges.tn").read_text(), 42, b""
    yield "effects", (HERE / "effects.tn").read_text(), 42, b"1234\n"
    for name in ("result_local", "closure_local"):
        yield name, (AUDIT / (name + ".tn")).read_text(), 42, b""
    nested = HERE.parent / "conformance/parser/valid/nested_blocks.tn"
    # The historical main compares with 5. Run the same classify function,
    # using 0 - 1 + 2 - 1 + 4 - 1 = 3 as an independent oracle.
    prefix, separator, _ = nested.read_text().partition("fn main()")
    assert separator
    yield "nested_blocks", prefix + "fn main() -> int:\n  ret classify(6)\n", 3, b""


def invoke(work, cmd, status=0):
    start = perf_counter_ns()
    p = subprocess.run(cmd, cwd=work, capture_output=True, timeout=60)
    elapsed = perf_counter_ns() - start
    assert p.returncode == status, (cmd, status, p.returncode, p.stdout[:300], p.stderr[:600])
    return elapsed, p.stdout, p.stderr


def flags(mode):
    return [] if mode == "baseline" else ["--ir-opt=" + mode]


def check_program(work, cmd, target, path, mode, name, status, output, vm):
    assert not path.exists()
    compile_ns, _, _ = invoke(work, cmd + flags(mode))
    image = path.read_bytes()
    result = dict(compile_ns=compile_ns, bytes=len(image), sha256=sha256(image).hexdigest())
    if target == n2.TARGET:
        assert isinstance(n2.inspect(image), dict)
        if name == "edges" and mode == "all":
            invoke(work, cmd + flags(",".join(reversed(PASSES))))
            assert path.read_bytes() == image, "Pass list order changed the result"
        if name == "worker":
            actual = guest.run(image, vm)
            assert (actual["reason"], actual["value"], actual["stdout_hex"]) == (
                "exit", status, output.hex()), actual
        else:
            n2.execute(work, n2.runner(), image, status, output)
            if name == "tails":
                # The backend's vector path and CPUID guard must survive the IR pass.
                vector_cmd = [*cmd[:3], "vector.tezx", *cmd[4:]]
                invoke(work, vector_cmd + flags(mode) + ["--tezx-opt=all", n3.SIMD])
                vector = (work / "vector.tezx").read_bytes()
                result["dispatch"] = n3.verify_dispatch(work, vector, status, output)
    else:
        launch = [path] if target == "x86_64" else [
            "wsl.exe", "--exec", "qemu-x86_64", "-L", "/usr/x86_64-linux-gnu",
            "-E", "LD_LIBRARY_PATH=.", "./" + path.name]
        _, stdout, stderr = invoke(work, launch, status)
        assert not stderr and stdout == output, (stdout[:200], output[:200], stderr[:200])
    return result


def check_errors(work, cmd, path, modes):
    diagnostic_tests = {
        AUDIT / "numeric_invalid.tn": b"type mismatch in assignment/call argument",
        AUDIT / "owned_copy.tn": b"extracting an owning Result payload requires a fresh Result or move(result)",
    }
    saved = {path: path.read_bytes()}
    if path.suffix == ".tezx":
        saved[work / "result.tezdbg"] = (work / "result.tezdbg").read_bytes()
        # Floating locals are legal since T2. Keep a hosted-only call behind
        # the return so DCE still cannot erase a target-specific diagnostic.
        diagnostic_tests[HERE / "unreachable_host.tn"] = b"unsupported builtin or host import"

    def reject(options):
        _, out, err = invoke(work, cmd + options, 1)
        assert all(p.read_bytes() == original for p, original in saved.items()), options
        return out + err

    if modes != ["baseline"]:
        # Keep the last successful input for option validation.
        invalid = [["--ir-opt=" + v] for v in ("", "bogus", "fold,fold", "all,gvn", "none,copy", "copy,")]
        invalid.append(["--ir-opt=fold", "--ir-opt=copy"])
        for options in invalid:
            assert b"ir-opt" in reject(options).lower(), options

    diagnostics = {}
    for source, expected in diagnostic_tests.items():
        name = source.stem
        (work / "input.tn").write_bytes(source.read_bytes())
        for mode in modes:
            log = reject(flags(mode))
            assert expected in log, (name, mode, log)
            assert log == diagnostics.setdefault(name, log), (name, mode, log, diagnostics[name])
    return {name: log.decode("utf-8", "replace") for name, log in diagnostics.items()}


def benchmarks(work, cmd, path, modes, trials):
    """Interleave modes, discard a warm-up, and time TEZX entry through exit."""
    (work / "launch.bin").write_bytes(n2.launch_record())
    n2.assemble(work, n3.HERE / "time.S", "timer")
    rng = Random(SEED)
    data = {}
    for name, expected in (*n3.workloads(), ("moves", 999999 * 1000000)):
        source = (HERE if name == "moves" else n3.HERE) / (name + ".tn")
        (work / "input.tn").write_bytes(source.read_bytes())
        selected = list(modes)
        if name == "moves" and "copy" in modes:
            selected.extend(["fold,dce", "fold,copy,dce"])
        data[name] = {mode: dict(compile_ns=[], run_ns=[]) for mode in selected}
        for trial in range(trials + 1):
            for mode in rng.sample(selected, len(selected)):
                row = data[name][mode]
                path.unlink(missing_ok=True)
                compile_ns, _, _ = invoke(work, cmd + flags(mode))
                image = path.read_bytes()
                digest = sha256(image).hexdigest()
                assert row.setdefault("sha256", digest) == digest, (name, mode, trial)
                row["bytes"] = len(image)
                row["rx_bytes"] = n2.inspect(image)["segments"][0][1]
                n2.link_fixture(work, image, n2.BASES[0], ["timer.o"], {})
                run_ns, value = struct.unpack("<qq", n2.run([*n2.runner(), "./probe"], work))
                assert run_ns > 0 and value == expected, (name, mode, trial, value, expected)
                if trial:
                    row["compile_ns"].append(compile_ns)
                    row["run_ns"].append(run_ns)
        if "fold,copy,dce" in selected:
            before = data[name]["fold,dce"]["rx_bytes"]
            after = data[name]["fold,copy,dce"]["rx_bytes"]
            assert after < before, ("Copy propagation failed to remove moves", before, after)
        for row in data[name].values():
            for field in ("compile_ns", "run_ns"):
                row["median_" + field] = median(row[field])
            row["ratio_to_scalar"] = {
                field: round(row[field] / data[name][modes[0]][field], 4)
                for field in ("bytes", "rx_bytes", "median_compile_ns", "median_run_ns")
            }
        print(f"PASS {name} benchmark, {trials} trials per mode", flush=True)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="New output directory")
    parser.add_argument("--vm", type=Path, default=OS / "build/tezx-n10/sdk/bin/sdk.iso")
    parser.add_argument("--target", action="append", choices=TARGETS)
    parser.add_argument("--trials", type=int, default=3, help="Measured TEZX trials, 0 skips timing")
    select = parser.add_mutually_exclusive_group()
    select.add_argument("--baseline", action="store_true", help="Use a pre-T1 compiler with no IR flags")
    select.add_argument("--mode", choices=(*PASSES, "all"), action="append", help="Compare only these modes with none")
    args = parser.parse_args()
    if not __debug__ or args.trials < 0:
        parser.error("Assertions must be enabled and --trials must be nonnegative")
    cc = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_PACKAGE_CACHE=str(out / "cache"))
    targets = tuple(dict.fromkeys(args.target or TARGETS))
    modes = ["baseline"] if args.baseline else ["none", *dict.fromkeys(args.mode or (*PASSES, "all"))]
    report = dict(seed=SEED, compiler=sha256(cc.read_bytes()).hexdigest(), modes=modes,
                  host=[platform.system(), platform.machine()], trials=args.trials, warmups=1,
                  targets={}, passed=False)
    try:
        if n2.TARGET in targets or "linux" in targets:
            qemu = n2.runner() or ["qemu-x86_64"]
            report["qemu"] = n2.run([*qemu, "--version"], out).decode().splitlines()[0]
        for target in targets:
            work = out / target
            work.mkdir()
            (work / "seed.tn").write_bytes((HERE / "seed.tn").read_bytes())
            rows = report["targets"][target] = {}
            options = ["--target", target, "--verify", "--repro"]
            cases = list(programs())
            if target == n2.TARGET:
                options += ["--tezdbg", "result.tezdbg"]
                report["vm"] = sha256(args.vm.read_bytes()).hexdigest()
                # The alternate app_main(launch) entry reads the launch record
                # and checks that global initialization ran exactly once.
                for example in ("initializers", "signed", "args32"):
                    cases.append(next(case for case in n2.fixtures() if case[0] == example))
                cases.append(("narrow", (HERE / "narrow.tn").read_text(), 42, b""))
                cases.append(("worker", (HERE / "worker.tn").read_text(), 42, b""))
            for name, source, status, output in cases:
                (work / "input.tn").write_bytes(source.encode())
                row = rows[name] = dict(exit=status, stdout_sha256=sha256(output).hexdigest(),
                                        input_sha256=sha256(source.encode()).hexdigest(), modes={})
                for mode in modes:
                    # Windows may briefly lock the PE image after process exit.
                    path = work / (name + "-" + mode + TARGETS[target])
                    cmd = [cc, "buildexe", "input.tn", path.name, *options]
                    row["modes"][mode] = check_program(work, cmd, target, path, mode, name, status, output, args.vm)
                print(f"PASS {target} {name} ({len(modes)} modes)", flush=True)
            rows["errors"] = check_errors(work, cmd, path, modes)
            if target == n2.TARGET and args.trials:
                path = work / "bench.tezx"
                cmd = [cc, "buildexe", "input.tn", path.name, *options]
                report["benchmarks"] = benchmarks(work, cmd, path, modes, args.trials)
        assert report["compiler"] == sha256(cc.read_bytes()).hexdigest(), "Compiler changed during run"
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
