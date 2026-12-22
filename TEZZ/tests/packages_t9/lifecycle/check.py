"""Compile the native TEZZFS installer and supervisor against private RAM fixtures."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import monotonic

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OS = ROOT / "TEZZ-OS"
sys.path[:0] = [str(OS / "scratch"), str(OS / "tools")]
import tezx_policy
from tezsdk import package, project
from tezx_examples import N9_EXAMPLES
from vfs_host import prepare


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stage(packages, work):
    # Import only the known fixture set. Never follow a filename from a
    # package or allow fixture contents to choose a publisher on a live OS.
    files = ["policy.json", "preview.public", "textfind.public"]
    for app, *_ in N9_EXAMPLES:
        files.extend([app + ".tez", app + ".upgrade.tez"])
    for name in files:
        source = packages / name
        project.regular(source)
        if source.stat().st_size > 262144:
            raise ValueError("T9 RAM fixture too large: " + name)
        shutil.copyfile(source, work / name)
    policy = work / "policy.json"
    header = tezx_policy.render(policy, n9_preview_build=100)
    (work / "tezx_grants.h").write_text(header, encoding="ascii")
    result = {}
    for row in json.loads(policy.read_bytes())["publishers"]:
        app = row["id"]
        result[app] = {}
        for suffix, version in ((".tez", "1.0.0"), (".upgrade.tez", "1.0.1")):
            path = work / (app + suffix)
            info = package.verify(path.read_bytes(), work / row["public"], app,
                                  os_version="0.1.39", os_build=100)
            assert info["role"] == row["role"] and info["rights"] == row["rights"]
            assert info["app_version"] == version, (app, info)
            if version == "1.0.1":
                assert info["resources"], "upgrade must exercise resource integrity"
            result[app][version] = dict(bytes=path.stat().st_size, sha256=digest(path))
    return result


def command(args, work):
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"),
               TEZZ_SDK_ROOT=str(ROOT), TEZZ_SDK_DIR=str(ROOT))
    result = subprocess.run(args, cwd=work, check=False, capture_output=True, text=True,
                            timeout=150, env=env)
    if result.returncode or result.stderr:
        print(result.stdout, result.stderr, file=sys.stderr)
    result.check_returncode()
    return result.stdout.strip()


def compile_store(work, cc, test):
    prepare(work, disk=True)
    for module in ["native_store", "tez_manifest", "service_supervisor"]:
        path = "lib/" + module + ".tn"
        shutil.copyfile(OS / path, work / path)
    if test == "signed":
        shutil.copyfile(HERE / "signed.tn", work / "test.tn")
    elif test == "supervisor":
        (work / "os").mkdir()
        for module in ["abi", "service", "gui"]:
            path = "os/" + module + ".tn"
            shutil.copyfile(OS / "sdk/v1" / path, work / path)
        reminder = (OS / "apps/reminder/native/main.tn").read_bytes()
        harness = (OS / "scratch/test_tezx_n8_supervisor.tn").read_bytes()
        (work / "test.tn").write_bytes(reminder + b"\n" + harness)
    else:
        shutil.copyfile(OS / "scratch/test_tezx_n7_store.tn", work / "test.tn")
    command([cc, "buildir", "test.tn", "test.c", "--target", "hosted-c", "--freestanding"], work)
    return {p.stem: digest(p) for p in sorted((work / "lib").glob("*.tn"))}


def build_bridge(work):
    # Build the existing kernel bridge with the disposable grant table in
    # this directory even if another build has generated a header elsewhere.
    shutil.copyfile(OS / "kernel/tezx_package.h", work / "tezx_package.h")
    vendor = OS / "vendor/bearssl"
    src = vendor / "src"
    files = [src / "hash/sha2small.c", src / "ec/ec_prime_i31.c",
             src / "ec/ecdsa_i31_bits.c", src / "ec/ecdsa_i31_vrfy_raw.c"]
    for pattern in ("ec/ec_secp*.c", "int/*.c", "codec/*.c"):
        files.extend(sorted(src.glob(pattern)))
    flags = ["-DBR_RDRAND=0", "-DBR_AES_X86NI=0", "-DBR_SSE2=0",
             "-I" + str(vendor / "inc"), "-I" + str(src)]
    command(["clang", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", *flags,
             "-I.", "-I" + str(OS / "scratch"), "-I" + str(OS / "kernel"),
             "-c", HERE / "bridge.c", "-o", "bridge.o"], work)
    return ["bridge.o", *flags, *files]


def exercise(work, args, test):
    begin = monotonic()
    work.mkdir()
    evidence = {}
    if test == "signed":
        evidence["packages"] = stage(args.packages, work)
        evidence["grants_sha256"] = digest(work / "tezx_grants.h")
        sources = build_bridge(work)
    else:
        source = "test_tezx_n7_store.c" if test == "faults" else "test_tezx_n8_supervisor.c"
        sources = [OS / "scratch" / source]
    evidence["modules"] = compile_store(work, args.tezzc, test)
    evidence["program_sha256"] = digest(work / "test.tn")
    exe = work / "fixture.exe"
    command(["clang", "-O2", "-DTEST_NATIVE_HOME", "test.c", *sources,
             OS / "scratch/bench_tezzfs.c", "-o", exe], work)
    lines = command([exe], work)
    if test == "signed":
        match = re.fullmatch(r"T9 checks=(\d+) calculator=(\d+) reminder=(\d+) textfind=(\d+)", lines)
        assert match, lines
        checks, calc, reminder, find = map(int, match.groups())
        assert checks > 0 and (calc, reminder, find) == (3, 8, 3), lines
        evidence["kernel_verifications"] = checks
        evidence["admissions"] = dict(calculator=calc, reminder=reminder, textfind=find)
    elif test == "faults":
        cuts = re.findall(r"^PASS op (\d+): (\d+) interrupted writes/flushes", lines, re.M)
        assert [op for op, _ in cuts] == ["1", "1", "12", "3"], lines
        counts = [int(n) for _, n in cuts]
        assert all(n >= 4 for n in counts)
        evidence.update(cuts=dict(zip(("install", "upgrade", "rollback", "remove"), counts)))
    print("PASS", test, evidence.get("cuts", lines), flush=True)
    return dict(evidence, passed=True, seconds=round(monotonic()-begin, 3))


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("tezzc", "out", "packages"):
        cli.add_argument("--" + flag, type=Path, required=True)
    args = cli.parse_args()
    args.tezzc = args.tezzc.resolve(strict=True)
    args.packages = args.packages.resolve(strict=True)
    args.out = args.out.resolve()
    args.out.mkdir(parents=True)
    report = dict(passed=False, compiler=digest(args.tezzc), fixtures={}, providers={})
    try:
        report["sources"] = {p.name: digest(p) for p in (HERE / "signed.tn", HERE / "bridge.c", Path(__file__))}
        report["clang"] = command(["clang", "--version"], args.out).splitlines()[0]
        for path in ("kernel/tezx_package.h", "kernel/tez2_verify.h", "kernel/tezx_image.h",
                     "scratch/test_tezx_n7_store.c", "scratch/test_tezx_n7_store.tn",
                     "scratch/test_tezx_n8_supervisor.c", "scratch/test_tezx_n8_supervisor.tn",
                     "scratch/bench_tezzfs.c", "scratch/vfs_host.py", "tools/tezx_policy.py",
                     "apps/reminder/native/main.tn"):
            report["providers"][path] = digest(OS / path)
        for name in ("signed", "faults", "supervisor"):
            report["fixtures"][name] = exercise(args.out / name, args, name)
        report["passed"] = True
    finally:
        (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
