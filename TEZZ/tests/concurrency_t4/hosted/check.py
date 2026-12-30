"""Hosted T4 checks. Each execution owns a fresh process and scheduler."""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1]
ROOT = TESTS.parents[1]
SEEDS = (7, 20261221, 2147483646)
VM_CASES = {"atomic_edges", "admission", "blocked", "gui", "interleave", "resume"}
RUNTIMES = {"x86_64": "tnrt.dll", "arm64": "tnrt.dll", "linux": "libtnrt-native.so"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def fixtures():
    yield from sorted(HERE.glob("*.tn"))
    yield ROOT / "TEZZ/examples/dx/selection_history.tn"
    yield ROOT / "TEZZ/examples/dx/isolated_tile.tn"
    yield ROOT / "TEZZ/examples/dx/kit_panel.tn"
    yield ROOT / "TEZZ/examples/dx/reactive_panel.tn"
    yield ROOT / "TEZZ/examples/dx/glass_scene.tn"
    yield ROOT / "TEZZ/examples/dx/component_gallery.tn"
    for name in ("actor_handler", "actor_mailbox", "compiler_typed_await",
                 "typed_task_futures", "cancel_shutdown", "reactor_suspend"):
        yield TESTS / "regression/async" / (name + ".tn")
    yield TESTS / "regression/oop/scoped_async_cleanup.tn"
    yield TESTS / "conformance/native/async_contention.tn"
    for name in ("async_capture", "callback_capture", "offload_capture", "suspend_argument"):
        yield TESTS / "core_t3/ownership" / (name + ".tn")


@contextmanager
def inherited_cpus(count):
    """Constrain only this runner while spawning a child that inherits its mask."""
    if not count:
        yield
        return
    if os.name == "nt":
        process = ctypes.c_void_p(-1)
        old, total = ctypes.c_size_t(), ctypes.c_size_t()
        system = ctypes.windll.kernel32
        if not system.GetProcessAffinityMask(process, ctypes.byref(old), ctypes.byref(total)):
            raise ctypes.WinError()
        allowed = [i for i in range(old.value.bit_length()) if old.value & (1 << i)]
        assert len(allowed) >= count, "insufficient logical CPUs"
        mask = ctypes.c_size_t(sum(1 << i for i in allowed[:count]))
        if not system.SetProcessAffinityMask(process, mask):
            raise ctypes.WinError()
        try:
            yield
        finally:
            if not system.SetProcessAffinityMask(process, old):
                raise ctypes.WinError()
    else:
        allowed = os.sched_getaffinity(0)
        assert len(allowed) >= count, "insufficient logical CPUs"
        os.sched_setaffinity(0, sorted(allowed)[:count])
        try:
            yield
        finally:
            os.sched_setaffinity(0, allowed)


def run(command, work, env, row, timeout=20):
    start = time.perf_counter_ns()
    wsl = command[0] == "wsl.exe"
    with inherited_cpus(None if wsl else row.get("logical_cpus")):
        child = subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with child:
        try:
            out, err = child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise
        row.update(exit=child.returncode, elapsed_ns=time.perf_counter_ns() - start)
        if wsl:
            err, marker, rss = err.rpartition(b"T4_QEMU_RSS_KIB=")
            assert marker, (child.returncode, rss[:500])
            row["qemu_peak_rss_bytes"] = int(rss.strip()) * 1024
        elif os.name == "nt":
            # PROCESS_MEMORY_COUNTERS has two DWORDs followed by eight SIZE_Ts.
            counters = (ctypes.c_size_t * 9)()
            counters[0] = ctypes.sizeof(counters)
            if not ctypes.windll.psapi.GetProcessMemoryInfo(
                    ctypes.c_void_p(int(child._handle)), ctypes.byref(counters), counters[0]):
                raise ctypes.WinError()
            row["peak_working_set_bytes"] = counters[1]
    return child.returncode, out.decode("utf8", "replace"), err.decode("utf8", "replace")


def scenarios(name, shutdown_repeats):
    for workers in (1, 2, 4):
        for seed in SEEDS if name == "interleave" else (None,):
            limit = {"interleave": 16, "admission": workers + 8, "blocked": 3}.get(name, 4096)
            yield workers, limit, seed
    if name in ("admission", "group_parallel"):
        yield 0, 8, None
    if name == "admission":
        for _ in range(shutdown_repeats - 1):
            yield 4, 12, None


def execute(args, name, mode, binary, env, row):
    workers, limit, seed = row["workers"], row["limit"], row["seed"]
    settings = dict(TN_ASYNC_THREADS=str(workers or 1), TN_ASYNC_MAX_TASKS=str(limit),
                    TN_ASYNC_DISABLE=str(int(not workers)), TN_BLOCKING_THREADS="1")
    parameters = [] if seed is None else [str(seed)]
    if args.pin_cpus:
        row["logical_cpus"] = workers or 1
    if mode in ("ir", "bc"):
        cmd = [args.tezzc, "run", name + ".tn", "--" + mode]
        if parameters:
            cmd += ["--", *parameters]
    elif args.target == "linux" and os.name == "nt":
        cmd = ["wsl.exe", "--exec", "timeout", "20", "/usr/bin/time", "-q", "-f", "T4_QEMU_RSS_KIB=%M"]
        if args.pin_cpus:
            cmd += ["taskset", "-c", f"0-{row['logical_cpus'] - 1}"]
        cmd += ["qemu-x86_64", "-L", "/usr/x86_64-linux-gnu", "-E", "LD_LIBRARY_PATH=."]
        for key, value in settings.items():
            cmd += ["-E", f"{key}={value}"]
        cmd += ["./" + binary.name, *parameters]
    else:
        cmd = [binary, *parameters]
    code, out, err = run(cmd, args.out, dict(env, **settings), row, 30)
    row["stdout"] = out.splitlines()
    assert code == (73 if name == "worker_exit" else 0) and not err, (code, out, err[:500])
    if name == "admission":
        assert row["stdout"] == ([str(workers), "8"] if workers else ["0"]), out
    elif name == "interleave":
        n, count, last_id, depth, gap, hold = map(int, row["stdout"])
        assert (n, count, last_id) == (workers, 256, 256), out
        assert 0 <= depth <= limit and gap >= 0 and hold >= 0, out
        row.update(joined=count, last_task_id=last_id, max_sampled_pending=depth,
                   max_dispatch_ns=gap, max_lock_hold_ns=hold)
    else:
        assert not out, out[:500]


def check(args, env, source, report):
    name = source.stem
    local = shutil.copyfile(source, args.out / source.name)
    diagnostic = source.with_suffix(".diag.txt")
    rejection = diagnostic.read_text().strip() if diagnostic.is_file() else None
    report["sources"][name] = digest(local)
    modes = ["default", "all"]
    if name in VM_CASES and not args.native_only:
        modes += ["bc", "ir"]
    for mode in modes:
        suffix = ".bin" if args.target == "linux" else ".exe"
        binary = args.out / (name + "-" + mode + suffix)
        if mode in ("default", "all"):
            flags = [] if mode == "default" else ["--ir-opt=all"]
            cmd = [args.tezzc, "buildexe", local.name, binary.name,
                   "--target", args.target, "--verify", "--repro", *flags]
            build = dict(program=name, mode=mode, flags=flags)
            report["builds"].append(build)
            code, out, err = run(cmd, args.out, env, build, 60)
            if rejection:
                assert code == 1 and rejection in out + err and not binary.exists(), (name, out, err)
                build.update(rejected=True, diagnostic=out + err)
                continue
            assert code == 0 and binary.is_file(), (name, mode, code, out, err)
            build.update(sha256=digest(binary), bytes=binary.stat().st_size)
        for workers, limit, seed in scenarios(name, args.shutdown_repeats):
            row = dict(program=name, mode=mode, workers=workers, limit=limit, seed=seed)
            report["runs"].append(row)
            try:
                execute(args, name, mode, binary, env, row)
            except (AssertionError, ValueError, OSError, subprocess.TimeoutExpired) as error:
                row["failure"] = repr(error)
                print("FAIL", row, flush=True)
    print("Checked", name, flush=True)


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep checks enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="fresh output directory")
    parser.add_argument("--runtime-dir", type=Path)
    parser.add_argument("--native-only", action="store_true", help="omit the compiler's host VMs")
    parser.add_argument("--pin-cpus", action="store_true", help="restrict test processes to 1, 2 or 4 logical CPUs")
    parser.add_argument("--shutdown-repeats", type=int, default=1,
                        help="repeat four-worker saturation and shutdown in fresh processes")
    parser.add_argument("--target", choices=RUNTIMES, default="x86_64" if os.name == "nt" else "linux")
    parser.add_argument("--case", choices=[p.stem for p in fixtures()], action="append")
    args = parser.parse_args()
    if args.shutdown_repeats < 1:
        parser.error("--shutdown-repeats must be positive")
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out = args.out.resolve()
    runtime = RUNTIMES[args.target]
    folder = args.runtime_dir or args.tezzc.parent / "bin"
    if not args.runtime_dir and not (folder / runtime).is_file():
        folder = args.tezzc.parent
    args.out.mkdir(parents=True)
    sdk = args.out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    lib = shutil.copyfile(folder / runtime, sdk / "bin" / runtime)
    shutil.copytree(TESTS / "regression/oop/support/lib", args.out / "support/lib")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_PACKAGE_CACHE=str(args.out / "cache"), LD_LIBRARY_PATH=str(args.out))
    report = dict(compiler=digest(args.tezzc), runtime=digest(lib), host=platform.platform(),
                  atomic_module=digest(sdk / "lib/core/atomic.tn"), pinned=args.pin_cpus,
                  group_module=digest(sdk / "lib/core/task_group.tn"),
                  target=args.target, sources={}, builds=[], runs=[], passed=False)
    try:
        for source in fixtures():
            if not args.case or source.stem in args.case:
                check(args, env, source, report)
        assert report["compiler"] == digest(args.tezzc), "compiler changed during verification"
        if report["runs"]:
            assert report["runtime"] == digest(args.out / runtime), "deployed runtime differs"
        failures = sum("failure" in r for r in report["runs"])
        rejected = sum(bool(b.get("rejected")) for b in report["builds"])
        report.update(passed=not failures, failures=failures, rejections=rejected)
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"{args.target} {len(report['runs'])} executions, {rejected} expected rejections, {failures} failures")
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
