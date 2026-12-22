"""Generate the T0 CSV from the paired evidence. Use --check to detect drift."""
from collections import Counter, defaultdict
import argparse
import csv
from io import StringIO
from pathlib import Path

from record import HERE, ROOT, conformance, load, sha, source_trees, suite_signature

AUDIT = HERE.relative_to(ROOT).as_posix() + "/"
EVIDENCE = AUDIT + "evidence.json"
SUITES = AUDIT + "suites.json"
FIELDS = "id feature family kind profile target stage runtime test expected actual diagnostic evidence priority phase status".split()
TIERS = {
    "tezzos-x86_64": "Linux launch harness and N6 console CD under QEMU",
    "x86_64": "Windows PE x64 translated on Windows ARM64",
    "linux": "Linux ELF64 x64 under WSL QEMU user mode",
    "arm64": "Windows PE ARM64 native",
    "linux-arm64": "Linux ELF64 AArch64 in WSL2",
    "x86": "Windows PE32 translated on Windows ARM64",
    "macos": "Mach-O x64 cross-build only",
    "macos-arm64": "Mach-O arm64 library-mode cross-build only",
}
VERIFIED, RESTRICTED = "Verified", "Restricted by design"


def language(report):
    cases = {c["id"]: c for c in load(HERE / "cases/cases.json")}
    subset = {"int_call", "float_call", "result_owned", "numeric_invalid"}
    full = {"tezzos-x86_64", "x86_64", "linux", "arm64"}
    assert len(cases) == 30
    assert set(report["samples"]) == {t + "/" + c for t in TIERS
                                      for c in (cases if t in full else subset)}
    for key, rec in report["samples"].items():
        target, name = key.split("/")
        c = cases[name]
        runtime = TIERS[target]
        tezzos = target == "tezzos-x86_64"
        if name == "async_await" and not tezzos:
            runtime += {"linux": " with focused x64 task runtime", "x86_64": " with x64 compiler and DLL",
                        "arm64": " with ARM64 DLL"}[target]
        result = rec["result"]
        diagnostic = rec.get("diagnostic", "None")
        expect = c["tezx" if tezzos else "host"]
        if isinstance(expect, str):
            assert result == "rejected" and rec["compiler_exit"] and diagnostic == expect
        else:
            assert not rec["compiler_exit"] and rec["size"] > 0 and len(rec["sha256"]) == 64
            if target.startswith("macos"):
                assert result == "emitted"
            else:
                assert result == "ran" and rec["application_exit"] == expect
        expected = "Exit 42 with no output"
        if c["kind"] == "negative":
            assert result == "rejected"
            expected = "Reject before emission"
            stage, status = "Front end", RESTRICTED
            actual = "Rejected twice with matching diagnostic and no image"
            runtime = "Compiler only"
        elif result == "rejected":
            stage = "TEZX lowering" if name == "float_local" else "TEZX declaration validation"
            actual, status = "Rejected by fresh and staged compilers", "Missing"
            runtime = "Compiler only. Execution blocked"
        elif result == "emitted":
            stage, status = "Cross-build", "Unverified"
            actual = "Matching executable headers and hashes twice. No macOS runner"
        else:
            stage, status = "Build and execute", VERIFIED
            actual = "Exit 42 twice with no output"
            if tezzos:
                guest = report["targets"]["console"][name]
                assert rec["sdk_match"] and guest["value"] == 42 and guest["reason"] == "exit"
                assert not guest["stdout_hex"] and guest["fault_rva"] is None
                actual += " in both harness and guest"
        profile = "Application" if name.startswith("async_") else "Core"
        yield ["TN-" + key, c["feature"], c["family"], c["kind"], profile, target, stage, runtime,
               AUDIT + "cases/" + c["source"], expected, actual, diagnostic, EVIDENCE,
               c["priority"], c["phase"], status]


