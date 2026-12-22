"""Assemble the private, host-specific T10 SDK and disposable installer."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
OS = ROOT / "TEZZ-OS"
TESTS = ROOT / "TEZZ/tests"
SDK = TESTS / "developer_t10/sdk"
T9 = TESTS / "packages_t9"
sys.path.insert(0, str(OS / "scratch"))
from stage_tezx_sdk import stage
from vfs_host import prepare


def installer(cc, dest):
    """Build the host fixture once. A developer only needs the resulting program."""
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepare(work, disk=True)
        for name in ("native_store", "tez_manifest", "service_supervisor"):
            shutil.copyfile(OS / f"lib/{name}.tn", work / f"lib/{name}.tn")
        shutil.copyfile(SDK / "install.tn", work / "test.tn")
        env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(ROOT),
                   TEZZ_SDK_DIR=str(ROOT), TEZZ_PACKAGE_CACHE=str(work / "cache"))
        subprocess.run([cc, "buildir", "test.tn", "test.c", "--target", "hosted-c", "--freestanding"],
                       cwd=work, check=True, timeout=120, env=env)
        # Resolve the fixture header locally, even if the checkout has another grant table.
        shutil.copyfile(OS / "kernel/tezx_package.h", work / "tezx_package.h")
        shutil.copyfile(SDK / "tezx_grants.h", work / "tezx_grants.h")
        vendor = OS / "vendor/bearssl"
        src = vendor / "src"
        files = [src / "hash/sha2small.c", src / "ec/ec_prime_i31.c",
                 src / "ec/ecdsa_i31_bits.c", src / "ec/ecdsa_i31_vrfy_raw.c"]
        for pattern in ("ec/ec_secp*.c", "int/*.c", "codec/*.c"):
            files += sorted(src.glob(pattern))
        subprocess.run(["clang", "-O2", "-DTEST_NATIVE_HOME", "-DBR_RDRAND=0", "-DBR_AES_X86NI=0",
                        "-DBR_SSE2=0", "-I.", "-I" + str(T9 / "lifecycle"),
                        "-I" + str(OS / "scratch"), "-I" + str(OS / "kernel"),
                        "-I" + str(vendor / "inc"), "-I" + str(src), "test.c", SDK / "installer.c",
                        OS / "scratch/bench_tezzfs.c", *files, "-o", dest],
                       cwd=work, check=True, timeout=180)


def assemble(cc, vm, dest):
    if dest.exists() or dest.is_symlink():
        raise ValueError("choose a fresh output directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp) / "sdk"
        stage(root, cc, vm)
        installer(cc, root / "bin" / ("tezzstore.exe" if os.name == "nt" else "tezzstore"))
        files = {"tools/" + name: ROOT / "tools" / name for name in
                 ("tezx_dev.py", "tezx_cache.py", "tezx_static.py", "tezx_packages.py", "tezx_trace.py")}
        files.update({"tools/probe.tn": TESTS / "developer_t10/trace/probe.tn",
                      "tools/replay.py": SDK / "check.py",
                      "README.md": SDK / "README.md", "LICENSE.txt": ROOT / "LICENSE.txt",
                      "docs/BearSSL.txt": OS / "vendor/bearssl/LICENSE.txt",
                      "docs/providers.csv": T9 / "providers/contract.csv",
                      "sdk/v1/library/lib/core/providers.tn": ROOT / "TEZZ/lib/core/providers.tn",
                      "sdk/v1/library/main.tn": T9 / "static/service.tn"})
        for name in ("worker", "arithmetic", "fault", "service", "gui"):
            files[f"sdk/v1/examples/{name}.tn"] = SDK / (name + ".tn")
        for name, source in files.items():
            if source.is_symlink() or not source.is_file():
                raise ValueError("missing input " + name)
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, path)
        spec = json.loads((T9 / "static/library.json").read_bytes())
        spec["modules"] = {"core.providers": spec["modules"]["core.providers"]}
        spec["name"] = "local.providers"
        (root / "version.json").write_bytes(b'{"version":"1.0.0","channel":"private"}\n')
        # Resolve this SDK on a machine without a parent TezzNative checkout.
        (root / "lib").mkdir()
        (root / "lib/README.md").write_text(
            "The private SDK stages versioned project bindings from sdk/v1/os.\n", encoding="ascii")
        (root / "sdk/v1/library/tezz.mod").write_bytes(
            b"name = consumer\nversion = 1.0.0\nmodule_root = lib\nsdk_version = 1.0.0\n")
        (root / "sdk/v1/library/library.json").write_bytes((json.dumps(spec, indent=2) + "\n").encode())
        manifest = root / "SHA256SUMS"
        lines = [f"{sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}\n"
                 for p in sorted(root.rglob("*")) if p.is_file() and p != manifest]
        manifest.write_bytes("".join(lines).encode("utf-8"))
        root.rename(dest)
        return dict(files=len(lines), manifest=sha256((dest / "SHA256SUMS").read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("tezzc", "vm", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(assemble(args.tezzc.resolve(strict=True), args.vm.resolve(strict=True),
                              args.out.absolute())))
