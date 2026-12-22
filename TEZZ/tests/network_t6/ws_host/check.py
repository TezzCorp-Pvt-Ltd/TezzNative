"""Exercise the granted WebSocket client with a controlled loopback peer."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1] / "regression/net"))
from check_tls import certificate
from check_websocket import GUID, headers, frame, read_frame


def exchange(peer, port, mode, redirect):
    request, fields = headers(peer)
    assert request == b"GET /stream?item=1 HTTP/1.1", request
    host = "localhost" if isinstance(peer, ssl.SSLSocket) else "127.0.0.1"
    assert fields[b"host"] == f"{host}:{port}".encode(), fields
    assert fields[b"sec-websocket-version"] == b"13"
    assert b"sec-websocket-extensions" not in fields
    key = fields[b"sec-websocket-key"]
    assert len(base64.b64decode(key, validate=True)) == 16
    if redirect:
        peer.sendall(b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\n"
                     + f"Location: ws://localhost:{port}/other\r\n\r\n".encode())
        return
    accept = base64.b64encode(hashlib.sha1(key + GUID).digest())
    if mode == 1:
        accept = b"incorrect"
    peer.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                 b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
    if mode == 1:
        return
    if mode in (2, 3):
        assert peer.recv(1) == b""  # revoked or cancelled without sending a frame
        return
    if mode == 9:
        assert read_frame(peer, True) == (8, b"")
        peer.sendall(frame(8, b"", False))
        return
    assert read_frame(peer, True) == (2, b"\xff\0A")
    if mode == 0:
        value = b"\0\xe2\x82\xac"
        peer.sendall(frame(1, value[:2], False, final=False) + frame(9, b"p\0", False))
        assert read_frame(peer, True) == (10, b"p\0")
        peer.sendall(frame(0, value[2:], False))
        assert read_frame(peer, True) == (1, value)
        closing = b"\x03\xe8ok"
        peer.sendall(frame(8, closing, False))
        assert read_frame(peer, True) == (8, closing)
    elif mode in (4, 5, 6):
        # A masked server frame, fragmented aggregate above the cap, or bad text.
        bad, status = {
            4: (frame(2, b"x", True)[:2], 1002),
            5: (frame(2, bytes(30), False, final=False) + frame(0, bytes(3), False)[:2], 1009),
            6: (frame(1, b"\xc0\x80", False), 1007),
        }[mode]
        peer.sendall(bad)
        assert read_frame(peer, True) == (8, status.to_bytes(2, "big"))
    elif mode == 7:
        peer.sendall(b"\x82\x10short")
    elif mode == 8:
        # 500 ms total budget. Every individual peer delay stays below it.
        peer.sendall(b"\x82\x08")
        for _ in range(8):
            time.sleep(0.15)
            try:
                peer.sendall(b"x")
            except (ConnectionError, ssl.SSLError):
                break


def test(exe, env, tls, mode, redirect=False, reject_tls=False):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(2)
        listener.settimeout(5)
        port = listener.getsockname()[1]
        cmd = [str(exe), str(port), "6" if tls else "5", str(mode)]
        with subprocess.Popen(cmd, cwd=exe.parent, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as client:
            try:
                with listener.accept()[0] as conn:
                    conn.settimeout(5)
                    if reject_tls:
                        try:
                            with tls.wrap_socket(conn, server_side=True) as peer:
                                assert peer.recv(1) == b""
                        except (ConnectionError, ssl.SSLError):
                            pass
                    else:
                        with (tls.wrap_socket(conn, server_side=True) if tls else conn) as peer:
                            exchange(peer, port, mode, redirect)
                out, err = client.communicate(timeout=5)
                assert client.returncode == 42 and not out and not err, (cmd, client.returncode, out, err)
                listener.setblocking(False)
                try:
                    listener.accept()[0].close()
                except BlockingIOError:
                    pass
                else:
                    raise AssertionError("Unexpected second connection")
            except Exception:
                if client.poll() is None:
                    client.kill()
                out, err = client.communicate()
                print(cmd, client.returncode, out, err, file=sys.stderr)
                raise
    name = "redirect" if redirect else "untrusted" if reject_tls else (
        "exchange", "bad accept", "revocation", "cancel", "masked", "size",
        "utf8", "disconnect", "drip", "client close")[mode]
    title = ("wss/" if tls else "ws/") + name
    print("PASS", title, flush=True)
    return title


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", required=True, type=Path)
    parser.add_argument("--runtime-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--combined", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    windows = os.name == "nt"
    runtime = "tnrt.dll" if windows else "libtnrt-native.so"
    shutil.copyfile(args.runtime_dir / runtime, sdk / "bin" / runtime)
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
               TEZZ_PACKAGE_CACHE=str(out / "cache"))
    env.pop("TEZZ_TLS_SELF_SIGNED_SHA256", None)
    exe = out / ("client.exe" if windows else "client")
    subprocess.run([args.tezzc.resolve(), "buildexe", HERE / "client.tn", exe,
                    "--target", "x86_64" if windows else "linux", "--verify", "--repro",
                    *(["--ir-opt=all"] if args.combined else [])],
                   check=True, env=env, cwd=out, timeout=60)
    exercise(exe, env, out)


def exercise(exe, env, out):
    env = env.copy()
    passed = []
    with tempfile.TemporaryDirectory(dir=out) as temp:
        key, cert, digest = certificate(Path(temp), "localhost")
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        passed.append(test(exe, env, tls, 1, reject_tls=True))
        if os.name == "nt":
            env["TEZZ_TLS_SELF_SIGNED_SHA256"] = digest
        else:
            env["SSL_CERT_FILE"] = str(cert)
        for transport in (None, tls):
            for mode in range(10):
                passed.append(test(exe, env, transport, mode))
            passed.append(test(exe, env, transport, 1, redirect=True))
    (out / "report.json").write_text(json.dumps(passed, indent=2) + "\n", encoding="utf-8")
    print(f"T6 WebSocket checks passed: {len(passed)}")


if __name__ == "__main__":
    main()
