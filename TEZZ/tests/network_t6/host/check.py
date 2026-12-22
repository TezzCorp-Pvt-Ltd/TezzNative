"""Exercise hosted T6 downloads, TLS failures and queue fairness on loopback."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1] / "regression/net"))
from check_websocket import headers

FIELDS = ("result status bytes attempts redirects retries queue_ns resolve_ns "
          "connect_ns handshake_ns first_byte_ns complete_ns tls_error dials").split()
LABELS = ("fragmented", "redirect-resume", "redirect-denied", "changed-validator",
          "disconnect", "drip", "bad-content", "certificate", "interactive",
          "cancel", "revoke", "bad-framing", "stalled-handshake")
EXPECTED = (3, 3, -25, -24, -23, -8, -24, -27, 3, -9, -3, -21, -8)
DATA = (bytes(range(251)) * 16711)[:4194304]
BODY = DATA[:8192]
OK = b"HTTP/1.1 200 OK\r\n"
FIXED = OK + b"Content-Length: 8192\r\n"


def certificate(directory, case):
    name = "wrong.invalid" if case == "wrong-name" else "localhost"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(days=-1 if case == "expired" else 1)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=2)).not_valid_after(end)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
            .sign(key, hashes.SHA256()))
    pem, secret = directory / "peer.pem", directory / "peer.key"
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                         serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(pem, secret)
    return tls, pem, cert.fingerprint(hashes.SHA256()).hex()


def exchange(peer, server):
    mode = server.mode
    request, fields = headers(peer)
    method, path, version = request.split(b" ")
    server.paths.append(path)
    assert method == b"GET" and version == b"HTTP/1.1", request
    assert fields[b"host"] == f"localhost:{server.server_address[1]}".encode(), fields
    assert fields[b"accept-encoding"] == b"identity" and fields[b"connection"] == b"close"
    assert mode != 7, "HTTP data sent to rejected TLS peer"
    if mode == 0:
        peer.sendall(OK[:6])
        time.sleep(.01)
        peer.sendall(OK[6:] + b"Transfer-Encoding: chunked\r\n\r\n")
        for start in range(0, len(BODY), 317):
            piece = BODY[start:start + 317]
            peer.sendall(b"%x\r\n" % len(piece) + piece + b"\r\n")
        peer.sendall(b"0\r\n\r\n")
    elif mode == 2 or (mode == 1 and path == b"/file"):
        loc = b"http://localhost:1/other" if mode == 2 else b"/next"
        peer.sendall(b"HTTP/1.1 302 Found\r\nContent-Length: 0\r\nLocation: " + loc + b"\r\n\r\n")
    elif mode in (1, 3):
        if b"range" not in fields:
            assert server.paths.count(path) == 1
            peer.sendall(FIXED + b'ETag: "v1"\r\n\r\n' + BODY[:3001])
        else:
            assert fields[b"range"] == b"bytes=3001-" and fields[b"if-range"] == b'"v1"', fields
            tag = b'"v2"' if mode == 3 else b'"v1"'
            peer.sendall(b"HTTP/1.1 206 Partial Content\r\nContent-Length: 5191\r\n"
                         b"Content-Range: bytes 3001-8191/8192\r\nETag: " + tag + b"\r\n\r\n" + BODY[3001:])
    elif mode == 4:
        peer.sendall(FIXED + b"\r\n" + BODY[:3001])
    elif mode == 5:
        for b in FIXED + b"\r\n":
            peer.sendall(bytes([b]))
            time.sleep(.05)
    elif mode == 6:
        peer.sendall(FIXED + b"\r\n" + BODY)
    elif mode == 8:
        if path == b"/quick":
            peer.sendall(OK + b"Content-Length: 16\r\n\r\n" + BODY[:16])
            server.progress.set()
        else:
            peer.sendall(OK + b"Content-Length: 4194304\r\n\r\n" + DATA[:4096])
            assert server.progress.wait(2), "bulk blocked interactive request"
            for i in range(4096, len(DATA), 65536):
                peer.sendall(DATA[i:i+65536])
    elif mode in (9, 10):
        peer.sendall(FIXED + b"\r\n" + BODY[:1024])
        assert not peer.recv(1), "request should close before receiving remaining data"
    elif mode == 11:
        peer.sendall(FIXED + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n")


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.server.contacts += 1
        self.request.settimeout(4)
        try:
            if self.server.mode == 12:
                assert self.request.recv(1) == b"\x16", "expected TLS handshake"
                while self.request.recv(4096):
                    pass
            elif self.server.tls:
                with self.server.tls.wrap_socket(self.request, server_side=True) as peer:
                    exchange(peer, self.server)
                    try:
                        peer.unwrap().close()
                    except OSError:
                        pass
            else:
                exchange(self.request, self.server)
        except (EOFError, ConnectionError, ssl.SSLError) as exc:
            if self.server.mode not in (5, 7, 9, 10, 12):
                self.server.errors.append(repr(exc))
        except Exception as exc:
            self.server.errors.append(repr(exc))


def test(exe, env, mode, tls=None, label=None, fallback=False):
    addresses = socket.getaddrinfo("localhost", 0, type=socket.SOCK_STREAM)
    first = addresses[0][0]
    if fallback:
        addresses = [a for a in addresses if a[0] != first]
    family, _, _, _, local = addresses[0]
    assert local[0] in ("::1", "127.0.0.1"), local

    class Peer(socketserver.ThreadingTCPServer):
        address_family = family
        daemon_threads = False

    title = ("https/" if tls else "http/") + (label or LABELS[mode])
    with Peer(local, Handler) as server, socket.socket(first) as reserve:
        if fallback:
            # Reserve the primary address without listening. Only the alternate responds.
            addr = "::1" if first == socket.AF_INET6 else "127.0.0.1"
            reserve.bind((addr, server.server_address[1]))
        server.paths, server.errors, server.contacts = [], [], 0
        server.mode, server.tls, server.progress = mode, tls, threading.Event()
        worker = threading.Thread(target=server.serve_forever, args=(.01,))
        worker.start()
        try:
            run = subprocess.run([exe, str(server.server_address[1]), "4" if tls else "3", str(mode)],
                                 env=env, cwd=exe.parent, text=True, capture_output=True, timeout=20)
        finally:
            server.shutdown()
            worker.join()
    assert run.returncode == 42, (title, run, server.paths, server.errors)
    assert not server.errors, (title, server.errors)
    paths = {1: [b"/file", b"/next", b"/next"], 3: [b"/file", b"/file"],
             7: [], 8: [b"/file", b"/quick"], 12: []}.get(mode, [b"/file"])
    assert server.paths == paths and server.contacts == max(1, len(paths)), (title, server.paths)
    values = list(map(int, run.stdout.split()))
    width = len(FIELDS)
    assert len(values) == (2+2*width if mode == 8 else 1+width) and values[0] == EXPECTED[mode], values
    stats = dict(zip(FIELDS, values[1:]))
    assert stats["attempts"] == server.contacts - int(mode == 8)
    assert stats["dials"] == stats["attempts"] + int(fallback), stats
    for field in FIELDS[6:12]:
        if field != "first_byte_ns":
            assert 0 <= stats[field] <= stats["complete_ns"], stats
    if mode in (5, 12):
        assert 300_000_000 <= stats["complete_ns"] < 1_000_000_000, stats
    if mode == 7:
        assert stats["tls_error"] and stats["first_byte_ns"] == -1, stats
    if mode == 8:
        short = dict(zip(FIELDS, values[1+width:]))
        assert short["complete_ns"] < stats["complete_ns"], short
        assert 0 < values[-1] <= 32768, values[-1]
        stats.update(interactive=short, queue_bytes=values[-1])
    print("PASS", title, stats, flush=True)
    return title, stats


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
    windows = os.name == "nt"
    results = {}
    modes = [i for i in range(len(LABELS)) if i not in (7, 12)]
    dual = len({a[0] for a in socket.getaddrinfo("localhost", 0, type=socket.SOCK_STREAM)}) > 1
    for mode in modes:
        results.update([test(exe, env, mode)])
    if dual:
        results.update([test(exe, env, 0, label="fallback", fallback=True)])
    else:
        print("SKIP dual-stack fallback (localhost has one family)")
    with tempfile.TemporaryDirectory(dir=out) as temp:
        for case in ("untrusted", "wrong-name", "expired", "valid"):
            tls, pem, digest = certificate(Path(temp), case)
            child = env.copy()
            if case != "untrusted":
                if windows:
                    child["TEZZ_TLS_SELF_SIGNED_SHA256"] = digest
                else:
                    child["SSL_CERT_FILE"] = str(pem)
            if case != "valid":
                results.update([test(exe, child, 7, tls, case)])
            else:
                for mode in modes:
                    results.update([test(exe, child, mode, tls)])
                results.update([test(exe, child, 12, tls)])
                if dual:
                    results.update([test(exe, child, 0, tls, "fallback", fallback=True)])
    (out / "report.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"T6 hosted checks passed: {len(results)}")


if __name__ == "__main__":
    main()
