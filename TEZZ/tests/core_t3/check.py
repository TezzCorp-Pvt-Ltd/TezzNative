"""T3 portable core gate. Run from a checkout with the TEZZOS test harness."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
OOP = HERE.parent / "regression/oop"
sys.path.insert(0, str(HERE.parent / "abi_t2"))
import run as t2
from limits import launch
from text.corpus import grapheme_program


def programs():
    yield "text_corpus", grapheme_program(), 42, b""
    # Re-run the two original T0 library failures without editing that snapshot.
    suite = HERE.parent / "conformance"
    yield "lib_len", (suite / "parser/valid/comments_and_literals.tn").read_text(), 0, b""
    yield "lib_strcmp", (suite / "native/many_args_nested.tn").read_text(), 0, b"many-args-nested\n"
    # Keep the same oracles as the hosted lifetime suite.
    for name in ("scoped_cleanup", "scoped_move", "scoped_parameters",
                 "scoped_aggregate_result", "scoped_aggregates"):
        text = (OOP / (name + ".tn")).read_text(encoding="utf-8")
        yield name, text.replace('"./support/', '"../support/'), 0, b""
    for path in sorted(HERE.glob("*/*.tn")):
        diagnostic = path.with_suffix(".diag.txt")
        expected = diagnostic.read_text(encoding="utf-8").strip() if diagnostic.exists() else 42
        assert expected, diagnostic
        yield path.parent.name + "_" + path.stem, path.read_text(encoding="utf-8"), expected, b""


def main():
    if not __debug__:
        raise SystemExit("Remove -O to enable validation")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="fresh results directory")
    parser.add_argument("--full", action="store_true", help="include every IR pass separately")
    parser.add_argument("--runtime-dir", type=Path, help="x64 hosted runtimes for cross compilation")
    parser.add_argument("--guest", type=Path, help="run default and combined TEZX builds in TEZZOS")
    parser.add_argument("--target", action="append", choices=t2.TARGETS)
    parser.add_argument("--case", action="append", choices=[case[0] for case in programs()])
    args = parser.parse_args()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    cases = [case for case in programs() if not args.case or case[0] in args.case]
    targets = list(dict.fromkeys(args.target or t2.TARGETS))
    assert len({case[0] for case in cases}) == len(cases)
    if args.guest and t2.n2.TARGET not in targets:
        parser.error("--guest requires tezzos-x86_64")
    for target in targets:
        shutil.copytree(OOP / "support/lib", args.out / target / "support/lib")
    report = dict(compiler=sha256(args.tezzc.read_bytes()).hexdigest(), passed=False,
                  targets={target: {} for target in targets})
    sdk = t2.ROOT
    if args.runtime_dir:
        sdk = args.out / "sdk"
        shutil.copytree(t2.ROOT / "TEZZ/lib", sdk / "lib")
        shutil.copyfile(t2.ROOT / "version.json", sdk / "version.json")
        (sdk / "bin").mkdir()
        report["runtimes"] = {}
        for host, name in (("x86_64", "tnrt.dll"), ("linux", "libtnrt-native.so")):
            if host in targets:
                binary = shutil.copyfile(args.runtime_dir / name, sdk / "bin" / name)
                report["runtimes"][host] = sha256(binary.read_bytes()).hexdigest()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    checks = failures = 0
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending = [(target, case[0], pool.submit(t2.verify, args, target, case))
                       for case in cases for target in targets]
            diagnostics = {}
            for target, name, job in pending:
                row = report["targets"][target][name] = job.result()
                if "diagnostic" in row:
                    log = row["diagnostic"]
                    assert log == diagnostics.setdefault(name, log), (target, name, log, diagnostics[name])
                checks += len(row["modes"])
                failures += sum("failure" in mode for mode in row["modes"].values())
        if args.guest and not failures:
            report["vm"] = sha256(args.guest.read_bytes()).hexdigest()
            report["guest"] = []
            for name, row in report["targets"][t2.n2.TARGET].items():
                if "exit" not in row:
                    continue
                for mode in ("default", "combined"):
                    path = args.out / t2.n2.TARGET / name / (mode + ".tezx")
                    image = path.read_bytes()
                    assert sha256(image).hexdigest() == row["modes"][mode]["sha256"]
                    launch(image, args.guest, row["exit"], bytes.fromhex(row["stdout_hex"]))
                    report["guest"].append(name + "/" + mode)
                    print("PASS guest", name, mode, flush=True)
        assert report["compiler"] == sha256(args.tezzc.read_bytes()).hexdigest(), "Compiler changed"
        report.update(passed=not failures, checks=checks, failures=failures)
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"T3 {len(cases)} cases, {checks} differential checks, {failures} failures,"
          f" {len(report.get('guest', []))} guest executions")
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
