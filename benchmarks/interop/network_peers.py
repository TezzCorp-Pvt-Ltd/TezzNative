"""Run the independent network peer suites against a matching installed SDK."""
import argparse
from pathlib import Path
import os
import subprocess
import sys

PEERS = Path(__file__).resolve().parents[2] / "TEZZ/tests/regression/net"
BASE = ("http1_tls", "http1_stream", "websocket", "tls")
PROVIDERS = ("http_versions", "http_client_stream", "websocket_client_versioned",
             "http_listeners", "http_request_stream", "http_response_stream", "websocket_stream")


def audit_reports(folder, platform):
    """Require the Phase 3 cases in each backend, counting each named case once."""
    required = {
        "http1_tls": 1, "http1_stream": 1, "websocket": 16,
        "tls": 21 if platform == "windows" else 19,
        "http_versions": 25, "http_client_stream": 12, "websocket_client_versioned": 16,
        "http_listeners": 4, "http_request_stream": 2, "http_response_stream": 2,
        "websocket_stream": 2,
    }
    identity = {"trusted", "untrusted", "wrong_dns", "wrong_ip", "pin", "bad_pin"}
    if platform == "windows":
        identity.update({"wrong_leaf", "malformed_leaf"})
    recovery = {f"HTTP/{version} recover-{failure}" for version in (2, 3)
                for failure in ("pin", "limit", "timeout")}
    total = 0
    for name in BASE + PROVIDERS:
        path = folder / (name + ".log")
        seen = {backend: set() for backend in ("bc", "ir", "native")}
        if name == "http_listeners":
            seen["standalone"] = set()
        for line in path.read_text(encoding="utf8").splitlines():
            if line.startswith(("FAIL", "SKIP", "Traceback (")):
                raise ValueError(f"{path}: {line}")
            if not line.startswith("PASS "):
                continue
            _, backend, case = line.split(maxsplit=2)
            if name == "tls":
                # The exit code and duration aren't part of the case identity.
                case, code, _ = case.split()
                if code != "0":
                    raise ValueError(f"{path}: {line}")
            if backend not in seen or case in seen[backend]:
                raise ValueError(f"{path}: unexpected or duplicate report: {line}")
            seen[backend].add(case)
        for backend, cases in seen.items():
            minimum = 3 if backend == "standalone" else required[name]
            expected = {"tls": identity, "http_versions": recovery}.get(name, set())
            if expected - cases:
                raise ValueError(f"{path}: {backend} missing {sorted(expected - cases)}")
            if len(cases) < minimum:
                raise ValueError(f"{path}: {backend} only reported {len(cases)} of {minimum} cases")
            total += len(cases)
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sdk", type=Path)
    source.add_argument("--audit-logs", choices=("windows", "linux"),
                        help="check full peer logs in --out without launching programs")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--client-tls-only", action="store_true",
                        help="run only base suites on SDKs without listener or HTTP/2 and HTTP/3 providers")
    parser.add_argument("--only", nargs="+", choices=BASE + PROVIDERS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("peer checks require Python assertions enabled")
    if args.audit_logs:
        if args.only or args.client_tls_only:
            parser.error("an audit requires the complete provider suite")
        print("Verified reports:", audit_reports(args.out, args.audit_logs))
        return 0
    sdk = args.sdk.resolve()
    compiler = sdk / "bin" / ("tezzc.exe" if os.name == "nt" else "tezzc")
    if not compiler.is_file() or not (sdk / "lib/net.tn").is_file():
        parser.error("expected a complete SDK with bin/tezzc and lib/net.tn")
    suites = BASE if args.client_tls_only else BASE + PROVIDERS
    if args.only:
        if not set(args.only).issubset(suites):
            parser.error("provider tests cannot run in client TLS only mode")
        suites = args.only
    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    for name in suites:
        command = [sys.executable, str(PEERS / f"check_{name}.py"), "--sdk", str(sdk),
                   "--compiler", str(compiler), "--out", str(args.out / name)]
        if name == "http1_tls" and args.client_tls_only:
            command.append("--client-only")
        if name == "http_versions":
            command.append("--require-bundled")
        log = args.out / (name + ".log")
        with log.open("wb") as output:
            try:
                result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, timeout=480)
                ok = result.returncode == 0
            except subprocess.TimeoutExpired:
                ok = False
        lines = log.read_text(encoding="utf8", errors="replace").splitlines()
        passed = sum(line.startswith("PASS ") for line in lines)
        if not ok or not passed:
            failed.append(name)
            print("FAIL", name, *lines[-8:], sep="\n", flush=True)
        else:
            print("PASS", name, passed, flush=True)
    if not failed and not args.only and not args.client_tls_only and sys.platform in ("win32", "linux"):
        platform = "windows" if os.name == "nt" else "linux"
        print("Verified reports:", audit_reports(args.out, platform))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
