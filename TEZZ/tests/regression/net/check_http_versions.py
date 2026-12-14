"""Local HTTP/2 and HTTP/3 interop tests. Dependencies are h2 and aioquic."""

import argparse
import asyncio
import contextlib
import hashlib
import os
from pathlib import Path
import socket
import ssl
import tempfile
import threading

from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RequestReceived, StreamEnded

from check_tls import ROOT, certificate, run


@contextlib.contextmanager
def http2(key, cert, delay, cleartext, multiplex):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    tls.set_alpn_protocols(["h2"])
    listener = socket.create_server(("127.0.0.1", 0))
    # Allow the compiler or a cold native executable to start. Keep the
    # shorter, independent deadline for an established connection.
    listener.settimeout(15)
    port = listener.getsockname()[1]
    completed = []

    def serve_one():
        try:
            with listener:
                peer, _ = listener.accept()
                with peer:
                    connection = peer if cleartext else tls.wrap_socket(peer, server_side=True)
                    with connection:
                        connection.settimeout(3)
                        h2 = H2Connection(config=H2Configuration(client_side=False))
                        h2.initiate_connection()
                        connection.sendall(h2.data_to_send())
                        bodies = {}
                        waiting = {}
                        while block := connection.recv(16384):
                            for event in h2.receive_data(block):
                                if isinstance(event, RequestReceived):
                                    fields = dict(event.headers)
                                    assert fields[b":method"] == b"POST" and fields[b"x-test"] == b"protocol"
                                    bodies[event.stream_id] = bytearray()
                                elif isinstance(event, DataReceived):
                                    bodies[event.stream_id].extend(event.data)
                                    h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                                elif isinstance(event, StreamEnded):
                                    waiting[event.stream_id] = bodies.pop(event.stream_id)
                                    completed.append(event.stream_id)
                                    if multiplex and len(completed) == 1:
                                        continue
                                    if delay:
                                        threading.Event().wait(delay)
                                    for stream, body in waiting.items():
                                        h2.send_headers(stream, [(b":status", b"201"), (b"content-length", b"4")])
                                        h2.send_data(stream, bytes(body), end_stream=True)
                                    waiting.clear()
                            connection.sendall(h2.data_to_send())
        except (OSError, ssl.SSLError):
            pass

    thread = threading.Thread(target=serve_one, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        thread.join(timeout=3)
        listener.close()
    if multiplex:
        assert len(completed) == len(set(completed)) == 3, completed


@contextlib.asynccontextmanager
async def http3(key, cert, delay, multiplex):
    from aioquic.asyncio import QuicConnectionProtocol, serve
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from aioquic.h3.events import DataReceived, HeadersReceived
    from aioquic.h3.exceptions import InvalidConnectionStateError
    from aioquic.quic.configuration import QuicConfiguration

    completed = []

    class Echo(QuicConnectionProtocol):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.http = H3Connection(self._quic)
            self.bodies = {}
            self.waiting = {}
            self.completed = 0

        def respond(self, stream_id, body):
            try:
                self.http.send_headers(stream_id, [(b":status", b"201"), (b"content-length", b"4")])
                self.http.send_data(stream_id, body, end_stream=True)
                self.transmit()
            except InvalidConnectionStateError:
                return  # The timeout case closes while a response is pending.

        def quic_event_received(self, quic_event):
            for event in self.http.handle_event(quic_event):
                if isinstance(event, HeadersReceived):
                    fields = dict(event.headers)
                    assert fields[b":method"] == b"POST" and fields[b"x-test"] == b"protocol"
                    self.bodies[event.stream_id] = bytearray()
                elif isinstance(event, DataReceived):
                    self.bodies[event.stream_id].extend(event.data)
                else:
                    continue
                if event.stream_ended:
                    body = bytes(self.bodies.pop(event.stream_id))
                    self.waiting[event.stream_id] = body
                    self.completed += 1
                    completed.append((self, event.stream_id))
                    if multiplex and self.completed == 1:
                        continue
                    for stream, body in self.waiting.items():
                        asyncio.get_running_loop().call_later(delay, self.respond, stream, body)
                    self.waiting.clear()

    config = QuicConfiguration(is_client=False, alpn_protocols=H3_ALPN)
    config.load_cert_chain(cert, key)
    server = await serve("127.0.0.1", 0, configuration=config, create_protocol=Echo)
    try:
        yield server._transport.get_extra_info("sockname")[1]
    finally:
        server.close()
    if multiplex:
        assert len(completed) == len(set(completed)) == 3, completed
        assert len({peer for peer, _ in completed}) == 1, completed


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--versions", nargs="+", choices=[2, 3], default=[2, 3], type=int)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--require-bundled", action="store_true")
    args = parser.parse_args()
    source = (args.fixture or Path(__file__).parent / "support/versioned_client.tn").resolve()
    compiler, out, sdk = args.compiler.resolve(), args.out.resolve(), args.sdk.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TN_ASYNC_THREADS="1", NO_PROXY="localhost,127.0.0.1")
    if args.require_bundled:
        for name in ("TN_LIBCURL_PATH", "LD_LIBRARY_PATH", "LD_PRELOAD"):
            env.pop(name, None)
        provider_name = "libcurl.dll" if os.name == "nt" else "libcurl.so.4"
        provider = sdk / "bin" / provider_name
        assert provider.is_file(), f"Missing bundled client provider: {provider}"
        assert compiler.parent == provider.parent, "Use the compiler next to the bundled provider"
    with tempfile.TemporaryDirectory(prefix="native-client-", dir=out) as directory:
        native = Path(directory)
        executable = native / ("versioned-client.exe" if os.name == "nt" else "versioned-client")
        built = run([compiler, "buildexe", source, executable, "--verify"], env, native)
        assert built["exit"] == 0, built
        if args.require_bundled:
            sidecars = (provider_name,) if os.name == "nt" else (
                provider_name, "libngtcp2.so.16", "libngtcp2_crypto_ossl.so.0",
            )
            if os.name == "nt" and (provider.parent / "libngtcp2-16.dll").exists():
                sidecars += ("libngtcp2-16.dll", "libngtcp2_crypto_ossl-0.dll",
                             "libnghttp2-14.dll", "libnghttp3-9.dll",
                             "libssl-4.dll", "libcrypto-4.dll", "libgcc_s_dw2-1.dll",
                             "libwinpthread-1.dll")
            for name in sidecars:
                deployed = native / name
                assert deployed.is_file(), f"buildexe did not deploy {name}"
                with (provider.parent / name).open("rb") as original, deployed.open("rb") as copy:
                    assert hashlib.file_digest(original, "sha256").digest() == hashlib.file_digest(copy, "sha256").digest()
        await exercise_client(compiler, source, executable, out, env, args.versions)


