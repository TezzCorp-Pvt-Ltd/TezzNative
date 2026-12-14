"""Compare TezzNative actor.peer with a separate loopback TCP implementation."""
import argparse
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2] / "TEZZ/tests/regression/async/support/actor_endpoint.tn"
DATA, ACK = 0x544E4131, 0x544E5231
HOST = "127.0.0.1"


def packet(seq, body, magic=DATA, session=82, source=7, target=1, version=1, size=None):
    count = len(body) if size is None else size
    return struct.pack(">12q", magic, session, seq, source, target, version,
                       10, 11, -77, 0, 12345678901234, count) + body


def reply(seq, status):
    return struct.pack(">4q", ACK, 82, seq, status)


def exact(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(size - len(data))
        if not part:
            raise RuntimeError("Truncated response")
        data.extend(part)
    return bytes(data)


def receiver_test(cmd, cwd, env):
    ready = cwd / "port"
    ready.unlink(missing_ok=True)
    child = subprocess.Popen(cmd, cwd=cwd, env={**env, "TN_ACTOR_READY": str(ready)})
    try:
        end = time.monotonic() + 10
        while not ready.exists() or not ready.stat().st_size:
            if child.poll() is not None or time.monotonic() > end:
                raise RuntimeError(f"Receiver not ready, exit={child.poll()}")
            time.sleep(0.01)
        address = HOST, int(ready.read_text())
        first = packet(1, "\U0001f514".encode())
        rejected = packet(2, b"version", version=2)
        tests = [
            (packet(1, b"", magic=DATA + 1), None),
            (packet(1, b"", session=81), None),
            (packet(1, b"", source=8), None),
            (packet(1, b"", target=2), None),
            (packet(2, b""), None),
            (packet(1, b"", size=65537), None),
            (packet(1, b"cut", size=4), None),
            (packet(1, b"a\0b"), None),
            (first, reply(1, 0)),
            (first, reply(1, 0)),
            (packet(1, b"diff"), None),
            (rejected, reply(2, -3)),
            (rejected, reply(2, -3)),
            (packet(3, b"Z" * 65536), reply(3, 0)),
        ]
        for frame, expected in tests:
            with socket.create_connection(address, timeout=5) as stream:
                for chunk in (frame[:1], frame[1:35], frame[35:96], frame[96:]):
                    if chunk:
                        stream.sendall(chunk)
                stream.shutdown(socket.SHUT_WR)
                if expected is None:
                    assert stream.recv(1) == b""
                else:
                    assert exact(stream, len(expected)) == expected
        assert child.wait(timeout=8) == 0, child.returncode
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()


def sender_test(cmd, cwd, env):
    with socket.socket() as server:
        server.bind((HOST, 0))
        server.listen()
        server.settimeout(10)
        child = subprocess.Popen(cmd, cwd=cwd,
                                 env={**env, "TN_ACTOR_PORT": str(server.getsockname()[1])})
        try:
            frame = packet(1, b"ABC")
            for ack in (b"", reply(2, 0), reply(1, 99), reply(1, 0)):
                with server.accept()[0] as stream:
                    stream.settimeout(5)
                    assert exact(stream, len(frame)) == frame
                    if ack:
                        stream.sendall(ack)
            assert child.wait(timeout=8) == 0, child.returncode
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--sdk-root", type=Path, required=True)
    args = parser.parse_args()
    cc = args.compiler.resolve()
    env = {**os.environ, "TEZZ_SDK_ROOT": str(args.sdk_root.resolve())}
    env.pop("TN_ACTOR_PORT", None)
    env.pop("TN_ACTOR_READY", None)
    with tempfile.TemporaryDirectory(prefix="actor peers ") as work:
        cwd = Path(work)
        exe = cwd / ("endpoint.exe" if os.name == "nt" else "endpoint")
        subprocess.run([cc, "buildexe", SOURCE, exe, "--verify"], env=env, cwd=cwd, check=True, timeout=60)
        for label, cmd in (("native", [exe]), ("bc", [cc, "run", "--bc", SOURCE]),
                           ("ir", [cc, "run", "--ir", SOURCE])):
            receiver_test(cmd, cwd, env)
            sender_test(cmd, cwd, env)
            print(f"PASS {label} 14 incoming frames and 4 acknowledgement cases", flush=True)


if __name__ == "__main__":
    main()
