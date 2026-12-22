"""Run TEZX say/say_f on exact IEEE inputs, including non-finite values."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from random import Random
import struct

from run import ROOT, n2


def vectors(name, width, fraction):
    # Test both sides of subnormal, exponent, notation and rounding boundaries.
    top = (1 << (width - 1)) - (1 << fraction)
    mask = 1 << (width - 1)
    bias = (top >> (fraction + 1))
    magnitudes = {0, 1, (1 << fraction) - 1, 1 << fraction, top - 1,
                  top, top + 1, top + (1 << (fraction - 1)), top + (1 << fraction) - 1}
    if width == 8:
        magnitudes.update(range(128))
    if width in (32, 64):
        for x in (0.00001, 0.0001, 0.00009999995, 0.5, 1.0, 12.5, 10000,
                  100000.5, 100001.5, 999999.5, 1000000):
            raw = int.from_bytes(struct.pack("<f" if width == 32 else "<d", x), "little")
            magnitudes.update((raw - 1, raw, raw + 1))
    rng = Random(0x745832 + width)
    magnitudes.update(rng.getrandbits(width - 1) for _ in range(64))
    for magnitude in sorted(magnitudes):
        # Use exact dyadic values. E4M3 has an extra finite exponent
        # and reserves only the all-ones magnitude for NaN.
        exponent, mantissa = divmod(magnitude, 1 << fraction)
        if name == "f8" and magnitude == mask - 1:
            value = math.nan
        elif name != "f8" and magnitude >= top:
            value = math.nan if mantissa else math.inf
        else:
            significand = mantissa / (1 << fraction) + int(exponent != 0)
            value = math.ldexp(significand, max(exponent, 1) - bias)
        for sign in (0, mask):
            yield magnitude | sign, ("-" if sign else "") + format(value, ".6g")


def fixture(name, width, fraction):
    # Use integer literals and a typed load, avoiding the host compiler's
    # decimal parser or FP constant folding when constructing the oracle.
    cases = list(vectors(name, width, fraction))
    printer = "say_f" if width == 64 else "say"
    lines = [f"fn show(bits:u{width}) -> int:", "  unsafe:",
             f"    {printer}(*((&bits) as *{name}))", "  ret 0", "",
             "fn main() -> int:"]
    lines.extend(f"  show({raw:#x} as u{width})" for raw, _ in cases)
    lines.append("  ret 42")
    output = "".join(text + "\n" for _, text in cases).encode()
    return ("\n".join(lines) + "\n").encode(), output


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep validation enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    work = args.out.resolve()
    work.mkdir(parents=True)
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_PACKAGE_CACHE=str(work / "cache"))
    report = dict(compiler=sha256(compiler.read_bytes()).hexdigest(), checks=[])
    for name, width, fraction in (("f8", 8, 3), ("f8_e5m2", 8, 2), ("f16", 16, 10),
                                  ("bf16", 16, 7), ("f32", 32, 23), ("f64", 64, 52)):
        source, expected = fixture(name, width, fraction)
        (work / (name + ".tn")).write_bytes(source)
        (work / (name + ".output")).write_bytes(expected)
        for mode, base, limit in (("none", n2.BASES[0], 4096), ("all", n2.BASES[1], 1)):
            # The second run forces short writes and uses addresses above 4 GiB.
            path = work / f"{name}_{mode}.tezx"
            n2.run([compiler, "buildexe", name + ".tn", path.name, "--target", n2.TARGET,
                    "--verify", "--repro", "--ir-opt=" + mode, "--tezx-opt=" + mode], work)
            image = path.read_bytes()
            n2.execute(work, n2.runner(), image, 42, expected, base=base, limit=limit)
            count = len(expected.splitlines())
            report["checks"].append(dict(type=name, mode=mode, cases=count, base=hex(base),
                                         limit=limit, image=sha256(image).hexdigest()))
            print(f"PASS {name} {mode}, {count} values")
    assert report["compiler"] == sha256(compiler.read_bytes()).hexdigest(), "Compiler changed"
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
