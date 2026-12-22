"""Check SDK coverage, preflight and real dispatchers without using a live desktop."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OS = ROOT / "TEZZ-OS"
SDK = OS / "sdk/v1"
sys.path.insert(0, str(ROOT / "TEZZ/tests/abi_t2"))
import run as abi
from limits import launch

EXTENSIONS = {key: 1 << i for i, key in enumerate(
    ("threads", "async", "package", "network", "window", "notifications", "capabilities"))}
OPERATIONS = set(range(1, 42)) - {14, 29}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sdk_contract(out):
    """Require a contract for each non-private SDK function and selector."""
    profile = json.loads((SDK / "target.json").read_text())
    assert profile["abi"] == [1, 0] and profile["services"] == [1, 1]
    package = json.loads((OS / "docs/tezx/contract-v1.json").read_text())["package"]
    assert package["role"] == {"app": 1, "service": 2}
    rights = package["rights"]
    src = (SDK / "os/abi.tn").read_text()
    errors = {name: int(code) for name, code in re.findall(r"OS_(\w+) = (-\d+)", src)}
    module = (ROOT / "TEZZ/lib/core/providers.tn").read_text()
    assert errors and all(f"PROVIDER_{name} = {code}\n" in module for name, code in errors.items())
    assert "OS_SERVICE_1_1 = 65537" in src and "OS_WRITE_MAX = 4096" in src
    with (HERE / "contract.csv").open(newline="", encoding="utf8") as file:
        catalog = list(csv.DictReader(file))
    functions = {}
    signatures = {}
    for path in sorted((SDK / "os").glob("*.tn")):
        text = path.read_text()
        matches = list(re.finditer(r"(?m)^(?:extern )?fn (\w+)\((.*?)\) -> (\w+)", text))
        for index, match in enumerate(matches):
            if match[1].startswith("_"):
                continue
            name = path.stem + "." + match[1]
            end = matches[index+1].start() if index+1 < len(matches) else len(text)
            functions[name] = text[match.end():end]
            signatures[name] = match[0]
    names, service_calls = set(), {}
    selectors = set()
    for row in catalog:
        assert None not in row and all(row.values()), row
        assert all(k in errors for k in row["errors"].split() if k != "-"), row
        op, _, field = row["operation"].partition(":")
        for name in row["bindings"].split():
            assert name in functions and name not in names, name
            names.add(name)
            body = functions[name]
            wire = re.search(r"(?:tezzos_call|os\.abi\.output|_send)\((\d+),(\d*)", body)
            if not op.isdigit():
                assert op in ("dispatch", "absent", "local") and not wire, name
                continue
            if name == "fs.write_all":
                assert op == "1" and "write(token,cursor,chunk)" in body
            else:
                assert wire and wire[1] == op, (name, row)
            if op == "40":
                assert wire[2] == field and field, name
                selectors.add(int(field))
            else:
                assert not field
        assert row["unavailable"] in ("UNSUPPORTED", "zero", "-")
        if op.isdigit():
            assert row["unavailable"] == "UNSUPPORTED"
            version = {"1.0": 65536, "1.1": 65537}[row["services"]]
            extensions = sum(EXTENSIONS[k] for k in row["extensions"].split() if k != "-")
            grant = rights[row["permission"]] if row["permission"] != "-" else 0
            spec = version, extensions, grant
            assert service_calls.setdefault(int(op), spec) == spec
    assert names == functions.keys(), functions.keys() - names
    assert set(service_calls) == OPERATIONS and selectors == set(range(9))
    manifest = dict(profile=profile, extensions=EXTENSIONS, errors=errors, rights=rights,
                    host_contracts={"media": "1.0", "surface_completion": "1.0", "dma_handback": "1.0"},
                    signatures=signatures, contracts=catalog)
    (out / "contract.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")
    # Execute independent expectations derived from the CSV and SDK rights
    # definitions against the actual TezzNative module on every platform.
    lines = ['import "core.providers"', '', 'fn main() -> int:']
    for op, (version, groups, grant) in sorted(service_calls.items()):
        for fn, value in (("minimum", version), ("extension", groups), ("rights", grant)):
            lines.append(f"  if core.providers.{fn}({op}) != {value}: ret {op}")
    lines.append("  ret 42")
    return "\n".join(lines) + "\n", dict(bindings=len(names), operations=len(service_calls),
                                      selectors=len(selectors), contracts=len(catalog))


def kernel_probes(out):
    """Build the existing native C dispatchers with their disposable providers."""
    result = {}
    for test in ("test_tezx_n7_services", "test_tezx_n8_gui"):
        source = OS / "scratch" / (test + ".c")
        exe = out / (test + ".exe")
        subprocess.run(["clang", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", source,
                        "-o", exe], check=True, cwd=out, timeout=60)
        run = subprocess.run([exe], check=True, text=True, capture_output=True, cwd=out, timeout=15)
        result[test] = dict(source=digest(source), output=run.stdout.splitlines())
        print("PASS", test, flush=True)
    return result


def check_guest(args, report, name, path, mode, output=b""):
    image = path.read_bytes()
    launch(image, args.guest, 42, output)
    report["guest"].append(dict(name=name, mode=mode, image=digest(path), output_hex=output.hex()))
    print("PASS guest", name, mode, flush=True)


def main():
    if not __debug__:
        raise SystemExit("Python assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("tezzc", "runtime-dir", "guest", "out"):
        cli.add_argument("--" + option, type=Path, required=True)
    cli.add_argument("--full", action="store_true", help="include each individual optimizer pass")
    args = cli.parse_args()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.guest = args.guest.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    sdk = args.out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                      TEZZ_PACKAGE_CACHE=str(args.out / "cache"))
    report = dict(passed=False, compiler=digest(args.tezzc), vm=digest(args.guest),
                  module=digest(sdk / "lib/core/providers.tn"), delivery=digest(sdk / "lib/media/delivery.tn"),
                  checks=0, runtimes={},
                  targets={t: {} for t in abi.TARGETS}, guest=[],
                  sdk={p.name: digest(p) for p in (SDK / "os").glob("*.tn")})
    try:
        for lib in ("tnrt.dll", "libtnrt-native.so"):
            report["runtimes"][lib] = digest(shutil.copyfile(args.runtime_dir / lib, sdk / "bin" / lib))
        generated, report["catalog"] = sdk_contract(args.out)
        report["contract"] = digest(args.out / "contract.json")
        print("PASS", report["catalog"], flush=True)
        report["host"] = kernel_probes(args.out)
        cases = {"catalog": generated, "portable": (HERE / "portable.tn").read_text(),
                 "delivery": (HERE / "delivery.tn").read_text()}
        for target, rows in report["targets"].items():
            for name, source in cases.items():
                row = rows[name] = abi.verify(args, target, (name, source, 42, b""))
                for mode, result in row["modes"].items():
                    assert "failure" not in result, (target, name, mode, result)
                    report["checks"] += 1
                print("PASS", target, name, flush=True)
        target = abi.n2.TARGET
        for name, row in report["targets"][target].items():
            for mode in ("default", "combined"):
                path = args.out / target / name / (mode + ".tezx")
                assert digest(path) == row["modes"][mode]["sha256"]
                check_guest(args, report, name, path, mode)
        for source, output in ((HERE / "console.tn", b""),
                               (OS / "scratch/tezx/n6/bindings.tn", b"N6 OK\n")):
            work = args.out / source.stem
            shutil.copytree(SDK / "os", work / "os")
            shutil.copyfile(source, work / "main.tn")
            for mode, flags in (("default", []), ("combined", ["--ir-opt=all", "--tezx-opt=all"])):
                path = work / (mode + ".tezx")
                abi.n2.run([args.tezzc, "buildexe", "main.tn", path.name, "--target",
                            target, "--verify", "--repro", *flags], work)
                check_guest(args, report, source.stem, path, mode, output)
        assert report["compiler"] == digest(args.tezzc) and report["vm"] == digest(args.guest)
        assert report["module"] == digest(ROOT / "TEZZ/lib/core/providers.tn")
        assert report["delivery"] == digest(ROOT / "TEZZ/lib/media/delivery.tn")
        report["passed"] = True
        print("T9 providers passed", report["checks"], "portable checks and", len(report["guest"]), "guest runs")
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
