"""Isolate TEZX register/spill and SIMD costs, and manual loop layout controls."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from random import Random
from statistics import median
import re
import struct
import sys

from run import ROOT, SEED, n2, n3


def loop(mode):
    # Vary only independent instruction order, branch direction or trip grouping.
    first = ["x = i * 3", "a = a + x", "y = i + 13", "b = b ^ y"]
    if mode == "schedule":
        first[1], first[2] = first[2], first[1]
    cond, yes, no = "<", "a = a ^ 12345", "a = a - 99"
    if mode == "layout":
        cond, yes, no = ">=", no, yes
    block = first + [f"if (a & 7) {cond} 4:", "  " + yes, "else:", "  " + no, "i = i + 1"]
    if mode == "unroll2":
        block *= 2
    return ("fn main() -> int:\n  i:int = 0\n  a:int = 42\n  b:int = 17\n"
            "  x:int = 0\n  y:int = 0\n  while i < 400000:\n    " +
            "\n    ".join(block) + "\n  ret a + b\n").encode()


def experiments():
    a, b = 42, 17
    for i in range(400000):
        a += i * 3
        b ^= i + 13
        a = a ^ 12345 if (a & 7) < 4 else a - 99
    for mode in ("scalar", "registers", "schedule", "layout", "unroll2"):
        backend = "reg" if mode == "registers" else "none"
        yield mode, loop(mode), ["--tezx-opt=" + backend], a + b
    # Span both signs. The sum of truncated quotients and remainders cancels.
    source = b"""fn main() -> int:
  a:int = 42
  for x = -200000; x <= 200000; x++:
    a += x/256 + x%256
  ret a
"""
    for name, flags in (("divide", "none"), ("pow2", "imm")):
        yield name, source, ["--tezx-opt=" + flags], 42
    source = (n3.HERE / "copy.tn").read_bytes()
    expected = dict(n3.workloads())["copy"]
    for mode, flags in (("copy", ["--tezx-opt=none"]),
                        ("guarded", ["--tezx-opt=vector", n3.SIMD])):
        yield mode, source, flags, expected


def count(work, image):
    off, size, *_ = n2.inspect(image)["segments"][0]
    (work / "rx.bin").write_bytes(image[off:off + size])
    cmd = ["wsl.exe", "--exec"] if sys.platform == "win32" else []
    asm = n2.run([*cmd, "x86_64-linux-gnu-objdump", "-D", "-b", "binary", "-m",
                  "i386:x86-64", "-M", "intel", "--no-show-raw-insn", "rx.bin"], work).decode()
    instructions = re.findall(r"^\s*[0-9a-f]+:\s+(\w+)[ \t]*(.*)$", asm, re.M)
    # This backend keeps virtual registers at fixed negative RBP offsets.
    # Count static frame MOVs. Locals and argument staging also use the frame.
    moves = [args.split(",") for op, args in instructions if op == "mov" and "," in args]
    return dict(rx_bytes=size, bytes=len(image),
                stores=sum("[rbp-" in dst for dst, src in moves),
                reloads=sum("[rbp-" in src for dst, src in moves),
                branches=sum(op.startswith("j") for op, _ in instructions),
                divisions=sum(op in ("idiv", "div") for op, _ in instructions),
                xmm=sum("xmm" in args for _, args in instructions))


def compare_division(work, reference, compiler, trials):
    """Use identical flags and alternate launch order to isolate codegen changes."""
    flags = ["--ir-opt=none", "--tezx-opt=reg,imm,copy"]
    source = next(source for name, source, _, _ in experiments() if name == "pow2")
    (work / "input.tn").write_bytes(source)
    images, rows = {}, {}
    for name, cc in (("reference", reference), ("candidate", compiler)):
        (work / "result.tezx").unlink(missing_ok=True)
        image, _ = n3.build(work, cc, flags)
        images[name] = image
        rows[name] = dict(**count(work, image), compiler=sha256(cc.read_bytes()).hexdigest(),
                          flags=flags, run_ns=[])
    assert rows["candidate"]["divisions"] == 0
    for pair in range(trials + 1):
        order = reversed(images) if pair % 2 else images
        for name in order:
            n2.link_fixture(work, images[name], n2.BASES[0], ["timer.o"], {})
            elapsed, result = struct.unpack("<qq", n2.run([*n2.runner(), "./probe"], work))
            assert elapsed > 0 and result == 42, (name, pair, result)
            if pair:
                rows[name]["run_ns"].append(elapsed)
    for name, row in rows.items():
        row["median_ns"] = median(row["run_ns"])
        print(name, row["median_ns"], "ns", flush=True)
    (work / "division.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--compare-division", type=Path, metavar="REFERENCE_COMPILER")
    parser.add_argument("--trials", type=int, default=5)
    args = parser.parse_args()
    if not __debug__ or args.trials < 3:
        parser.error("Run with assertions and at least three trials")
    work, compiler = args.out.resolve(), args.tezzc.resolve(strict=True)
    work.mkdir(parents=True)
    os.environ.update(TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT), TEZZ_BUILD_CACHE="0",
                      TEZZ_PACKAGE_CACHE=str(work / "cache"))
    (work / "launch.bin").write_bytes(n2.launch_record())
    n2.assemble(work, n3.HERE / "time.S", "timer")
    if args.compare_division:
        compare_division(work, args.compare_division.resolve(strict=True), compiler, args.trials)
        return
    rng = Random(SEED)
    cases = list(experiments())
    data = {}
    digest = sha256(compiler.read_bytes()).hexdigest()
    for trial in range(args.trials + 1):
        for name, source, options, expected in rng.sample(cases, len(cases)):
            (work / "input.tn").write_bytes(source)
            (work / "result.tezx").unlink(missing_ok=True)
            flags = ["--ir-opt=none", *options]
            image, cost = n3.build(work, compiler, flags)
            if not trial:
                data[name] = dict(**count(work, image), sha256=sha256(image).hexdigest(),
                                  flags=flags, expected=expected, compile_ns=[], run_ns=[])
            row = data[name]
            assert row["sha256"] == sha256(image).hexdigest(), name
            n2.link_fixture(work, image, n2.BASES[0], ["timer.o"], {})
            elapsed, result = struct.unpack("<qq", n2.run([*n2.runner(), "./probe"], work))
            assert elapsed > 0 and result == expected, (name, trial, result, expected)
            if trial:
                row["compile_ns"].append(cost)
                row["run_ns"].append(elapsed)
        print("PASS backend trial", trial, flush=True)
    for key in ("stores", "reloads"):
        assert data["registers"][key] < data["scalar"][key], data
    assert data["pow2"]["divisions"] + 2 == data["divide"]["divisions"]
    assert not data["copy"]["xmm"] and data["guarded"]["xmm"]
    assert len({v["sha256"] for v in data.values()}) == len(data)
    assert digest == sha256(compiler.read_bytes()).hexdigest()
    report = dict(compiler=digest, warmups=1, seed=SEED, trials=args.trials, experiments=data)
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