async def exercise_client(compiler, source, executable, out, env, versions):
    key, cert, _ = certificate(out, "localhost")
    _, untrusted, _ = certificate(out, "wrong.invalid")
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in versions:
            cases = ["sync", "async", "cancel", "limit", "timeout", "untrusted", "wrong-pin", "session", "session-async"]
            cases.extend(("recover-pin", "recover-limit", "recover-timeout"))
            if version == 2:
                cases.append("cleartext")
            for mode in cases:
                delay = 0.4 if mode in ("async", "cancel", "timeout") else 0
                tls = mode != "cleartext"
                multiplex = mode.startswith("session")
                async with contextlib.AsyncExitStack() as stack:
                    if version == 2:
                        port = stack.enter_context(http2(key, cert, delay, not tls, multiplex))
                    else:
                        port = await stack.enter_async_context(http3(key, cert, delay, multiplex))
                    url = f"{'https' if tls else 'http'}://localhost:{port}/echo"
                    config = dict(env, TN_TEST_VERSION=str(version), TN_TEST_URL=url,
                                  TN_TEST_MODE=mode, TN_TEST_CA=str(untrusted if mode == "untrusted" else cert))
                    if mode.startswith("recover-"):
                        wait = 0.4 if mode == "recover-timeout" else 0
                        if version == 2:
                            failed = stack.enter_context(http2(key, cert, wait, False, False))
                        else:
                            failed = await stack.enter_async_context(http3(key, cert, wait, False))
                        config["TN_FAILED_URL"] = f"https://localhost:{failed}/echo"
                    result = await asyncio.to_thread(run, command, config, out)
                    assert result["exit"] == 0, (backend, version, mode, result)
                print(f"PASS {backend} HTTP/{version} {mode}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
