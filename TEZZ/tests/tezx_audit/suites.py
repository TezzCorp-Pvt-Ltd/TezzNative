"""Run the existing TEZX lowering, image readers and N3 oracles twice, offline.

Use an unused output directory on a filesystem accessible to the x86-64
runner (WSL on Windows). Each pass gets its own compiler output directory.
No installer, signer, SDK VM or physical device is involved.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import traceback

ROOT = Path(__file__).resolve().parents[3]
OS = ROOT / "TEZZ-OS"
SCRATCH = OS / "scratch"
DOC = OS / "docs/tezx"
LOWER = ROOT / "TEZZC/tests/tezx_lowering.c"
EMITTER = ROOT / "TEZZC/src/ir_x64_tezx.c"
N3 = SCRATCH / "test_tezx_n3.py"
N10 = SCRATCH / "test_tezx_n10_sdk.py"
FIXTURES = DOC / "n10-sdk-fixtures-v1.json"
EXE = ".exe" if os.name == "nt" else ""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def hashes():
    paths = [Path(__file__).resolve(), LOWER, EMITTER, EMITTER.with_name("ir_x64_emit.h"),
             *sorted((ROOT / "TEZZC/include").glob("*.h")), N3, N10, FIXTURES,
             SCRATCH / "test_tezx_n1.py", SCRATCH / "test_tezx_n2.py",
             SCRATCH / "tezx/reader.py", SCRATCH / "tezx/n4/validator.c",
             OS / "kernel/tezx_image.h", OS / "tools/tezsdk/image.py",
             DOC / "hello.hex", DOC / "contract-v1.json"]
    for folder in ("n2", "n3"):
        paths.extend(p for p in sorted((SCRATCH / "tezx" / folder).glob("*"))
                     if p.suffix in {".S", ".tn"})
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in paths if p.is_file()}


def run(work, cmd, commands):
    args = list(map(str, cmd))
    commands.append(args)
    log = work / f"command-{len(commands)}.log"
    with log.open("wb") as f:
        proc = subprocess.run(args, cwd=work, stdout=f, stderr=subprocess.STDOUT,
                              timeout=600)
    if proc.returncode:
        raise RuntimeError(f"exit {proc.returncode}, see {log.name}\n"
                           + log.read_bytes()[-1500:].decode("utf-8", "replace"))
    return log


def lowering(work, compiler, commands):
    exe = work / ("lowering" + EXE)
    run(work, ["clang", "-std=c11", "-O2", "-I", ROOT / "TEZZC/include",
               LOWER, EMITTER, "-o", exe], commands)
    log = run(work, [exe], commands)
    # A successful run includes expected diagnostics from the malformed IR tests.
    source = LOWER.read_text(encoding="utf-8")
    names = re.findall(r'failed\s*\+=\s*check\("([^"]+)"', source)
    changes = len(re.findall(r'failed\s*(?:\+)?=\s*changes\(', source))
    assert len(names) == 13 and changes == 13, "review the C case inventory"
    return dict(ir_cases=names, modes=["scalar", "all+sse2"], emission_checks=changes,
                diagnostics_sha256=digest(log))


def readers(work, compiler, commands):
    # Reuse only the SDK's three-way reader comparison. The rest of the N10
    # release suite requires a staged SDK, guest ISO and publisher fixtures.
    sys.path.insert(0, str(SCRATCH))
    import test_tezx_n10_sdk as sdk
    assert Path(sdk.__file__).resolve() == N10
    sdk.COMPILER = compiler
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    env = os.environ.copy()
    for key in ("TEZZC", "TEZZOS_SDK_VM", "TEZZ_SDK_ROOT", "PYTHONPATH"):
        env.pop(key, None)

    def record(args, **kwargs):
        commands.append(list(map(str, args)))
        return subprocess.run(args, **kwargs)

    sdk.run = record
    outcomes = sdk.check_images(work, "clang", fixtures, env)
    assert len(outcomes) == 26 and list(outcomes.values()).count("OK") == 3
    return dict(profile=fixtures["profile"], images=outcomes)


def differential(work, compiler, commands):
    run(work, [sys.executable, "-B", N3, "--tezzc", compiler, "--trials", "3",
               "--out", work], commands)
    data = json.loads((work / "measurements.json").read_text(encoding="utf-8"))
    assert len(data["programs"]) == 9 and len(data["modes"]) == 9
    assert data["compiler_sha256"] == digest(compiler)
    # Compare deterministic outputs and image sizes. Raw timings stay in the
    # upstream report so wall clock jitter cannot mask a real inconsistency.
    for case in data["measurements"].values():
        for row in case["modes"].values():
            for key in ("compiler_ns", "app_ns", "median_compiler_ns", "median_app_ns"):
                del row[key]
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("run with Python assertions enabled")
    compiler = args.tezzc.resolve()
    if not compiler.is_file():
        parser.error("compiler file missing")
    out = args.out.resolve()
    if (out / "run-1").exists() or (out / "run-2").exists() or (out / "report.json").exists():
        parser.error("use a fresh output directory")
    sys.dont_write_bytecode = True
    report = dict(compiler=str(compiler), compiler_sha256=digest(compiler),
                  host=[platform.system(), platform.machine()], python=platform.python_version(),
                  inputs=hashes(), runs=[])
    available = {name: shutil.which(name) for name in ("clang", "ld.lld")}
    report["tools"] = {k: dict(path=p, sha256=digest(Path(p))) if p else None
                       for k, p in available.items()}
    for index in (1, 2):
        results = {}
        report["runs"].append(results)
        for suite in (lowering, readers, differential):
            name = suite.__name__
            work = out / f"run-{index}" / name
            work.mkdir(parents=True)
            commands = []
            result = results[name] = dict(commands=commands)
            try:
                if not available["clang"] or (suite is differential and not available["ld.lld"]):
                    raise FileNotFoundError("required compiler or linker missing")
                if suite is not lowering and not SCRATCH.is_dir():
                    raise FileNotFoundError("TEZZ-OS/scratch checkout missing")
                result.update(evidence=suite(work, compiler, commands), status="pass")
            except FileNotFoundError as exc:
                result.update(status="skip", reason=str(exc))
            except Exception:
                result.update(status="fail", reason=traceback.format_exc())
            print(index, name, result["status"], result.get("reason", ""), flush=True)
    first, second = report["runs"]
    report["inputs_unchanged"] = report["inputs"] == hashes() and report["compiler_sha256"] == digest(compiler)
    report["reproduced"] = {k: first[k]["status"] == second[k]["status"] == "pass"
                            and first[k]["evidence"] == second[k]["evidence"] for k in first}
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["inputs_unchanged"] and all(report["reproduced"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
