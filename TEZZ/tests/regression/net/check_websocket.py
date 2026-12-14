"""Interoperate with a local WebSocket peer in each TezzNative execution mode."""

import argparse
import base64
import contextlib
import hashlib
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import time
import zlib

from check_tls import ROOT, certificate, run

GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
KEY = b"dGhlIHNhbXBsZSBub25jZQ=="
DEFLATE = b"permessage-deflate; client_no_context_takeover; server_no_context_takeover"
DEFLATE_TAIL = b"\0\0\xff\xff"


def exact(peer, length):
    result = bytearray()
    while len(result) < length:
        block = peer.recv(length - len(result))
        if not block:
            raise EOFError(result)
        result.extend(block)
    return bytes(result)


def headers(peer):
    raw = bytearray()
    while not raw.endswith(b"\r\n\r\n"):
        raw.extend(exact(peer, 1))
        assert len(raw) <= 65536
    start, *fields = bytes(raw).split(b"\r\n")
    return start, dict((name.lower(), value.strip()) for field in fields if field
                       for name, value in (field.split(b":", 1),))


def frame(opcode, payload, masked, final=True, compressed=False):
    length = len(payload)
    first = opcode | (128 if final else 0) | (64 if compressed else 0)
    second = 128 if masked else 0
    if length < 126:
        header = bytes((first, second | length))
    elif length <= 65535:
        header = bytes((first, second | 126)) + struct.pack("!H", length)
    else:
        header = bytes((first, second | 127)) + struct.pack("!Q", length)
    if not masked:
        return header + payload
    key = os.urandom(4)
    return header + key + bytes(value ^ key[i % 4] for i, value in enumerate(payload))


def read_frame(peer, masked, compressed=False):
    first, second = exact(peer, 2)
    assert (first & 240) == (192 if compressed else 128) and bool(second & 128) == masked
    length = second & 127
    if length == 126:
        length = struct.unpack("!H", exact(peer, 2))[0]
    elif length == 127:
        length = struct.unpack("!Q", exact(peer, 8))[0]
    key = exact(peer, 4) if masked else b"\0" * 4
    payload = exact(peer, length)
    data = bytes(value ^ key[i % 4] for i, value in enumerate(payload))
    if compressed:
        data = zlib.decompressobj(wbits=-15).decompress(data + DEFLATE_TAIL)
    return first & 15, data


def deflate(payload):
    compressor = zlib.compressobj(wbits=-15)
    data = compressor.compress(payload) + compressor.flush(zlib.Z_SYNC_FLUSH)
    assert data.endswith(DEFLATE_TAIL)
    return data[:-len(DEFLATE_TAIL)]


def exchange(peer, masked, initial=b"", compressed=False):
    ping = b"p\x00ng"
    payload = b"z\x00\xff!"
    data = deflate(payload) if compressed else payload
    peer.sendall(initial + frame(2, data[:2], masked, False, compressed) + frame(9, ping, masked)
                 + frame(0, data[2:], masked))
    assert read_frame(peer, not masked) == (10, ping)
    assert read_frame(peer, not masked) == (2, payload)
    text = "café".encode()
    if compressed:
        compressor = zlib.compressobj(wbits=-15)
        final_block = compressor.compress(text) + compressor.flush(zlib.Z_FINISH) + b"\0"
        peer.sendall(frame(1, final_block, masked, compressed=True))
    else:
        peer.sendall(frame(1, text[:-1], masked, False) + frame(0, text[-1:], masked))
    assert read_frame(peer, not masked) == (1, text)
    payload = bytes(range(126))
    peer.sendall(frame(2, deflate(payload) if compressed else payload, masked, compressed=compressed))
    assert read_frame(peer, not masked) == (2, payload)
    payload = bytes(range(256)) * 256
    peer.sendall(frame(2, deflate(payload) if compressed else payload, masked, compressed=compressed))
    assert read_frame(peer, not masked, compressed) == (2, payload)
    closing = struct.pack("!H", 1000) + b"done"
    peer.sendall(frame(8, closing, masked))
    assert read_frame(peer, not masked) == (8, closing)


