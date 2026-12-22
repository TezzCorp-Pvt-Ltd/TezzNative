"""Build ARM64 Linux clients on Windows and run both loopback suites under WSL."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import ssl
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CASES = ("host", "ws_host")
RUNTIME = "libtnrt-native.so"


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def run_wsl(out, phase):
    subprocess.run(["wsl.exe", "--exec", "python3", "-B", (HERE / "check_wsl.py").relative_to(ROOT).as_posix(),
                    "--out", out.relative_to(ROOT).as_posix(), "--phase", phase],
                   cwd=ROOT, check=True, timeout=240)


def build_runtime(out):
    # Only export the symbols exercised here. Section GC discards desktop
    # dependencies. This is intentionally not a distributable SDK runtime.
    exports = """tn_arg tn_args_count tn_atomic_compare_exchange tn_atomic_load
                 tn_native_free tn_native_malloc tn_text_parse tn_time_monotonic_ns
                 tn_net_close tn_net_recv_ready tn_net_resolve tn_net_send_ready
                 tn_net_set_blocking tn_net_tcp_connect tn_tls_close tn_tls_connect_peer
                 tn_tls_io_timeout tn_tls_last_error tn_ws_connect tn_ws_disconnect
                 tn_ws_receive tn_ws_send"""
    (out / "runtime.map").write_text("{ global: " + "; ".join(exports.split()) + "; local: *; };\n")
    base = ROOT / "TEZZC"
    sources = ("src/tnrt.c", "src/security.c", "src/decimal.c", "src/host_locale.c",
               "runtime/native_alloc.c", "runtime/args.c")
    subprocess.run(["gcc", "-std=gnu11", "-shared", "-O2", "-fPIC", "-ffunction-sections",
                    "-fdata-sections", "-DTN_TLS_OPENSSL=1", "-I", base / "include",
                    "-Wl,-z,defs,--gc-sections,--version-script=runtime.map",
                    *(base / src for src in sources), "-lm", "-ldl", "-pthread", "-lssl", "-lcrypto",
                    "-o", out / "sdk/bin" / RUNTIME],
                   cwd=out, env=dict(os.environ, TMPDIR=str(out)), check=True, timeout=180)


def build_clients(out, compiler, combined):
    sdk = out / "sdk"
    out.mkdir(parents=True, exist_ok=False)
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    run_wsl(out, "runtime")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_PACKAGE_CACHE=str(out / "cache"))
    runtime = digest(sdk / "bin" / RUNTIME)
    builds = {}
    for case in CASES:
        folder = out / case
        folder.mkdir()
        client = folder / "client"
        subprocess.run([compiler, "buildexe", HERE / case / "client.tn", client, "--target",
                        "linux-arm64", "--verify", "--repro", *(["--ir-opt=all"] if combined else [])],
                       env=env, cwd=folder, check=True, timeout=60)
        assert digest(folder / RUNTIME) == runtime
        builds[case] = digest(client)
    details = dict(target="linux-arm64", combined=combined, compiler=digest(compiler),
                   runtime=runtime, clients=builds)
    (out / "build.json").write_text(json.dumps(details, indent=2) + "\n")
    run_wsl(out, "exercise")


def exercise(out):
    from host.check import exercise as http
    from ws_host.check import exercise as ws

    details = json.loads((out / "build.json").read_text())
    details.update(openssl=ssl.OPENSSL_VERSION, checks={})
    for case, suite in zip(CASES, (http, ws)):
        folder = out / case
        client = folder / "client"
        assert digest(client) == details["clients"][case]
        assert digest(folder / RUNTIME) == details["runtime"]
        env = dict(os.environ, LD_LIBRARY_PATH=str(folder))
        for name in ("TEZZ_TLS_SELF_SIGNED_SHA256", "SSL_CERT_FILE", "SSL_CERT_DIR"):
            env.pop(name, None)
        suite(client, env, folder)
        details["checks"][case] = len(json.loads((folder / "report.json").read_text()))
    (out / "report.json").write_text(json.dumps(details, indent=2) + "\n")
    print(f"T6 WSL Linux ARM64 checks passed: {sum(details['checks'].values())}")


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path)
    parser.add_argument("--out", required=True, type=Path, help="fresh directory below build/t6")
    parser.add_argument("--combined", action="store_true")
    parser.add_argument("--phase", choices=("runtime", "exercise"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    out = args.out.resolve()
    if (ROOT / "build/t6").resolve() not in out.parents:
        parser.error("choose an output directory under build/t6 on the shared filesystem")
    if os.name == "nt" and args.tezzc and not args.phase:
        build_clients(out, args.tezzc.resolve(strict=True), args.combined)
    elif platform.system() == "Linux" and platform.machine() == "aarch64" and args.phase:
        (build_runtime if args.phase == "runtime" else exercise)(out)
    else:
        parser.error("launch on Windows with --tezzc and use an ARM64 WSL distribution")


if __name__ == "__main__":
    main()
