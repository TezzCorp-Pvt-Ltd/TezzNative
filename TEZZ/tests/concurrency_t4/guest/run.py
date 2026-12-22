"""Build trusted T4 programs and run each in its own disposable SDK VM."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OS = ROOT / "TEZZ-OS"
sys.path[:0] = [str(OS / "tools"), str(OS / "scratch")]
from tezsdk import guest, image, project
from test_tezx_n4 import check_log

CASES = ("atomics", "lifecycle", "unavailable", "owners", "requests", "shutdown", "fault", "interleave")
MODES = {"default": [], "combined": ["--ir-opt=all", "--tezx-opt=all"]}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build(args, work, case, mode, seed):
    work.mkdir(parents=True)
    shutil.copytree(OS / "sdk/v1/os", work / "os")
    shutil.copyfile(HERE / f"{case}.tn", work / "main.tn")
    if seed is not None:
        (work / "schedule.tn").write_bytes(f"fn seed() -> int: ret {seed}\n".encode())
    subprocess.run([args.tezzc, "buildexe", "main.tn", "app.tezx", "--target", "tezzos-x86_64",
                    "--verify", "--repro", "--tezdbg", "app.tezdbg", *MODES[mode]],
                   check=True, cwd=work, timeout=30)
    return image.inspect_image((work / "app.tezx").read_bytes())


def boot(args, work, cpus):
    # guest.run fixes -smp at 1 and stops before SMP initialization. Keep its
    # SDK launch protocol and continue through the kernel's N4/N5 checks.
    log = work / f"guest-{cpus}.log"
    command = [args.qemu, "-machine", "q35", "-accel", "tcg", "-cpu", "max", "-smp", str(cpus),
               "-m", "512M", "-nic", "none", "-display", "none", "-vga", "std",
               "-cdrom", args.guest, "-boot", "d", "-no-reboot", "-monitor", "none",
               "-serial", "file:" + log.name, "-fw_cfg", "name=opt/tezzos-sdk,file=app.tezx"]
    with subprocess.Popen(command, cwd=work, stdin=subprocess.DEVNULL) as vm:
        try:
            deadline = monotonic() + 90
            while monotonic() < deadline:
                raw = log.read_bytes() if log.exists() else b""
                if b"[N6] REJECTED" in raw or len(raw) > 1024 * 1024:
                    raise ValueError(f"Invalid SDK launch or cleanup failure, see {log}")
                if b"[Desktop] First frame" in raw:
                    break
                if vm.poll() is not None:
                    raise ValueError(f"VM exited early, see {log}")
                sleep(0.05)
            else:
                raise TimeoutError(f"VM boot timed out, see {log}")
        finally:
            if vm.poll() is None:
                vm.kill()

    check_log(raw.decode("utf-8", errors="replace"), cpus, nx=True)
    matches = list(guest._RESULT.finditer(raw))
    if len(matches) != 1 or matches[0].end() > raw.index(b"[SMP] online="):
        raise ValueError(f"Expected one SDK app result before SMP startup, see {log}")
    return matches[0].groups()


def verify(work, case, info, fields):
    identifier, reason, value, rva, stream = (s.decode("ascii") for s in fields)
    assert identifier == info["build_id"], (identifier, info["build_id"])
    result = (guest._REASONS[int(reason)], int.from_bytes(bytes.fromhex(value), "little", signed=True))
    output = bytes.fromhex(stream)
    row = dict(reason=result[0], value=result[1], output_bytes=len(output))
    if case == "fault":
        assert result == ("fault", 0) and not output, row
        location = project.resolve(project.source_map(info, work / "app.tezdbg"), int(rva))
        assert location and (location["file"], location["function"]) == ("main.tn", "worker"), location
        line = (work / "main.tn").read_text().splitlines()[location["line"] - 1]
        assert "42 / divisor" in line, location
        row.update(fault_rva=int(rva), location=location)
        return row

    assert result == ("exit", 42) and int(rva) == -1, (case, row, rva)
    if case == "interleave":
        assert len(output) == 24, output
        for i in range(8):
            pair = bytes((65 + i, 97 + i))
            assert output[i*3:i*3+3] in (pair + b".", pair[::-1] + b"."), output
        row["trace"] = output.decode("ascii")
    elif case == "requests":
        assert output == b"ABC" + b"A" * 4093, (len(output), output[:32])
        row["stdout_sha256"] = sha256(output).hexdigest()
    else:
        assert not output, output[:64]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--guest", type=Path, required=True, help="trusted SDK VM ISO")
    parser.add_argument("--out", type=Path, required=True, help="fresh results directory")
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--cpus", type=int, action="append", choices=(1, 2, 4))
    parser.add_argument("--seed", type=int, action="append", help="interleave seed, repeatable")
    args = parser.parse_args()
    args.qemu = shutil.which("qemu-system-x86_64")
    if not args.qemu or not __debug__:
        parser.error("Use Python without -O and put qemu-system-x86_64 on PATH")
    seeds = list(dict.fromkeys(args.seed or [1729, 65537]))
    if not all(0 < seed < 2147483647 for seed in seeds):
        parser.error("Use seeds from 1 through 2147483646")
    args.tezzc = args.tezzc.resolve(strict=True)
    args.guest = args.guest.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(args.out / "cache"),
                      TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT))
    sizes = list(dict.fromkeys(args.cpus or [1, 2, 4]))
    report = dict(compiler_sha256=digest(args.tezzc), guest_iso_sha256=digest(args.guest),
                  qemu=subprocess.check_output([args.qemu, "--version"], text=True).splitlines()[0],
                  vm_cpus=sizes, app_cpus=1, max_children=1, launches=0, builds={}, passed=False)
    try:
        for case in dict.fromkeys(args.case or CASES):
            for seed in seeds if case == "interleave" else [None]:
                name = case if seed is None else f"{case}-{seed}"
                for mode in MODES:
                    work = args.out / name / mode
                    info = build(args, work, case, mode, seed)
                    runs = {}
                    report["builds"][f"{name}/{mode}"] = dict(sha256=info["sha256"], runs=runs)
                    for cpus in sizes:
                        fields = boot(args, work, cpus)
                        runs[cpus] = verify(work, case, info, fields)
                        report["launches"] += 1
                        print("PASS", name, mode, f"{cpus} vCPU", runs[cpus].get("trace", ""), flush=True)
        assert digest(args.tezzc) == report["compiler_sha256"], "Compiler changed"
        assert digest(args.guest) == report["guest_iso_sha256"], "SDK image changed"
        report["passed"] = True
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"T4 guest passed {report['launches']} launches (app on boot CPU only)")


if __name__ == "__main__":
    main()
