"""Test HTTPS body streaming against isolated local TLS peers."""

import argparse
import os
from pathlib import Path
import socket
import ssl
import subprocess

from check_http1_stream import DATA, POST, read_chunk, read_head
from check_tls import ROOT, certificate
from check_websocket import connect_with_retry


def finish(process):
    stdout, stderr = process.communicate(timeout=8)
    assert process.returncode == 0, (process.returncode, stdout, stderr)


def server_case(command, out, env, context, mode):
    with socket.create_server(("127.0.0.1", 0)) as reserve:
        port = reserve.getsockname()[1]
    settings = dict(env, TN_HTTP1_MODE=mode, TN_HTTP1_PORT=str(port))
    with subprocess.Popen(command, env=settings, cwd=out, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True) as peer:
        try:
            with connect_with_retry(port, peer) as raw, context.wrap_socket(raw, server_hostname="localhost") as tls:
                if mode == "server-cancel":
                    tls.sendall(POST + b"Content-Length: 1\r\n\r\n")
                    finish(peer)
                    return
                tls.sendall(POST + b"Content-Length: 12\r\n\r\n" + DATA[:3])
                with tls.makefile("rb") as wire:
                    first, fields = read_head(wire)
                    assert first == b"HTTP/1.1 200 OK\r\n" and fields[b"transfer-encoding"] == b"chunked"
                    start = b""
                    while len(start) < 3:
                        part = read_chunk(wire)
                        assert part
                        start += part
                    assert start == DATA[:3]
                    tls.sendall(DATA[3:])
                    tail = b""
                    while part := read_chunk(wire):
                        tail += part
                    assert tail == DATA[3:]
                finish(peer)
        finally:
            if peer.poll() is None:
                peer.kill()


def client_case(command, out, env, context, mode):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(8)
        port = listener.getsockname()[1]
        settings = dict(env, TN_HTTP1_MODE=mode, TN_HTTP1_PORT=str(port))
        with subprocess.Popen(command, env=settings, cwd=out, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as peer:
            try:
                raw, _ = listener.accept()
                with raw:
                    raw.settimeout(5)
                    try:
                        tls = context.wrap_socket(raw, server_side=True)
                    except ssl.SSLError:
                        if mode not in ("client-untrusted", "client-name"):
                            raise
                    else:
                        with tls, tls.makefile("rb") as wire:
                            if mode in ("client-pin", "client-untrusted", "client-name"):
                                assert not wire.read(1)
                            else:
                                first, fields = read_head(wire)
                                assert first == b"POST /echo HTTP/1.1\r\n" and fields[b"content-length"] == b"4"
                                assert wire.read(4) == DATA[:4]
                                tls.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\n")
                                if mode != "client-timeout":
                                    tls.sendall(DATA[:4][::-1])
                                finish(peer)
                                return
                finish(peer)
            finally:
                if peer.poll() is None:
                    peer.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--client-only", action="store_true", help="test SDKs without a TLS listener provider")
    parser.add_argument("--fixture", type=Path, default=Path(__file__).parent / "support/http1_tls.tn")
    args = parser.parse_args()
    compiler, out, source = args.compiler.resolve(), args.out.resolve(), args.fixture.resolve()
    out.mkdir(parents=True, exist_ok=True)
    key, cert, pin = certificate(out, "localhost")
    trust = out / "empty-trust"
    trust.mkdir(exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1",
               TN_HTTP1_CERT=str(cert), TN_HTTP1_KEY=str(key), SSL_CERT_DIR=str(trust))
    env.pop("TEZZ_TLS_SELF_SIGNED_SHA256", None)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key)
    client = ssl.create_default_context(cafile=str(cert))
    executable = out / ("https-stream.exe" if os.name == "nt" else "https-stream")
    subprocess.run([compiler, "buildexe", source, executable, "--verify"], env=env, cwd=out, check=True, timeout=35)
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        if not args.client_only:
            for mode in ("server-relay", "server-cancel"):
                server_case(command, out, env, client, mode)
        client_case(command, out, dict(env, SSL_CERT_FILE=str(trust / "missing.pem"), TN_HTTP1_PIN=""),
                    server, "client-untrusted")
        trusted = dict(env, SSL_CERT_FILE=str(cert))
        if os.name == "nt":
            trusted["TEZZ_TLS_SELF_SIGNED_SHA256"] = pin
        for mode in ("client-ok", "client-timeout", "client-pin", "client-name"):
            selected_pin = "0" * 64 if mode == "client-pin" else pin
            client_case(command, out, dict(trusted, TN_HTTP1_PIN=selected_pin), server, mode)
        roles = "client" if args.client_only else "client and server"
        print(f"PASS {backend} HTTPS streaming and TLS policy ({roles})", flush=True)


if __name__ == "__main__":
    main()
