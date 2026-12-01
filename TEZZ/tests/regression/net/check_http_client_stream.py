"""Exercise bounded client streaming against independent HTTP/2 and HTTP/3 peers."""

import argparse
import asyncio
import contextlib
import os
from pathlib import Path
import socket
import ssl
import threading

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import DataReceived as H3Data, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RequestReceived, StreamEnded

from check_tls import ROOT, certificate, run


BODY = (bytes(range(251)) * 654)[:164017]
HEAD = [(b":status", b"201"), (b"content-length", str(len(BODY)).encode())]


@contextlib.contextmanager
def http2(key, cert, mode, uploads):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    tls.set_alpn_protocols(["h2"])
    listener = socket.create_server(("127.0.0.1", 0))
    listener.settimeout(6)

    def serve_one():
        try:
            raw, _ = listener.accept()
            with raw:
                raw.settimeout(6)
                with tls.wrap_socket(raw, server_side=True) as peer:
                    h2 = H2Connection(config=H2Configuration(client_side=False))
                    h2.initiate_connection()
                    peer.sendall(h2.data_to_send())
                    body = bytearray()
                    stream = None
                    sent = 0
                    while block := peer.recv(16384):
                        for event in h2.receive_data(block):
                            if isinstance(event, RequestReceived):
                                fields = dict(event.headers)
                                assert fields[b":method"] == (b"GET" if mode in ("cancel", "download") else b"POST")
                                if mode == "unknown":
                                    assert b"content-length" not in fields
                            elif isinstance(event, DataReceived):
                                body.extend(event.data)
                                h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                            elif isinstance(event, StreamEnded) and mode != "cancel":
                                uploads.append(bytes(body))
                                stream = event.stream_id
                                threading.Event().wait(0.15)
                                h2.send_headers(stream, [(b":status", b"103")])
                                h2.send_headers(stream, HEAD)
                        while stream is not None and sent < len(BODY):
                            chunk = min(h2.local_flow_control_window(stream), h2.max_outbound_frame_size, len(BODY) - sent)
                            if chunk <= 0:
                                break
                            h2.send_data(stream, BODY[sent:sent + chunk], end_stream=sent + chunk == len(BODY))
                            sent += chunk
                        peer.sendall(h2.data_to_send())
        except OSError:
            return

    thread = threading.Thread(target=serve_one, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1]
    finally:
        listener.close()
        thread.join(timeout=7)


@contextlib.asynccontextmanager
async def http3(key, cert, mode, uploads):
    class Echo(QuicConnectionProtocol):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.http = H3Connection(self._quic)
            self.body = bytearray()

        def reply(self, stream):
            self.http.send_headers(stream, [(b":status", b"103")])
            self.http.send_headers(stream, HEAD)
            self.http.send_data(stream, BODY, end_stream=True)
            self.transmit()

        def quic_event_received(self, event):
            for part in self.http.handle_event(event):
                if isinstance(part, HeadersReceived):
                    fields = dict(part.headers)
                    assert fields[b":method"] == (b"GET" if mode in ("cancel", "download") else b"POST")
                    if mode == "unknown":
                        assert b"content-length" not in fields
                elif isinstance(part, H3Data):
                    self.body.extend(part.data)
                else:
                    continue
                if part.stream_ended and mode != "cancel":
                    uploads.append(bytes(self.body))
                    asyncio.get_running_loop().call_later(0.15, self.reply, part.stream_id)

    config = QuicConfiguration(is_client=False, alpn_protocols=H3_ALPN)
    config.load_cert_chain(cert, key)
    server = await serve("127.0.0.1", 0, configuration=config, create_protocol=Echo)
    try:
        yield server._transport.get_extra_info("sockname")[1]
    finally:
        server.close()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--sdk", default=ROOT, type=Path)
    parser.add_argument("--fixture", default=Path(__file__).parent / "support/http_client_stream.tn", type=Path)
    args = parser.parse_args()
    out, source, compiler = args.out.resolve(), args.fixture.resolve(), args.compiler.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1", NO_PROXY="localhost,127.0.0.1")
    executable = out / ("http-client-stream.exe" if os.name == "nt" else "http-client-stream")
    built = run([compiler, "buildexe", source, executable, "--verify"], env, out)
    assert built["exit"] == 0, built
    provider_name = "libcurl.dll" if os.name == "nt" else "libcurl.so.4"
    assert (out / provider_name).is_file(), "Native streaming executable is missing its provider"
    key, cert, _ = certificate(out, "localhost")
    _, other_cert, _ = certificate(out, "wrong.invalid")
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in (2, 3):
            for mode in ("fixed", "unknown", "download", "limit", "cancel", "bad-ca"):
                uploads = []
                async with contextlib.AsyncExitStack() as stack:
                    if version == 2:
                        port = stack.enter_context(http2(key, cert, mode, uploads))
                    else:
                        port = await stack.enter_async_context(http3(key, cert, mode, uploads))
                    config = dict(env, TN_TEST_VERSION=str(version), TN_TEST_URL=f"https://localhost:{port}/echo",
                                  TN_TEST_MODE=mode, TN_TEST_CA=str(other_cert if mode == "bad-ca" else cert))
                    result = await asyncio.to_thread(run, command, config, out)
                assert result["exit"] == 0, (backend, version, mode, result)
                expected = [] if mode in ("cancel", "bad-ca") else [b"" if mode == "download" else BODY]
                assert uploads == expected, (backend, version, mode)
                print(f"PASS {backend} HTTP/{version} streaming {mode}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
