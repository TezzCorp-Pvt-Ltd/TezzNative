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
    source = b"""fn main() -> int:
  a:int = 42
  for x = -200000; x <= 200000; x++:
    a += x * 256 + x * 3 + x * 5 + x * 9 + x * 2 + x * 1 + x * 0 + x * 7
  ret a
"""
    for name, flags in (("multiply", "none"), ("strides", "imm")):
        yield name, source, ["--tezx-opt=" + flags], 42
    # Asymmetric range. Generate the seed separately, including the bit mask.
    total = sum(256*x + 3*x + (255 & x) + (17 | x) + (128 ^ x) for x in range(200000))
    source = f"""fn main() -> int:
  a:int = {42-total}
  for x = 0; x < 200000; x++:
    a += 256*x + 3*x + (255 & x) + (17 | x) + (128 ^ x)
  ret a
""".encode()
    for name, flags in (("literal", "none"), ("left", "imm")):
        yield name, source, ["--tezx-opt=" + flags], 42
    # The right-nested tree holds several distinct values simultaneously.
    total = sum(sum((x ^ k) for k in range(1, 9)) for x in range(100000))
    tree = "(x ^ 8)"
    for k in range(7, 0, -1):
        tree = f"(x ^ {k}) + ({tree})"
    source = f"""fn main() -> int:
  a:int = {42-total}
  for x = 0; x < 100000; x++:
    a += {tree}
  ret a
""".encode()
    yield "pressure", source, ["--tezx-opt=reg,imm,copy"], 42
    source = (ROOT / "TEZZ/tests/abi_t2/reverse_blocks.tn").read_bytes()
    yield "reverse", source, ["--tezx-opt=vector", n3.SIMD], 42
    source = (ROOT / "TEZZ/tests/abi_t2/packed_map.tn").read_bytes()
    yield "map_scalar", source, ["--tezx-opt=vector"], 42
    yield "map_vector", source, ["--tezx-opt=vector", n3.SIMD], 42
    yield "map_optimized", source, ["--tezx-opt=all", n3.SIMD], 42
    stream = b"""unsafe fn accumulate(d:*int,a:*int,b:*int,n:int) -> void:
  for i = 0; i < n; i++:
    d[i] = a[i] + b[i]

fn main() -> int:
  x:[int;1024]
  y:[int;1024]
  for i = 0; i < 1024; i++:
    x[i] = i
    y[i] = i+3
  unsafe:
    for k = 0; k < 1024; k++:
      accumulate(&x[0],&x[0],&y[0],1023)
  for j = 0; j < 1023; j++:
    if x[j] != j+1024*(j+3): ret 1
  if x[1023] != 1023: ret 2
  ret 42
"""
    yield "stream_scalar", stream, ["--tezx-opt=all", n3.SIMD, "--no-vectorize"], 42
    yield "stream_vector", stream, ["--tezx-opt=all", n3.SIMD], 42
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
                multiplies=sum(op in ("imul", "mul") for op, _ in instructions),
                xmm=sum("xmm" in args for _, args in instructions))


