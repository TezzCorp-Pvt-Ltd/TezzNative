"""Exercise HTTP/1.1 stream framing, backpressure, and cancellation."""

import argparse
import os
from pathlib import Path
import socket
import subprocess


ROOT = Path(__file__).resolve().parents[3]
POST = b"POST /echo HTTP/1.1\r\nHost: localhost\r\n"
CHUNKED = b"Transfer-Encoding: chunked\r\n\r\n"
DATA = b"A\x00\xffB\x01\x02other\xff"


def read_head(stream):
    first = stream.readline(4096)
    assert first.endswith(b"\r\n"), first
    headers = {}
    while (line := stream.readline(4096)) != b"\r\n":
        assert line.endswith(b"\r\n"), line
        name, value = line.split(b":", 1)
        headers[name.lower()] = value.strip()
    return first, headers


def read_chunk(stream):
    line = stream.readline(4096)
    assert line.endswith(b"\r\n"), line
    length = int(line, 16)
    assert 0 <= length <= 65536, length
    data = stream.read(length)
    assert len(data) == length and stream.read(2) == b"\r\n"
    return data


def relay(peer, wire, chunked):
    if chunked:
        peer.sendall(POST + CHUNKED + b'3;part="one;two"\r\n' + DATA[:3] + b"\r\n")
    else:
        peer.sendall(POST + b"Content-Length: 12\r\n\r\n" + DATA[:3])
    first, headers = read_head(wire)
    assert first == b"HTTP/1.1 200 OK\r\n"
    if chunked:
        assert headers[b"transfer-encoding"] == b"chunked"
        echoed = b""
        while len(echoed) < 3:
            part = read_chunk(wire)
            assert part and len(part) <= 3
            echoed += part
        assert echoed == DATA[:3]
        peer.sendall(b"9\r\n" + DATA[3:] + b"\r\n0\r\nX-Complete: yes\r\n\r\n")
        tail = bytearray()
        while part := read_chunk(wire):
            assert len(part) <= 3
            tail.extend(part)
        assert tail == DATA[3:]
    else:
        assert headers[b"content-length"] == b"12"
        assert wire.read(3) == DATA[:3]
        peer.sendall(DATA[3:])
        assert wire.read(9) == DATA[3:]
    assert not wire.read(1)


def client(peer, wire, mode):
    first, headers = read_head(wire)
    reply = b"HTTP/1.1 103 Early Hints\r\nLink: </hint>\r\n\r\nHTTP/1.1 200 OK\r\n"
    if mode == "client-head":
        assert first == b"HEAD /echo HTTP/1.1\r\n"
        peer.sendall(reply + b"Content-Length: 1234\r\n\r\n")
        return
    assert first == b"POST /echo HTTP/1.1\r\n" and headers[b"transfer-encoding"] == b"chunked"
    assert read_chunk(wire) == DATA[:4] and read_chunk(wire) == b""
    if mode == "client-fixed":
        reply += b"Content-Length: 4\r\n\r\n" + DATA[:4][::-1]
    else:
        reply += b"Connection: close\r\n\r\n" + DATA[:4][::-1]
        if mode == "client-over-limit":
            reply += b"x"
    peer.sendall(reply)
    peer.shutdown(socket.SHUT_WR)


NEGATIVE_MESSAGES = {
    "bad-head": [
        POST + b"Content-Length: 1\r\n" + CHUNKED,
        POST + b"Content-Length: 1\r\nContent-Length: 2\r\n\r\n",
        POST + b"Content-Length : 1\r\n\r\n",
    ],
    "head-size": [POST + b"\r\n"],
    "head-limit": [POST + b"Content-Length: 33\r\n\r\n"],
    "body-limit": [POST + CHUNKED + b"21\r\n"],
    "bad-body": [
        POST + CHUNKED + b"1\r\nxAB",
        POST + CHUNKED + b'1;broken="unterminated\r\n',
        POST + CHUNKED + b"0\r\nContent-Length: 1\r\n\r\n",
    ],
    "truncated": [POST + b"Content-Length: 5\r\n\r\nabc", POST + CHUNKED + b"5\r\nabc"],
    "timeout": [POST + b"Content-Length: 1\r\n\r\n"],
    "cancel-read": [POST + b"Content-Length: 1\r\n\r\n"],
    "cancel-write": [POST + b"\r\n"],
}


def run_case(command, env, out, name, message=None):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(10)
        settings = dict(env, TN_HTTP1_MODE=name, TN_HTTP1_PORT=str(listener.getsockname()[1]))
        app = subprocess.Popen(command, cwd=out, env=settings, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
        try:
            peer, _ = listener.accept()
            with peer, peer.makefile("rb") as wire:
                peer.settimeout(6)
                if name == "cancel-write":
                    peer.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
                if name.startswith("relay-"):
                    relay(peer, wire, name == "relay-chunked")
                elif name.startswith("client-"):
                    client(peer, wire, name)
                else:
                    peer.sendall(message)
                    if name not in ("timeout", "cancel-read", "cancel-write"):
                        peer.shutdown(socket.SHUT_WR)
                stdout, stderr = app.communicate(timeout=10)
                assert app.returncode == 0, (name, app.returncode, stdout, stderr)
        finally:
            if app.poll() is None:
                app.kill()
                app.communicate(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).parent / "support/http1_stream.tn")
    args = parser.parse_args()
    compiler, source, out = args.compiler.resolve(), args.fixture.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    executable = out / ("stream.exe" if os.name == "nt" else "stream")
    subprocess.run([compiler, "buildexe", source, executable, "--verify"], check=True, cwd=out, env=env, timeout=30)
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for name in ("relay-fixed", "relay-chunked", "client-fixed", "client-close", "client-over-limit", "client-head"):
            run_case(command, env, out, name)
        for name, messages in NEGATIVE_MESSAGES.items():
            for message in messages:
                run_case(command, env, out, name, message)
        print(f"PASS {backend} HTTP/1.1 streaming, framing, limits and cancellation", flush=True)


if __name__ == "__main__":
    main()
