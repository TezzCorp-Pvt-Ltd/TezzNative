"""T2 x64 ABI differential gate using the portable T0 programs and independent oracles."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUDIT = HERE.parent / "tezx_audit/cases"
ABI = HERE.parent / "conformance/abi/support"
T1 = HERE.parent / "optimizer_t1"
sys.path.insert(0, str(ROOT / "TEZZ-OS/scratch"))
import test_tezx_n2 as n2

TARGETS = {"x86_64": ".exe", "linux": ".bin", n2.TARGET: ".tezx"}
PASSES = ("fold", "promote", "copy", "gvn", "dce", "licm", "inline")


def arity(count, aggregate=False):
    # Weight each position differently so misplaced arguments change the result.
    params = ", ".join(f"a{i}:int" for i in range(count))
    total = " + ".join(f"a{i} * {i+1}" for i in range(count))
    args = ", ".join(str(i+101) for i in range(count))
    expected = sum((i+101) * (i+1) for i in range(count))
    if aggregate:
        # The caller-provided return storage is in addition to 32 source slots.
        signature = ", ".join(["int"] * count)
        return ("struct Pair:\n  value:int\n  last:int\n\n"
                f"fn weighted({params}) -> Pair:\n  ret Pair{{value:{total}, last:a{count-1}}}\n\n"
                f"fn main() -> int:\n  cb:fn({signature}) -> Pair = weighted\n"
                f"  let direct = weighted({args})\n  let indirect = cb({args})\n"
                f"  if direct.value != {expected} || direct.last != {count+100}: ret 1\n"
                "  if direct.value != indirect.value || direct.last != indirect.last: ret 2\n  ret 42\n")
    return (f"fn weighted({params}) -> int:\n  ret {total}\n\n"
            f"fn main() -> int:\n  if weighted({args}) != {expected}: ret 1\n  ret 42\n")


def programs():
    # Deliberately ignore historical TEZX expectations. All three targets
    # must run the same source, or reject it with the same frontend error.
    for row in json.loads((AUDIT / "cases.json").read_text()):
        if row["phase"] in ("T2", "T3"):
            yield row["id"], (AUDIT / row["source"]).read_text(), row["host"], b""
    for pattern in ("generics/associated_bounds*.tn", "generics/trait_defaults*.tn",
                    "ownership/*_after_move.tn", "ownership/await_during_*.tn",
                    "ownership/pending_snapshot.tn", "ownership/parameter_borrow*.tn",
                    "libraries/value_history*.tn", "libraries/preferences.tn", "libraries/local_messages.tn",
                    "ownership/collection_contract*.tn", "libraries/graphics_tiles*.tn",
                    "libraries/kit_controls.tn", "libraries/kit_damage.tn", "libraries/glass_interior.tn",
                    "libraries/glyph_run.tn", "libraries/glyph_face.tn",
                    "libraries/kit_widgets.tn", "libraries/kit_motion.tn", "libraries/kit_backdrop.tn",
                    "libraries/reactive_state.tn", "libraries/reactive_owners.tn", "libraries/glyph_multiscript.tn",
                    "libraries/glyph_marks.tn", "libraries/glyph_advanced.tn", "libraries/glyph_stacks.tn", "libraries/glass_motion*.tn",
                    "libraries/ui_layout.tn", "libraries/ui_recycle.tn", "libraries/scene_*.tn",
                    "libraries/gallery_*.tn", "libraries/acceleration.tn",
                    "ownership/lifetime_*.tn"):
        for source in sorted((HERE.parent / "regression").glob(pattern)):
            if source.stem.startswith("lifetime_vector_"):  # requires the SDK vector import
                continue
            diag = source.with_suffix(".diag.txt")
            yield source.stem, source.read_text(), diag.read_text().strip() if diag.exists() else 0, b""
    yield "record_layout", (ABI / "record_layout.tn").read_text(), 0, b""
    stable = HERE.parent / "conformance/stdlib/stable_modules.tn"
    yield "stable_modules", stable.read_text(), 0, b""
    callback = HERE.parent / "regression/codegen/support/indirect_c.tn"
    yield "indirect", callback.read_text(), 0, b""
    yield "fp_output", (HERE / "fp_output.tn").read_text(), 42, b"1.25\n-0.125\n-0\n1e-06\n"
    yield "effects", (T1 / "effects.tn").read_text(), 42, b"1234\n"
    packet = (ABI / "by_value.tn").read_text() + "\n" + (HERE / "packet_main.tn").read_text()
    yield "packet", packet, 42, b""
    for case in ("array_result", "mixed_call", "aggregate_snapshot", "overlap", "reverse_blocks",
                 "fp_edges", "fp_globals", "reduced_float", "pow2_div", "stride_mul", "packed_map", "packed_edges",
                 "packed_product", "slot_branch"):
        yield case, (HERE / (case + ".tn")).read_text(), 42, b""
    for count in (7, 32):
        yield f"args{count}", arity(count), 42, b""
    yield "args32_return", arity(32, aggregate=True), 42, b""


def invoke(work, cmd, code=0):
    p = subprocess.run(cmd, cwd=work, capture_output=True, timeout=60)
    assert p.returncode == code, (cmd, code, p.returncode, p.stdout[:300], p.stderr[:600])
    return p.stdout, p.stderr


def check_host(work, target, path, status, output):
    cmd = [path] if target == "x86_64" else [
        *(n2.runner() or ["qemu-x86_64"]), "-L", "/usr/x86_64-linux-gnu",
        "-E", "LD_LIBRARY_PATH=.", "./" + path.name]
    stdout, stderr = invoke(work, cmd, status)
    assert stdout == output and not stderr, (stdout[:200], output[:200], stderr[:200])


def verify_c_bridge(work, compiler):
    work.mkdir()
    shutil.copyfile(ABI / "by_value.c", work / "by_value.c")
    invoke(work, [compiler, "cheader", ABI / "by_value.tn", "records.h",
                  "--emit-native", "records.c", "--freestanding"])
    flags = ["-std=c11", "-O2", "-I.", "records.c", "by_value.c", "-o"]
    expected = b"PASS by value, 64-bit pointers, Packet size 64"
    invoke(work, ["clang", *flags, "records.exe"])
    check_host(work, "x86_64", work / "records.exe", 0, expected + b"\r\n")
    invoke(work, ["wsl.exe", "--exec", "x86_64-linux-gnu-gcc", *flags, "records"])
    check_host(work, "linux", work / "records", 0, expected + b"\n")


def verify(args, target, program):
    name, source, expected, output = program
    work = args.out / target / name
    work.mkdir(parents=True)
    if name.startswith("import_"):
        shutil.copytree(AUDIT / "support", work / "support")
    imports = {"associated_bounds_import": "bounded_source.tng", "trait_defaults_import": "defaults.tng"}
    if name.startswith("trait_defaults_import_"):
        imports[name] = "defaults.tng"
    if name in imports:
        module = Path("support/lib") / imports[name]
        (work / module.parent).mkdir(parents=True)
        shutil.copyfile(HERE.parent / "regression/generics" / module, work / module)
    if name == "effects":
        shutil.copyfile(T1 / "seed.tn", work / "seed.tn")
    (work / "input.tn").write_bytes(source.encode())
    modes = dict(default=[], none=["--ir-opt=none"], all=["--ir-opt=all"])
    if args.full:
        modes.update({key: ["--ir-opt=" + key] for key in PASSES})
    if target == n2.TARGET:
        modes["backend"] = ["--tezx-opt=all"]
        modes["combined"] = ["--ir-opt=all", "--tezx-opt=all"]
        if name in ("packed_map", "packed_edges", "packed_product"):
            opts = ["--tezx-opt=all", "--tezx-simd=sse2-tested"]
            modes["vector"] = opts
            modes["vector_all"] = ["--ir-opt=all", *opts]
            modes["forced_scalar"] = [*opts, "--no-vectorize"]
    row = dict(input_sha256=sha256(source.encode()).hexdigest(), modes={})
    if isinstance(expected, int):
        row.update(exit=expected, stdout_hex=output.hex())
    else:
        row.update(error=expected)
    for mode, flags in modes.items():
        path = work / (mode + TARGETS[target])
        cmd = [args.tezzc, "buildexe", "input.tn", path.name, "--target", target,
               "--verify", "--repro", *flags]
        result = row["modes"][mode] = {}
        try:
            if isinstance(expected, str):
                out, err = invoke(work, cmd, 1)
                assert expected.encode() in out + err and not path.exists(), (out, err)
                diagnostic = (out + err).decode("utf-8", "replace")
                assert re.search(r"input\.tn:[1-9]\d*:[1-9]\d*:", diagnostic), diagnostic
                assert row.setdefault("diagnostic", diagnostic) == diagnostic, diagnostic
                continue
            invoke(work, cmd)
            image = path.read_bytes()
            result.update(sha256=sha256(image).hexdigest(), bytes=len(image))
            if target == n2.TARGET:
                base = n2.BASES[0 if mode in ("default", "all") else 1]
                result.update(base=hex(base))
                n2.execute(work, n2.runner(), image, expected, output, base=base)
            else:
                check_host(work, target, path, expected, output)
        except (AssertionError, OSError, subprocess.TimeoutExpired) as error:
            result["failure"] = repr(error)
            print(f"FAIL {target} {name} {mode} {error}", flush=True)
    return row


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep validation enabled")
    cases = list(programs())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument("--target", action="append", choices=TARGETS)
    parser.add_argument("--case", action="append", choices=[case[0] for case in cases])
    parser.add_argument("--full", action="store_true", help="also run each IR pass by itself")
    parser.add_argument("--c-abi", action="store_true", help="also run the C bridge reference")
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out.mkdir(parents=True)
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    targets = list(dict.fromkeys(args.target or TARGETS))
    report = dict(compiler=sha256(args.tezzc.read_bytes()).hexdigest(), passed=False,
                  targets={target: {} for target in targets})
    failures = checks = 0
    try:
        if args.c_abi:
            verify_c_bridge(args.out / "c-abi", args.tezzc)
            report["c_abi"] = "passed"
        with ThreadPoolExecutor(max_workers=3) as pool:
            diagnostics = {}
            pending = [(target, case[0], pool.submit(verify, args, target, case))
                       for target in targets for case in cases if not args.case or case[0] in args.case]
            for target, name, job in pending:
                row = report["targets"][target][name] = job.result()
                if "diagnostic" in row:
                    log = row["diagnostic"]
                    assert log == diagnostics.setdefault(name, log), (target, name, log, diagnostics[name])
                checks += len(row["modes"])
                failures += sum("failure" in mode for mode in row["modes"].values())
        assert report["compiler"] == sha256(args.tezzc.read_bytes()).hexdigest(), "Compiler changed"
        report.update(passed=not failures, checks=checks, failures=failures)
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"T2 {checks} checks, {failures} failures")
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
