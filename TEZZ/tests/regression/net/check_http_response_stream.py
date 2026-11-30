"""Verify bounded HTTP/2 and HTTP/3 response streaming with independent peers."""

import argparse
import os
from pathlib import Path
import subprocess

from aioquic.quic.events import StreamReset as QuicStreamReset
from h2.events import StreamReset

from check_http_listeners import exchange, query, start_app
from check_tls import ROOT, certificate


def check_case(command, out, env, cert, key, version, mode):
    out.mkdir(parents=True, exist_ok=True)
    ready, first_chunk = out / "ready", out / "first-chunk"
    for path in (ready, first_chunk):
        path.unlink(missing_ok=True)
    protocol = 1 if version == 2 else 2
    settings = dict(env, TN_HTTP_PROTOCOLS=str(protocol), TN_HTTP_CERT=str(cert), TN_HTTP_KEY=str(key),
                    TN_HTTP_READY=str(ready), TN_HTTP_FIRST_CHUNK=str(first_chunk))
    app, port = start_app(command, settings, out)
    received = bytearray()

    def allow_producer(data):
        if first_chunk.exists():
            return
        received.extend(data)
        if len(received) >= 4:
            assert received == b"A\0\xffB", received
            first_chunk.touch()

    try:
        if mode == "abort":
            try:
                exchange(version, port, cert, [query(b"/abort")], on_data=allow_producer)
            except AssertionError as error:
                assert isinstance(error.args[0], (StreamReset, QuicStreamReset)), error
            else:
                raise AssertionError("Aborted response completed successfully")
        else:
            (fields, response), = exchange(version, port, cert, [query(("/" + mode).encode())], on_data=allow_producer)
            assert fields[b":status"] == b"200"
            assert fields.get(b"content-length") == (b"98308" if mode == "fixed" else None)
            assert response == b"A\0\xffB" + (b"x" + b"\0" * 16382 + b"y") * 6
        assert first_chunk.exists()
        stdout, stderr = app.communicate(timeout=8)
        assert app.returncode == 0, (app.returncode, stdout, stderr)
    except BaseException:
        if app.poll() is None:
            app.kill()
        stdout, stderr = app.communicate(timeout=5)
        print(f"Streaming fixture exited {app.returncode}\n{stdout}{stderr}", flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).parent / "support/http_response_stream.tn")
    args = parser.parse_args()
    compiler, out, source = args.compiler.resolve(), args.out.resolve(), args.fixture.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    key, cert, _ = certificate(out, "localhost")
    executable = out / ("response-stream.exe" if os.name == "nt" else "response-stream")
    subprocess.run([compiler, "buildexe", source, executable, "--verify"], env=env, cwd=out, check=True, timeout=35)
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in (2, 3):
            for mode in ("fixed", "open", "abort"):
                check_case(command, out / f"{backend}-{version}-{mode}", env, cert, key, version, mode)
            print(f"PASS {backend} HTTP/{version} response streaming and reset", flush=True)


if __name__ == "__main__":
    main()