def lowering(report):
    ops = report["offline"]["opcodes"]
    assert len(ops) == 33 and list(ops.values()).count("emitted") == 17
    for op, outcome in ops.items():
        missing = outcome == "rejected"
        diagnostic = "None"
        if missing:
            diagnostic = ("TEZX: unsupported load" if op == "load_f64" else
                          "TEZX: unsupported IR operation for the integer ABI")
        yield ["IR-" + op, "Direct lowering of " + op, "IR",
               "boundary" if op == "load_f64" else "positive", "Core", "tezzos-x86_64",
               "IR emission only", "Hosted compiler fixture", AUDIT + "opcodes.c",
               "Emit text with a valid entry offset", outcome + " in scalar and combined modes",
               diagnostic, EVIDENCE, "P0", "T2" if missing else "T1", "Missing" if missing else VERIFIED]


def additional(report, suites):
    def row(id_, family, kind, feature, target, stage, runtime, test, expected, actual,
            diagnostic="None", phase="T1", evidence=EVIDENCE, profile="System", status=None):
        return [id_, feature, family, kind, profile, target, stage, runtime, test, expected, actual,
                diagnostic, evidence, "P1" if phase == "T10" else "P0", phase,
                status or (RESTRICTED if kind == "negative" else VERIFIED)]

    front = ("Windows and Linux arm64", "tezzc check", "MSVC and Clang compilers")
    transcript = AUDIT + "conformance.txt"
    yield row("FE-valid", "Frontend", "positive", "Core, parser, types and stdlib", *front,
              "TEZZ/tests/conformance/run.ps1", "Accept 21 valid sources", "21 passed on each host twice",
              evidence=transcript, profile="Core")
    yield row("FE-width", "Frontend", "boundary", "Signed and unsigned 8 through 64 bit arguments", *front,
              "TEZZ/tests/conformance/valid/integer_widths.tn", "Type-check each width", "Accepted on both hosts",
              evidence=transcript, profile="Core")
    yield row("FE-invalid", "Frontend", "negative", "Ill-formed source and unsafe access", *front,
              "TEZZ/tests/conformance/run.sh", "Reject 18 invalid sources", "18 expected diagnostics per host twice",
              "Matched conformance/diagnostics snippets", evidence=transcript, profile="Core")

    target = "tezzos-x86_64"
    yield row("IR-invalid", "IR", "negative", "Malformed IR and forbidden imports", target, "IR emission",
              "Hosted compiler fixture", "TEZZC/tests/tezx_lowering.c", "Reject invalid input in both modes",
              "11 rejected, forward and backward controls passed", "Diagnostics digest in lowering", evidence=SUITES)
    n2 = report["n2"]
    link = (target, "Direct image writer and loader", "N2 offline inspector and QEMU user mode",
            "TEZZ-OS/scratch/test_tezx_n2.py")
    assert n2["file_limit"]["file_bytes"] == 8388608 and "too-many" in n2["rejected"]
    assert n2["fixtures"]["modules"]["exit"] == 42 and n2["fixtures"]["args32"]["exit"] == 64240
    yield row("LINK-modules", "Linker", "positive", "Resolve module references", *link,
              "Exit 42 at both bases", "Exit 42 at both bases in both runs")
    yield row("LINK-32", "Linker", "boundary", "32 integer arguments", *link,
              "Exit 64240", "Exit 64240 at both bases", phase="T2")
    yield row("LINK-33", "Linker", "negative", "33 integer arguments", *link,
              "Reject excessive arity", "Rejected twice", "N2 too-many", phase="T2")
    yield row("LINK-size", "Linker", "boundary", "Maximum file size", *link,
              "Accept exactly 8388608 bytes", "Writer and inspector passed twice")
    yield row("LINK-excess", "Linker", "negative", "Image one byte over limit", *link,
              "Preserve prior image", "Rejected with previous digest unchanged", "N2 check_file_limit")
    yield row("LIB-extern", "Libraries", "negative", "Reachable host import", target, "TEZX declaration validation",
              "Compiler only", link[-1],
              "Keep arbitrary host dependencies out", "Rejected twice", "N2 host-import", phase="T2")

    corpus = load(HERE / "corpus.json")
    assert corpus["compilers"] == [report["fresh"], report["staged"]] and corpus["passes"] == 2
    assert len(corpus["results"]) == 78 and len(corpus["console"]) == 20
    sources = "TEZZ/tests/conformance/"
    extra = AUDIT + "corpus.json"
    assert corpus["console"]["native/hello.tn"]["stdout_hex"] == b"hello-native\n".hex()
    yield row("LIB-hello", "Libraries", "positive", "Console output in an existing native program",
              target, "Execution", "N6 QEMU", sources + "native/hello.tn", "Print hello-native and return 0",
              "Exact output including newline and exit 0 twice", phase="T3", evidence=extra, profile="Core")
    for id_, feature, name, phase in [
            ("len", "String length", "parser/valid/comments_and_literals", "T3"),
            ("strcmp", "String comparison in a nested call", "native/many_args_nested", "T3"),
            ("free", "Actor allocation and cleanup", "native/actor_runtime", "T4"),
            ("std", "Portable standard modules", "stdlib/stable_modules", "T2"),
            ("io", "File API bindings", "native/io_file_api", "T5")]:
        path = name + ".tn"
        msg = corpus["results"][path]["diagnostic"]
        stage = "TEZX builtin resolution" if "cannot resolve" in msg else "TEZX declaration validation"
        yield row("LIB-" + id_, "Libraries", "boundary", feature, target, stage, "Compiler only",
                  sources + path, "Build with target-compatible providers", "Rejected twice by both compilers",
                  msg, phase, extra, "Application", "Missing")
    nested = "parser/valid/nested_blocks.tn"
    assert corpus["console"][nested]["value"] == 1 and corpus["nested_blocks_host"] == {"linux":[1,1],"x86_64":[1,1]}
    yield row("FE-nested", "Frontend", "boundary", "Parser smoke reused as an execution check",
              "TEZX, Windows x64, Linux x64", "Execution", "N6 QEMU, PE translation and QEMU user mode",
              sources + nested, "Parse successfully and satisfy the fixture's own comparison",
              "Parses. All targets exited 1 twice", "classify(6) evaluates to 3 but the fixture expects 5",
              evidence=extra, profile="Core", status="Partial")

    n3 = (target, "Optimization", "N3 QEMU user mode", "TEZZ-OS/scratch/test_tezx_n3.py")
    assert suites["per_pass"]["program_mode_pairs"] == 81 and suites["per_pass"]["bad_options"] == 6
    yield row("OPT-modes", "Optimizer", "positive", "Scalar and eight optimization configurations", *n3,
              "Match return values and output bytes", "All 81 combinations matched per run", evidence=SUITES)
    yield row("OPT-sse2", "Optimizer", "boundary", "Runtime vector selection", *n3,
              "Use scalar fallback with SSE2 masked", "Vector and combined passed on both CPU profiles",
              evidence=SUITES)
    yield row("OPT-flags", "Optimizer", "negative", "Conflicting and unknown options", *n3,
              "Reject without replacing existing output", "Six combinations rejected", "N3 invalid_options",
              evidence=SUITES)

    tiers = report["targets"]
    for arch, code in tiers["hosted_c_exit"].items():
        yield row("C-" + arch, "Platforms", "positive", "Hosted C fallback", arch,
                  "buildir hosted-c and GCC", TIERS[arch], AUDIT + "cases/int_call.tn",
                  "Exit 42", f"Exit {code} twice", phase="T10")
    yield row("C-rv64", "Platforms", "boundary", "Hosted CPU suite", "Linux RISC-V64", "Cross-build",
              "RV64 GCC and QEMU", "TEZZ/tests/regression/platform/check_hosted.py",
              "Pass hosted CPU suite", "No current run. RV64 Linux cross compiler unavailable",
              "riscv64-linux-gnu-gcc absent", "T10", "docs/PLATFORM_SUPPORT.md", status="Unverified")
    for arch in tiers["hardware_core_c_sha256"]:
        hw = (arch, "buildir", "Freestanding C output only", "TEZZ/tests/hardware/core.tn")
        yield row("HW-" + arch, "Platforms", "boundary", "Freestanding UART output", *hw,
                  "Emit C and execute on target", "Same C bytes twice. No target link or boot in T0",
                  "Board execution unverified", phase="T10", status="Partial")
        assert arch in tiers["hardware_missing_flag_rejected"]
        yield row("HW-flag-" + arch, "Platforms", "negative", "Required freestanding flag", *hw,
                  "Reject missing flag", "No output produced", "hardware targets require --freestanding", "T10")
    yield row("HW-float", "Platforms", "negative", "Unsupported AVR float runtime", "arduino-uno",
              "buildir", "Freestanding", "TEZZ/tests/hardware/uno_float_rejected.tn",
              "Reject floating-point operations", "No output produced",
              "floating-point runtime operations are not supported", "T10")
    yield row("TOOLS-old", "Tools", "boundary", "Checkout compiler discovery", target, "Target selection",
              "TEZZC/tezzc.exe", AUDIT + "cases/int_call.tn", "Recognize TEZX target",
              "Checkout binary rejected target twice. Fresh build works", "unsupported target",
              "T10", status="Partial")