def start(command, config, out):
    return subprocess.Popen(command, cwd=out, env=config, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(process):
    if process.poll() is None:
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
    output = process.communicate(timeout=4)
    assert process.returncode == 0, (process.returncode, output)


def connect_with_retry(port, process):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            finish(process)
            raise RuntimeError("server closed before accepting")
        try:
            peer = socket.create_connection(("127.0.0.1", port), timeout=0.25)
            peer.settimeout(4)
            return peer
        except (ConnectionRefusedError, TimeoutError):
            time.sleep(0.02)
    raise TimeoutError(port)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    compiler, out = args.compiler.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).parent.resolve() / "support/websocket_peer.tn"
    executable = out / ("websocket-peer.exe" if os.name == "nt" else "websocket-peer")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    built = run([compiler, "buildexe", source, executable, "--verify"], env, out)
    assert built["exit"] == 0, built
    contexts = {"ws": None}
    compression_support = os.name != "nt" or (compiler.parent / "zlib1.dll").is_file()
    client_tls = None
    # Keep the provider names in sync with TEZZC/src/net_tls_server.h.
    tls_support = os.name != "nt" or os.environ.get("TN_OPENSSL_DIR") or any(
        (compiler.parent / f"libssl-{suffix}.dll").is_file()
        for suffix in ("3", "3-x64", "4-x64", "4", "4-arm64")
    )
    key, cert, digest = certificate(out, "localhost")
    if tls_support:
        client_tls = ssl.create_default_context(cafile=cert)
        env.update(TN_TEST_CERT=str(cert), TN_TEST_KEY=str(key))
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, key)
    if os.name == "nt":
        env["TEZZ_TLS_SELF_SIGNED_SHA256"] = digest
    else:
        env["SSL_CERT_FILE"] = str(cert)
    contexts["wss"] = server_tls
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        client_cases = [(scheme, tls, compressed) for scheme, tls in contexts.items()
                        for compressed in ([False, True] if compression_support else [False])]
        for scheme, tls, compressed in client_cases:
            with socket.create_server(("127.0.0.1", 0)) as listener:
                listener.settimeout(8)
                port = listener.getsockname()[1]
                config = dict(env, TN_TEST_MODE="client-deflate" if compressed else "client",
                              TN_TEST_URL=f"{scheme}://localhost:{port}/chat?q=1")
                process = start(command, config, out)
                try:
                    sock, _ = listener.accept()
                    with sock:
                        sock.settimeout(4)
                        peer = tls.wrap_socket(sock, server_side=True) if tls else sock
                        with peer:
                            request, fields = headers(peer)
                            assert request == b"GET /chat?q=1 HTTP/1.1"
                            assert fields[b"host"] == f"localhost:{port}".encode()
                            assert fields[b"origin"] == b"https://chat.invalid"
                            assert fields[b"sec-websocket-protocol"] == b"tezz.chat"
                            assert fields.get(b"sec-websocket-extensions") == (DEFLATE if compressed else None)
                            nonce = fields[b"sec-websocket-key"]
                            assert len(base64.b64decode(nonce, validate=True)) == 16
                            accept = base64.b64encode(hashlib.sha1(nonce + GUID).digest())
                            upgraded = (b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                                        b"Connection: keep-alive, Upgrade\r\nSec-WebSocket-Accept: " + accept +
                                        b"\r\nSec-WebSocket-Protocol: tezz.chat\r\n")
                            if compressed:
                                upgraded += b"Sec-WebSocket-Extensions: " + DEFLATE + b"\r\n"
                            exchange(peer, masked=False, initial=upgraded+b"\r\n", compressed=compressed)
                finally:
                    finish(process)
            print(f"PASS {backend} {scheme} client{' deflate' if compressed else ''}", flush=True)
        modes = ["server", "server-options", "bad-upgrade", "unsupported-version", "bad-origin", "bad-mask", "invalid-text"]
        if client_tls:
            modes.append("server-tls")
        if compression_support:
            modes.extend(("server-deflate", "deflate-limit", "deflate-invalid"))
            if client_tls:
                modes.append("server-deflate-tls")
        for mode in modes:
            compressed = "deflate" in mode
            with socket.create_server(("127.0.0.1", 0)) as reserve:
                port = reserve.getsockname()[1]
            process = start(command, dict(env, TN_TEST_MODE=mode, TN_TEST_PORT=str(port)), out)
            try:
                with contextlib.ExitStack() as stack:
                    raw = stack.enter_context(connect_with_retry(port, process))
                    peer = stack.enter_context(client_tls.wrap_socket(raw, server_hostname="localhost")) if mode.endswith("-tls") else raw
                    nonce = b"not-base64" if mode == "bad-upgrade" else KEY
                    version = b"12" if mode == "unsupported-version" else b"13"
                    extra = b""
                    if mode in ("server-options", "bad-origin", "server-tls") or compressed:
                        origin = b"https://bad.invalid" if mode == "bad-origin" else b"https://chat.invalid"
                        extra = b"Origin: " + origin + b"\r\nSec-WebSocket-Protocol: other, tezz.chat\r\n"
                    if compressed:
                        extra += b"Sec-WebSocket-Extensions: permessage-deflate; client_max_window_bits\r\n"
                    peer.sendall(b"GET /chat HTTP/1.1\r\nHost: localhost\r\nUpgrade: WebSocket\r\n"
                                 b"Connection: keep-alive, uPGRADE\r\nSec-WebSocket-Version: " + version + b"\r\n"
                                 b"Sec-WebSocket-Key: " + nonce + b"\r\n" + extra + b"\r\n")
                    status, response = headers(peer)
                    if mode in ("bad-upgrade", "bad-origin"):
                        assert status.startswith(b"HTTP/1.1 400 ")
                    elif mode == "unsupported-version":
                        assert status.startswith(b"HTTP/1.1 426 ") and response[b"sec-websocket-version"] == b"13"
                    else:
                        assert status.startswith(b"HTTP/1.1 101 ")
                        assert response[b"sec-websocket-accept"] == b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo="
                        if mode.startswith("server"):
                            if mode != "server":
                                assert response[b"sec-websocket-protocol"] == b"tezz.chat"
                            assert response.get(b"sec-websocket-extensions") == (DEFLATE if compressed else None)
                            exchange(peer, masked=True, compressed=compressed)
                        elif compressed:
                            payload = deflate(b"x" * 90000) if mode == "deflate-limit" else b"\xff\xff"
                            peer.sendall(frame(2, payload, masked=True, compressed=True))
                            code = 1009 if mode == "deflate-limit" else 1002
                            assert read_frame(peer, False) == (8, struct.pack("!H", code))
                        elif mode == "bad-mask":
                            peer.sendall(frame(2, b"", masked=False))
                            assert read_frame(peer, False) == (8, struct.pack("!H", 1002))
                        else:
                            peer.sendall(frame(1, b"\xed\xa0\x80", masked=True))
                            assert read_frame(peer, False) == (8, struct.pack("!H", 1007))
            finally:
                finish(process)
            print(f"PASS {backend} {mode}", flush=True)


if __name__ == "__main__":
    main()
