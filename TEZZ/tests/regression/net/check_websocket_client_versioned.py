"""Check outbound WebSocket extended CONNECT against independent HTTP peers."""

import argparse
import asyncio
import contextlib
import io
import os
from pathlib import Path
import socket
import ssl
import struct
import threading

from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection, Setting
from aioquic.h3.events import DataReceived as H3Data, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RequestReceived, StreamEnded
from h2.settings import SettingCodes

from check_tls import ROOT, certificate, run
from check_websocket import frame, read_frame


PING = b"p\x00ng"
TEXT = "café".encode()
BINARY = bytes(range(256)) * 384
CLOSE = struct.pack("!H", 1000) + b"done"
OUTGOING = frame(1, TEXT[:-1], False, False) + frame(9, PING, False) + frame(0, TEXT[-1:], False) + frame(2, BINARY, False)
REPLY_LENGTH = 2 + 4 + len(PING) + 10 + 4 + len(BINARY)


class Received(io.BytesIO):
    recv = io.BytesIO.read


def handshake(fields, port, mode):
    headers = dict(fields)
    assert headers[b":method"] == b"CONNECT" and headers[b":scheme"] == b"https"
    assert headers[b":authority"] == f"localhost:{port}".encode()
    assert headers[b":path"] == b"/chat?test=1" and headers[b":protocol"] == b"websocket"
    assert headers[b"origin"] == b"https://chat.test" and headers[b"sec-websocket-protocol"] == b"tezz.chat"
    assert headers[b"sec-websocket-version"] == b"13"
    assert not any(name in headers for name in (b"connection", b"upgrade", b"sec-websocket-key"))
    status = b"403" if mode == "rejected" else b"200"
    protocol = b"bad.chat" if mode == "subprotocol" else b"tezz.chat"
    return [(b":status", status), (b"sec-websocket-protocol", protocol)]


def verify(received):
    with Received(received) as peer:
        assert read_frame(peer, True) == (10, PING)
        assert read_frame(peer, True) == (2, BINARY)
        assert read_frame(peer, True) == (8, CLOSE)
        assert not peer.recv(1)


@contextlib.contextmanager
def http2(key, cert, mode, result):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    tls.set_alpn_protocols(["h2"])
    listener = socket.create_server(("127.0.0.1", 0))
    # Process startup is separate from the five-second peer I/O timeout.
    listener.settimeout(15)
    port = listener.getsockname()[1]

    def serve_one():
        try:
            raw, _ = listener.accept()
            with raw:
                raw.settimeout(5)
                with tls.wrap_socket(raw, server_side=True) as peer:
                    h2 = H2Connection(config=H2Configuration(client_side=False))
                    h2.initiate_connection()
                    if mode != "no-settings":
                        h2.update_settings({SettingCodes.ENABLE_CONNECT_PROTOCOL: 1})
                    peer.sendall(h2.data_to_send())
                    stream = None
                    sent = 0
                    finished = False
                    while block := peer.recv(32768):
                        for event in h2.receive_data(block):
                            if isinstance(event, RequestReceived):
                                assert mode not in ("no-settings", "bad-ca", "wrong-host")
                                fields = handshake(event.headers, port, mode)
                                if mode == "cancel":
                                    continue
                                sync = mode in ("sync", "async")
                                h2.send_headers(event.stream_id, fields, end_stream=not sync)
                                if sync:
                                    stream = event.stream_id
                            elif isinstance(event, DataReceived):
                                result.extend(event.data)
                                h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                            elif isinstance(event, StreamEnded) and stream is not None:
                                assert finished and event.stream_id == stream
                                return
                        while stream is not None and sent < len(OUTGOING):
                            count = min(h2.local_flow_control_window(stream), h2.max_outbound_frame_size, len(OUTGOING) - sent)
                            if count <= 0:
                                break
                            h2.send_data(stream, OUTGOING[sent:sent + count])
                            sent += count
                        if stream is not None and not finished and len(result) >= REPLY_LENGTH:
                            h2.send_data(stream, frame(8, CLOSE, False), end_stream=True)
                            finished = True
                        peer.sendall(h2.data_to_send())
        except OSError:
            return

    thread = threading.Thread(target=serve_one, daemon=True)
    thread.start()
    try:
        yield port
    finally:
        listener.close()
        thread.join(timeout=6)


