"""Build and exercise the two supported host bridges in a fresh directory."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = ROOT / "TEZZ/lib/core/providers.tn"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def run(work, *args):
    proc = subprocess.run(args, cwd=work, capture_output=True, timeout=150)
    if proc.returncode:
        sys.stderr.buffer.write(proc.stdout + proc.stderr)
        proc.check_returncode()
    return proc.stdout.decode("utf8", errors="replace")


def build(work, compiler):
    work.mkdir()
    shutil.copyfile(SOURCE, work / SOURCE.name)
    run(work, compiler, "cheader", SOURCE.name, "providers.h", "--emit-native",
        "providers.c", "--freestanding")
    run(work, compiler, "abidump", SOURCE.name, "providers.tnx", "--freestanding")
    run(work, "clang", "-std=c11", "-O2", "-c", "providers.c", "-o", "providers.o")
    run(work, "llvm-ar", "rcsD", "libproviders.a", "providers.o")
    assert run(work, "llvm-ar", "t", "libproviders.a").splitlines() == ["providers.o"]
    run(work, compiler, "pyext", SOURCE.name, "ext", "--module", "tn_providers",
        "--emit-native", "--freestanding")
    files = ("providers.h", "providers.c", "providers.tnx", "providers.o", "libproviders.a",
             "ext/pyext_manifest.tnx", "ext/tn_providers.h", "ext/tn_providers_pyext.c",
             "ext/tn_providers_native.c", "ext/setup.py")
    return {f: digest(work / f) for f in files}


def c_client(work):
    abi = json.loads((work / "providers.tnx").read_text())
    assert abi["schema"] == "tezznative.abi.v1"
    session, = abi["structs"]
    assert (session["name"], session["size"], session["align"]) == ("ProviderSession", 48, 8)
    assert [f["off"] for f in session["fields"]] == [0, 8, 16, 24, 32, *range(40, 47)]
    assert len(abi["fns"]) == 10 and not abi["globals"]
    # Resolve all generated symbols solely through the archive.
    run(work, "clang", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I.",
        HERE / "caller.c", "libproviders.a", "-o", "caller.exe")
    output = run(work, work / "caller.exe")
    return [list(map(int, line.split())) for line in output.splitlines()]


def py_client(work):
    manifest = dict(line.split("=", 1) for line in (work / "pyext_manifest.tnx").read_text().splitlines())
    assert manifest["schema"] == "tezznative.pyext.v1"
    assert manifest["wrapped"] == "8" and manifest["skipped"] == "2"
    for name in ("preflight", "validate"):
        assert manifest["fn." + name].startswith("skipped reason=unsupported parameter 1")
    run(work, sys.executable, "-B", "setup.py", "build_ext", "--inplace")
    extension = work / ("tn_providers" + sysconfig.get_config_var("EXT_SUFFIX"))
    assert extension.is_file()
    output = run(work, sys.executable, "-I", "-B", HERE / "pyclient.py", extension)
    return json.loads(output), extension.name


def main():
    if not __debug__ or sys.implementation.name != "cpython":
        raise SystemExit("Use CPython with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--tezzc", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    os.environ.update(TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT),
                      TEZZ_PACKAGE_CACHE=str(out / "cache"), TEZZ_PY_ABI3="0")
    for key in ("TEZZ_NATIVE_OBJECTS", "TEZZ_NATIVE_LIBRARIES", "TEZZ_NATIVE_LIBRARY_DIRS",
                "TEZZ_NATIVE_RUNTIME_FILES", "PYTHONOPTIMIZE"):
        os.environ.pop(key, None)
    report = dict(passed=False, compiler=digest(compiler), source=digest(SOURCE),
                  clang=run(out, "clang", "--version").splitlines()[0],
                  c_target=run(out, "clang", "-dumpmachine").strip(),
                  python_version=sys.version.split()[0], python_platform=sysconfig.get_platform())
    try:
        work = out / "first"
        files = report["artifacts"] = build(work, compiler)
        replay = build(out / "repeat", compiler)
        assert files == replay, [name for name in files if files[name] != replay[name]]
        report["archive_bytes"] = (work / "libproviders.a").stat().st_size
        expected = c_client(work)
        assert [row[0] for row in expected] == list(range(43))
        observed, report["extension"] = py_client(work / "ext")
        assert expected == observed
        assert digest(SOURCE) == report["source"] and digest(compiler) == report["compiler"]
        report.update(passed=True, session_bytes=48, compared=len(expected), wrapped=8,
                      skipped=["preflight", "validate"])
        print("PASS", report["c_target"], "static archive", report["archive_bytes"], "bytes")
        print("PASS", report["extension"], len(observed), "operation values agree with C")
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