def compare_immediates(work, reference, compiler, trials, case):
    """Use identical flags and alternate launch order to isolate codegen changes."""
    flags = ["--ir-opt=none", "--tezx-opt=reg,imm,copy"]
    source = next(source for name, source, _, _ in experiments() if name == case)
    (work / "input.tn").write_bytes(source)
    images, rows = {}, {}
    for name, cc in (("reference", reference), ("candidate", compiler)):
        (work / "result.tezx").unlink(missing_ok=True)
        image, _ = n3.build(work, cc, flags)
        images[name] = image
        rows[name] = dict(**count(work, image), compiler=sha256(cc.read_bytes()).hexdigest(),
                          flags=flags, run_ns=[])
    if case == "pressure":
        for key in ("stores", "reloads", "rx_bytes"):
            assert rows["candidate"][key] <= rows["reference"][key], rows
    elif case == "pow2":
        assert rows["candidate"]["divisions"] == 0
    elif case == "left":
        assert rows["candidate"]["multiplies"] == 0, rows
        assert rows["candidate"]["rx_bytes"] <= rows["reference"]["rx_bytes"], rows
    else:
        assert rows["candidate"]["multiplies"] == 1, rows
        assert rows["candidate"]["rx_bytes"] <= rows["reference"]["rx_bytes"], rows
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
    report = work / ("division.json" if case == "pow2" else case + ".json")
    report.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument("--compare-division", type=Path, metavar="REFERENCE_COMPILER")
    comparison.add_argument("--compare-strides", type=Path, metavar="REFERENCE_COMPILER")
    comparison.add_argument("--compare-left", type=Path, metavar="REFERENCE_COMPILER")
    comparison.add_argument("--compare-pressure", type=Path, metavar="REFERENCE_COMPILER")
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
    reference = args.compare_division or args.compare_strides or args.compare_left or args.compare_pressure
    if reference:
        compare_immediates(work, reference.resolve(strict=True), compiler, args.trials,
                           "pow2" if args.compare_division else "left" if args.compare_left else
                           "pressure" if args.compare_pressure else "strides")
        return
    rng = Random(SEED)
    cases = list(experiments())
    data = {}
    digest = sha256(compiler.read_bytes()).hexdigest()
    for trial in range(args.trials + 1):
        for name, source, options, expected in rng.sample(cases, len(cases)):
            (work / "input.tn").write_bytes(source)
            (work / "result.tezx").unlink(missing_ok=True)
            optimized = name == "map_optimized" or name.startswith("stream_")
            flags = ["--ir-opt=all" if optimized else "--ir-opt=none", *options]
            image, cost = n3.build(work, compiler, flags)
            if not trial:
                data[name] = dict(**count(work, image), sha256=sha256(image).hexdigest(),
                                  flags=flags, expected=expected, compile_ns=[], run_ns=[])
                if name.startswith("stream_"):
                    assert image.count(bytes.fromhex("660fd4c1")) == int(name == "stream_vector")
                if name.startswith("map_"):
                    enabled = name != "map_scalar"
                    ops = {b"paddq": "d4", b"psubd": "fa", b"pmullw": "d5", b"pxor": "ef"}
                    for code in ops.values():
                        assert image.count(bytes.fromhex("660f"+code+"c1")) == int(enabled), (name, code)
                    n2.link_fixture(work, image, n2.BASES[0], ["timer.o"], {})
                    for cpu in ("qemu64", "qemu64,-sse2"):
                        qemu = n2.runner() or ["qemu-x86_64"]
                        trace = work / (name + "-" + cpu + ".log")
                        raw = n2.run([*qemu, "-cpu", cpu, "-d", "in_asm", "-D", trace.name, "./probe"], work)
                        assert struct.unpack("<qq", raw)[1] == expected, (name, cpu, raw)
                        listing = trace.read_bytes().lower().replace(b"\nobjd-t: ", b"")
                        for op, code in ops.items():
                            present = op in listing or ("660f"+code+"c1").encode() in listing
                            assert present == (enabled and cpu == "qemu64"), (name, cpu, op)
                if name == "reverse":
                    assert b"\xf3\x0f\x6f\x04\x16\xf3\x0f\x7f\x04\x17" in image
                    n2.link_fixture(work, image, n2.BASES[0], ["timer.o"], {})
                    for cpu in ("qemu64", "qemu64,-sse2"):
                        qemu = n2.runner() or ["qemu-x86_64"]
                        raw = n2.run([*qemu, "-cpu", cpu, "./probe"], work)
                        assert struct.unpack("<qq", raw)[1] == expected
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
    assert data["strides"]["multiplies"] + 7 == data["multiply"]["multiplies"]
    assert data["strides"]["rx_bytes"] < data["multiply"]["rx_bytes"]
    assert data["left"]["multiplies"] == 0 and data["literal"]["multiplies"] == 2
    assert data["left"]["rx_bytes"] < data["literal"]["rx_bytes"]
    assert not data["copy"]["xmm"] and data["guarded"]["xmm"]
    assert len({v["sha256"] for v in data.values()}) == len(data)
    assert digest == sha256(compiler.read_bytes()).hexdigest()
    report = dict(compiler=digest, warmups=1, seed=SEED, trials=args.trials, experiments=data)
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