@contextlib.asynccontextmanager
async def http3(key, cert, mode, result):
    class Http(H3Connection):
        def _get_local_settings(self):
            settings = super()._get_local_settings()
            if mode == "no-settings":
                settings.pop(Setting.ENABLE_CONNECT_PROTOCOL, None)
            return settings

    class Peer(QuicConnectionProtocol):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.http = Http(self._quic)
            self.finished = False
            if mode in ("sync", "async"):
                grease = self._quic.get_next_available_stream_id(is_unidirectional=True)
                self._quic.send_stream_data(grease, b"\x21", end_stream=True)

        def quic_event_received(self, event):
            for part in self.http.handle_event(event):
                if isinstance(part, HeadersReceived):
                    assert mode not in ("no-settings", "bad-ca", "wrong-host")
                    fields = handshake(part.headers, port, mode)
                    if mode == "cancel":
                        continue
                    sync = mode in ("sync", "async")
                    self.http.send_headers(part.stream_id, fields, end_stream=not sync)
                    if sync:
                        self.http.send_data(part.stream_id, OUTGOING, end_stream=False)
                    self.transmit()
                elif isinstance(part, H3Data):
                    result.extend(part.data)
                    if not self.finished and len(result) >= REPLY_LENGTH:
                        self.http.send_data(part.stream_id, frame(8, CLOSE, False), end_stream=True)
                        self.transmit()
                        self.finished = True

    config = QuicConfiguration(is_client=False, alpn_protocols=H3_ALPN)
    config.load_cert_chain(cert, key)
    server = await serve("127.0.0.1", 0, configuration=config, create_protocol=Peer)
    port = server._transport.get_extra_info("sockname")[1]
    try:
        yield port
    finally:
        server.close()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--sdk", default=ROOT, type=Path)
    parser.add_argument("--fixture", default=Path(__file__).parent / "support/websocket_client_versioned.tn", type=Path)
    parser.add_argument("--versions", nargs="+", choices=(2, 3), type=int, default=(2, 3))
    args = parser.parse_args()
    out, source, compiler = args.out.resolve(), args.fixture.resolve(), args.compiler.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    executable = out / ("websocket-client.exe" if os.name == "nt" else "websocket-client")
    built = run([compiler, "buildexe", source, executable, "--verify"], env, out)
    assert built["exit"] == 0, built
    provider = "tezzhttp.dll" if os.name == "nt" else "libtezzhttp.so"
    assert (out / provider).is_file(), "The native executable is missing its HTTP provider"
    key, cert, _ = certificate(out, "localhost")
    _, other_cert, _ = certificate(out, "wrong.invalid")
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in args.versions:
            for mode in ("sync", "async", "no-settings", "bad-ca", "wrong-host", "rejected", "subprotocol", "cancel"):
                received = bytearray()
                async with contextlib.AsyncExitStack() as stack:
                    if version == 2:
                        port = stack.enter_context(http2(key, cert, mode, received))
                    else:
                        port = await stack.enter_async_context(http3(key, cert, mode, received))
                    config = dict(env, TN_WS_VERSION=str(version), TN_WS_PORT=str(port), TN_WS_AUTHORITY=f"localhost:{port}",
                                  TN_WS_CA=str(other_cert if mode == "bad-ca" else cert), TN_WS_MODE=mode)
                    result = await asyncio.to_thread(run, command, config, out)
                    if version == 3:
                        await asyncio.sleep(0.1)
                assert result["exit"] == 0, (backend, version, mode, result)
                if mode in ("sync", "async"):
                    verify(received)
                print(f"PASS {backend} HTTP/{version} WebSocket client {mode}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
