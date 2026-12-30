"""Run matched 64-bit Linux benchmarks with native compilers and independent checksums."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
from time import perf_counter_ns


HERE = Path(__file__).resolve().parent
WORKLOADS = {n: HERE/n for n in ("arithmetic", "allocation", "copies", "callbacks")}
WORKLOADS["layout"] = HERE.parent/"gui/row_layout/layout"
SUSTAINED = {"reuse": HERE/"reuse"}
ARCH = {"aarch64": (183, "linux-arm64"), "x86_64": (62, "linux")}
MOD = 2**30


def reference(name):
    # The oracle is independent of both compilers. Use Python arbitrary-precision integers.
    value = 1
    if name == "layout":
        for frame in range(20_000):
            first = frame * 137 % (1_000_000 - 32 + 1)
            for row in range(32):
                key = (17 + 31 * (first + row)) % (2**20)
                value = (value * 33 + key + row * 24 - frame % 24) % MOD
    elif name == "allocation":
        for base in range(4095, -1, -1):
            for item in range(16):
                value = (3 * value + base * 11 + item) % MOD
    elif name == "reuse":
        for generation in range(256):
            for j in range(257):
                slot = (61 * j + generation) % 257
                size = 2 + (59 * generation + 787 * slot) % 3500
                value = (33 * value + size + 11 * (slot % 113) + generation % 113) % MOD
    elif name == "arithmetic":
        value = 17
        for i in range(4_000_000):
            value = ((value * 33) ^ (i * 31 + 7)) % MOD
    elif name == "callbacks":
        for i in range(8192 * 256):
            group, row = divmod(i, 256)
            value = ((value * 17 + group * 3 + 5) ^ row) % MOD
    elif name == "copies":
        source = list(range(0, 512 * 19, 19))
        for block in range(4096):
            source[block * 7 % 512] = value
            for item in source:
                value = (13 * value + item) % MOD
    else:
        raise ValueError(name)
    return str(value)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def native(path):
    with path.open("rb") as file:
        elf = file.read(64)
    if (elf[:6] != b"\x7fELF\x02\x01" or
            int.from_bytes(elf[18:20], "little") != ARCH[platform.machine()][0]):
        raise ValueError(f"expected native 64-bit Linux executable {path}")


def executable_info(path):
    with path.open("rb") as file:
        header = file.read(64)
        file.seek(struct.unpack_from("<Q", header, 32)[0])
        step, count = struct.unpack_from("<HH", header, 54)
        total = 0
        interpreter = False
        for _ in range(count):
            segment = file.read(step)
            kind, flags = struct.unpack_from("<II", segment)
            interpreter |= kind == 3  # PT_INTERP
            if kind == 1 and flags & 1:
                total += struct.unpack_from("<Q", segment, 32)[0]
        if not total:
            raise ValueError(f"no executable segments in {path}")
        return {"executable_segment_bytes": total, "dynamic_loader": interpreter}


def memory(exe, expected):
    # A child launched directly from Python may inherit the interpreter's high-water
    # mark. Use separate GNU time launches for application RSS comparisons.
    with tempfile.TemporaryDirectory(dir=exe.parent) as temp:
        record = Path(temp) / "rss"
        measured(["/usr/bin/time", "-f", "%M", "-o", record, exe], expected)
        return int(record.read_text().strip())


def summary(values):
    def percentile(p):
        return sorted(values)[math.ceil(p * len(values)) - 1]
    return dict(median=statistics.median(values), p95=percentile(.95), p99=percentile(.99),
                maximum=max(values))


def paired(entries):
    # Compare same-round launches. Preserve the raw paired measurements.
    swift = entries["swift"]["runs"]
    tezz = entries["tezz"]["runs"]
    ratios = [t["ns"] / s["ns"] for t, s in zip(tezz, swift, strict=True)]
    return dict(tezz_over_swift=summary(ratios),
                tezz_lower_ns=sum(r < 1 for r in ratios),
                swift_lower_ns=sum(r > 1 for r in ratios),
                ties=sum(r == 1 for r in ratios))


def measured(cmd, expected=None):
    # Wait for just this process. Keep compiler stderr separate from program stdout.
    def expired(signum, frame):
        raise TimeoutError(str(cmd))

    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        actions = [(os.POSIX_SPAWN_DUP2, stdout.fileno(), 1),
                   (os.POSIX_SPAWN_DUP2, stderr.fileno(), 2)]
        old = signal.signal(signal.SIGALRM, expired)
        try:
            signal.alarm(120 if expected is None else 15)
            start = perf_counter_ns()
            pid = os.posix_spawn(str(cmd[0]), list(map(str, cmd)), os.environ,
                                 file_actions=actions, setpgroup=0)
            try:
                _, status, usage = os.wait4(pid, 0)
            except BaseException:
                os.killpg(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
                raise
            elapsed = perf_counter_ns() - start
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
        stdout.seek(0)
        stderr.seek(0)
        output, error = stdout.read(8192), stderr.read(8192)
        if status != 0 or (expected is not None and (error or output != (expected + "\n").encode())):
            raise RuntimeError(f"{cmd}: wait={status}, expected={expected}, output={output!r}, stderr={error!r}")
        return dict(ns=elapsed, user_us=round(usage.ru_utime*1e6),
                    system_us=round(usage.ru_stime*1e6), peak_rss_kib=usage.ru_maxrss)


def execute(options):
    if sys.platform != "linux" or platform.machine() not in ARCH:
        raise SystemExit("use Linux x86-64 or aarch64 with native TEZZC and Swift compilers")
    if options.trials < 3 or options.builds < 3:
        raise SystemExit("at least three builds and three measured runs are required")
    workloads = dict(WORKLOADS)
    if options.sustained or options.only in SUSTAINED:
        workloads.update(SUSTAINED)
    if options.cpu is not None:
        if options.cpu not in os.sched_getaffinity(0):
            raise SystemExit("requested CPU is outside the available affinity set")
        os.sched_setaffinity(0, {options.cpu})
    compilers = {"tezz": options.tezzc.absolute(), "swift": options.swiftc.absolute()}
    if options.previous:
        compilers["previous"] = options.previous.absolute()
    for compiler in compilers.values():
        native(compiler)
    root = options.out.resolve()
    root.mkdir(parents=True)
    os.chdir(root)
    os.environ["TEZZ_BUILD_CACHE"] = "0"
    flags = {"tezz": ["--target", ARCH[platform.machine()][1], "--repro", "--verify", "--ir-opt=all"],
             "swift": ["-O", "-module-cache-path", "modules"]}
    if options.linker:
        flags["swift"].append("-use-ld=" + options.linker)
    if options.baseline:
        flags["scalar"] = flags["tezz"][:-1] + ["--ir-opt=none"]
    if options.previous:
        flags["previous"] = list(flags["tezz"])
    try:
        distribution = platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        distribution = None
    report = dict(machine=platform.machine(), system=platform.release(),
                  started_utc=datetime.now(timezone.utc).isoformat(),
                  distribution=distribution,
                  cpu_affinity=sorted(os.sched_getaffinity(0)),
                  python=platform.python_version(), driver_sha256=digest(Path(__file__).resolve()),
                  trials=options.trials, builds=options.builds,
                  boundary="wall time for posix_spawn to wait4, including startup, output and exit",
                  rss="app_peak_kib is GNU time %M on separate launches. wait4 includes launcher overhead",
                  switches=flags, compilers={}, cases={}, complete=False)
    try:
        for key, exe in compilers.items():
            version = subprocess.check_output([exe, "--version"], text=True, timeout=30)
            report["compilers"][key] = dict(sha256=digest(exe), version=version.strip())
        frontend = compilers["swift"].with_name("swift-frontend")
        if frontend.is_file():
            report["compilers"]["swift"]["frontend_sha256"] = digest(frontend)
        if not options.only or options.only == "copies":
            for key, switches in flags.items():
                if key == "swift":
                    continue
                cc = compilers["tezz" if key == "scalar" else key]
                bounds = root / ("bounds-" + key)
                measured([cc, "buildexe", HERE/"memcpy_bounds.tn", bounds, *switches])
                native(bounds)
                measured([bounds], "6784")
                report.setdefault("copy_checks", {})[key] = 6784
        for name, prefix in workloads.items():
            if options.only and name != options.only:
                continue
            expected = reference(name)
            entries = {}
            report["cases"][name] = dict(expected=expected, variants=entries)
            commands = {}
            for key, switches in flags.items():
                swift = key == "swift"
                source = prefix.with_suffix(".swift" if swift else ".tn")
                local = Path(source.name)
                local.write_bytes(source.read_bytes())
                binary = root / f"{name}-{key}"
                if swift:
                    commands[key] = [compilers["swift"], *switches, local, "-o", binary]
                else:
                    cc = compilers["tezz" if key == "scalar" else key]
                    commands[key] = [cc, "buildexe", local, binary, *switches]
                entries[key] = dict(source_sha256=digest(local), builds=[], runs=[])
            order = list(commands)
            for trial in range(options.builds):
                for key in order:
                    entries[key]["builds"].append(measured(commands[key]))
                order.reverse()
            for key, entry in entries.items():
                exe = root / f"{name}-{key}"
                native(exe)
                entry.update(binary_sha256=digest(exe), bytes=exe.stat().st_size)
                entry.update(executable_info(exe))
                if name == "reuse" and key != "swift" and platform.machine() == "aarch64" and entry["dynamic_loader"]:
                    raise ValueError("ARM64 reuse workload must exercise the standalone allocator")
            report["cases"][name]["first_launch_order"] = order.copy()
            for trial in range(options.trials + 1):
                for key in order:
                    result = measured([root / f"{name}-{key}"], expected)
                    if trial:
                        entries[key]["runs"].append(result)
                    else:
                        entries[key]["first_launch"] = result
                order = order[1:] + order[:1]
            for key, entry in entries.items():
                exe = root / f"{name}-{key}"
                entry["app_peak_kib"] = [memory(exe, expected) for _ in range(3)]
                if digest(exe) != entry["binary_sha256"]:
                    raise ValueError("executable changed during measurement")
                for series in ("builds", "runs"):
                    for metric in ("ns", "peak_rss_kib"):
                        entry[series+"_"+metric] = summary([r[metric] for r in entry[series]])
                print(name, key, expected, entry["runs_ns"]["median"], "ns", flush=True)
            report["cases"][name]["paired"] = paired(entries)
        for key, exe in compilers.items():
            if report["compilers"][key]["sha256"] != digest(exe):
                raise ValueError("compiler changed during measurement")
        if "frontend_sha256" in report["compilers"]["swift"]:
            if report["compilers"]["swift"]["frontend_sha256"] != digest(frontend):
                raise ValueError("Swift frontend changed during measurement")
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        report["complete"] = True
    finally:
        (root/"report.json").write_text(json.dumps(report, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--swiftc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true", help="also run TEZZC without shared IR passes")
    parser.add_argument("--previous", type=Path, help="include a previous TEZZC with the same IR passes")
    parser.add_argument("--only", choices=list(WORKLOADS | SUSTAINED), help="run a single matched kernel")
    parser.add_argument("--sustained", action="store_true", help="also run the allocator reuse workload")
    parser.add_argument("--cpu", type=int, help="pin the compiler, runner and children to one Linux CPU")
    parser.add_argument("--linker", choices=["bfd", "gold", "lld"])
    parser.add_argument("--trials", type=int, default=21)
    parser.add_argument("--builds", type=int, default=3)
    execute(parser.parse_args())
