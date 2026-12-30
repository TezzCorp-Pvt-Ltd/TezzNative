"""Trace the TEZX 32-bit product and reversed subtraction against a scalar oracle."""
import argparse
import json
import os
from hashlib import sha256
from pathlib import Path

from run import ROOT, n2, n3


def check(cc, out):
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_PACKAGE_CACHE=str(out/"cache"))
    out.mkdir(parents=True)
    (out/"input.tn").write_bytes((ROOT/"TEZZ/tests/abi_t2/packed_product.tn").read_bytes())
    result = dict(compiler=sha256(cc.read_bytes()).hexdigest(), modes={})
    for mode, flags in [
        ("scalar", ["--tezx-opt=vector"]),
        ("guarded", ["--tezx-opt=vector", n3.SIMD]),
        ("all", ["--ir-opt=all", "--tezx-opt=all", n3.SIMD]),
        ("disabled", ["--tezx-opt=all", n3.SIMD, "--no-vectorize"]),
    ]:
        image, _ = n3.build(out, cc, flags)
        enabled = mode in ("guarded", "all")
        # Each of two products needs a pair of SSE2 widening multiplies.
        assert image.count(bytes.fromhex("660ff4c1660ff4d3")) == 2 * enabled, mode
        reversed_sub = bytes.fromhex("f30f6f02f30f6f0e660ffac1")
        assert image.count(reversed_sub) == int(enabled), mode
        traces = {}
        for cpu in ("qemu64", "qemu64,-sse2"):
            trace = out / f"{mode}-{cpu}.log"
            qemu = n2.runner() or ["qemu-x86_64"]
            cmd = [*qemu, "-cpu", cpu, "-d", "in_asm", "-D", trace.name]
            n2.execute(out, cmd, image, 42, b"")
            listing = trace.read_bytes().lower().replace(b"\nobjd-t: ", b"")
            observed = {}
            for name, opcode in (("pmuludq", "660ff4c1"), ("psubd", "660ffac1")):
                seen = name.encode() in listing or opcode.encode() in listing
                assert seen == (enabled and cpu == "qemu64"), (mode, cpu, name)
                observed[name] = seen
            traces[cpu] = observed
        result["modes"][mode] = dict(sha256=sha256(image).hexdigest(), traces=traces)
        print("PASS", mode, flush=True)
    (out / "report.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    check(args.tezzc.resolve(strict=True), args.out.resolve())