def generate(inputs):
    report = load(HERE / "evidence.json")
    suites = load(HERE / "suites.json")
    assert report["passes"] == suites["passes"] == 2 and all(suites["reproduced"].values())
    assert report["suite_signature"] == suite_signature(load(HERE / "suites.json"))
    manifests = [(HERE, report["fixtures"]), (ROOT, report["other_inputs"])]
    if inputs:
        for name, actual in source_trees().items():
            assert actual == report["sources"][name], f"Changed source tree {name}"
        manifests.append((ROOT, suites["inputs_sha256"]))
        manifests.append((ROOT / "TEZZ/tests/conformance", load(HERE / "corpus.json")["sources"]))
        assert conformance() == report["conformance_sha256"]
    for prefix, files in manifests:
        for name, expected in files.items():
            if inputs or (prefix / name).is_relative_to(HERE):
                assert sha(prefix / name) == expected, f"Changed input {name}"
    rows = [*language(report), *lowering(report), *additional(report, suites)]
    with (HERE / "inventory.csv").open(encoding="utf-8") as file:
        table = csv.reader(file)
        assert next(table) == FIELDS
        rows.extend(table)
    out = StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    ids, kinds, counts = set(), defaultdict(set), Counter()
    for row in rows:
        assert len(row) == len(FIELDS) and all(x.strip() for x in row), row
        assert row[0] not in ids, row[0]
        ids.add(row[0])
        kinds[row[2]].add(row[3])
        assert row[4] in {"Core", "System", "Application", "GUI"}
        assert row[-1] in {VERIFIED, RESTRICTED, "Unverified", "Partial", "Missing"}
        for col in ("test", "evidence"):
            path = ROOT / row[FIELDS.index(col)]
            if inputs or path.is_relative_to(HERE):
                assert path.is_file(), path
        counts[row[-1]] += 1
        writer.writerow(row)
    for family, values in kinds.items():
        assert values == {"positive", "boundary", "negative"}, family
    print(len(ids), "rows,", len(kinds), "families,", dict(counts))
    return out.getvalue().encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--inputs", action="store_true", help="also check pinned compiler and OS inputs")
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions must be enabled")
    path = ROOT / "docs/TEZX_FEATURE_MATRIX.csv"
    contents = generate(args.inputs)
    if args.check:
        if path.read_bytes().replace(b"\r\n", b"\n") != contents:
            raise SystemExit("The CSV differs from the T0 evidence")
    else:
        path.write_bytes(contents)
