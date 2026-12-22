"""Build and run the two T8 firmware probes in their dedicated QEMU profiles."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from hardware.profiles import PROFILES, RUNTIME


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, work, env=None):
    result = subprocess.run(command, cwd=work, env=env, timeout=90,
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{command}: {result.stdout} {result.stderr}")
    return result.stdout


def firmware(target, work, compiler):
    work.mkdir()
    pc = target == "pc-x86_64"
    profile = PROFILES[target]
    triple = "x86_64-linux-gnu" if pc else "aarch64-linux-gnu"
    cc = triple + "-gcc"
    elf = work / "firmware.elf"
    image = work / ("pc.elf" if pc else "kernel8.img")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work/"cache"))
    shutil.copyfile(HERE / "firmware.tn", work / "firmware.tn")
    run([compiler, "buildir", "firmware.tn", "firmware.c",
         "--target", target, "--freestanding"], work, env)

    # Use the repository's unmodified HAL, IRQ entry, linker and startup.
    # Both the generated object and C reference use freestanding flags.
    sources = [work / "firmware.c", HERE / "probe.c", *profile["sources"]]
    if pc:
        sources.insert(1, HERE / "qemu_pc.S")
    files = [*sources, profile["linker"], RUNTIME / "common/hardware.h"]
    for path in files[1:]:
        dest = work / path.parent.name / path.name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(path, dest)

    flags = ["-std=gnu11", "-Os", "-ffreestanding", "-fno-builtin", "-fno-stack-protector",
             "-fno-pie", "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
             "-ffunction-sections", "-fdata-sections", "-fno-tree-vectorize", *profile["flags"]]
    # The Pi profile keeps the MMU off. Eight-byte aligned descriptors
    # cannot satisfy an implicit 16-byte vector load for an inlined memcpy.
    if not pc and "-mstrict-align" not in profile["flags"]:
        raise RuntimeError("raspi3b requires -mstrict-align while the MMU is off")
    commands = [[cc, "--version"]]
    objects = []
    for i, source in enumerate(sources):
        name = f"part{i}.o"
        src = f"{source.parent.name}/{source.name}" if i else "firmware.c"
        rename = [] if i else ["-Dmain=tn_main"]
        commands.append([cc, *flags, *rename, "-c", src, "-o", name])
        objects.append(name)
    link = profile["linker"]
    entry = ["-Wl,-e,t8_entry"] if pc else []
    commands.append([cc, *profile["link"], "-Wl,--gc-sections", "-nostdlib", "-no-pie",
                     "-Wl,--build-id=none", f"-Wl,-T,{link.parent.name}/{link.name}",
                     *entry, *objects, "-lgcc", "-o", elf.name])
    fmt = "elf32-i386" if pc else "binary"
    commands.append([triple + "-objcopy", "-O", fmt, elf.name, image.name])
    commands.append([triple + "-objdump", "-d", elf.name])

    # Fixed command names and arguments, no shell interpolation of paths.
    prefix = ["wsl.exe", "--exec"] if sys.platform == "win32" else []
    output = [run([*prefix, *cmd], work) for cmd in commands]
    dump = output[-1]
    (work / "instructions.txt").write_text(dump, encoding="utf-8")
    instructions = (["paddusb", "iretq", "cmpxchg", "mfence", "tn_hw_x86_timer_entry"] if pc else
                    ["uqadd", "dsb", "dmb", "ldar"])
    for instruction in instructions:
        if instruction not in dump:
            raise RuntimeError(f"expected {instruction} in {target} disassembly")

    machine = list(profile["qemu"])
    if pc:
        machine[machine.index("-cdrom")] = "-kernel"
    args = [profile["emulator"], *(arg.format(image=image.name) for arg in machine),
            "-display", "none", "-monitor", "none", "-serial", "stdio", "-no-reboot"]
    start = time.monotonic()
    serial = work / "serial.log"
    complete = False
    with serial.open("wb") as uart, (work/"qemu.log").open("wb") as errors:
        with subprocess.Popen(args, cwd=work, stdin=subprocess.DEVNULL,
                              stdout=uart, stderr=errors) as proc:
            try:
                while time.monotonic()-start < 15:
                    lines = serial.read_bytes()
                    if b"TEZZ_HW_EXIT=" in lines and lines.endswith(b"\n"):
                        complete = True
                        if pc:
                            proc.wait(timeout=3)
                        break
                    if proc.poll() is not None:
                        # A fast test device can finish between the read and poll.
                        lines = serial.read_bytes()
                        complete = b"TEZZ_HW_EXIT=" in lines and lines.endswith(b"\n")
                        break
                    if len(lines) > 8192:
                        break
                    time.sleep(.02)
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    seconds = round(time.monotonic()-start, 3)
    lines = serial.read_text(encoding="ascii").splitlines()
    expected = ["T8_LAYOUT_SIMD_OK"]
    expected.extend(["T8_PIT_DELIVERED"] if pc else ["T8_MMIO_OK", "T8_IRQ_MASK_ONLY"])
    expected.append("TEZZ_HW_EXIT=0")
    if not complete or (pc and proc.returncode != 33) or lines != expected:
        raise RuntimeError(f"{target} exit {proc.returncode}, serial {lines}, see {work/'qemu.log'}")
    return dict(seconds=seconds, serial=lines, instructions=instructions, image=digest(image),
                elf=digest(elf), build=commands, toolchain=output[0].splitlines()[0],
                emulator=args, sources={f"{p.parent.name}/{p.name}": digest(p) for p in files})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    compiler = args.tezzc.resolve(strict=True)
    out.mkdir(parents=True)
    report = dict(passed=False, compiler=digest(compiler), fixture=digest(HERE/"firmware.tn"),
                  dma=digest(ROOT/"TEZZ/lib/core/dma.tn"),
                  targets={})
    try:
        for target in ("pc-x86_64", "raspi3b"):
            row = report["targets"][target] = firmware(target, out/target, compiler)
            print("PASS", target, row["serial"], row["seconds"], "seconds")
        report["passed"] = True
    finally:
        (out/"report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
