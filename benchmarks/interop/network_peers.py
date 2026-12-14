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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--client-tls-only", action="store_true",
                        help="run only base suites on SDKs without listener or HTTP/2 and HTTP/3 providers")
    parser.add_argument("--only", nargs="+", choices=BASE + PROVIDERS)
    args = parser.parse_args()
    if not __debug__:
        parser.error("peer checks require Python assertions enabled")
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
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
