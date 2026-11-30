"""Exercise WebSocket extended CONNECT on independent HTTP/2 and HTTP/3 peers."""

import argparse
import asyncio
import os
from pathlib import Path
import socket
import ssl
import struct
import subprocess

from aioquic.asyncio import connect
from aioquic.h3.connection import H3_ALPN, Setting
from aioquic.quic.configuration import QuicConfiguration
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, ResponseReceived, StreamEnded, StreamReset
from h2.settings import SettingCodes

from check_http_listeners import H3Peer, h2_frames, start_app
from check_tls import ROOT, certificate
from check_websocket import frame


def fields(port, mode):
    return [(b":method", b"CONNECT"), (b":scheme", b"https"), (b":authority", f"localhost:{port}".encode()),
            (b":path", b"/chat"), (b":protocol", b"websocket"),
            (b"sec-websocket-version", b"12" if mode == "version" else b"13"),
            (b"origin", b"https://other.test" if mode == "origin" else b"https://chat.test"),
            (b"sec-websocket-protocol", b"other, tezz.chat")]


def expected_exchange(mode):
    if mode == "mask":
        return frame(2, b"bad", False), frame(8, struct.pack("!H", 1002), False)
    if mode != "echo":
        return b"", b""
    ping, closing = b"p\x00ng", struct.pack("!H", 1000) + b"done"
    text = "café".encode()
    binary = bytes(range(256)) * 80
    outgoing = (frame(1, text[:-1], True, False) + frame(9, ping, True) + frame(0, text[-1:], True)
                + frame(2, binary, True) + frame(8, closing, True))
    expected = frame(10, ping, False) + frame(1, text, False) + frame(2, binary, False) + frame(8, closing, False)
    return outgoing, expected


def verify(headers, body, mode, expected):
    status = {"origin": b"400", "version": b"426"}.get(mode, b"200")
    assert headers[b":status"] == status, headers
    if status == b"200":
        assert headers[b"sec-websocket-protocol"] == b"tezz.chat"
        assert b"sec-websocket-accept" not in headers and b"content-length" not in headers
    if mode == "version":
        assert headers[b"sec-websocket-version"] == b"13"
    assert body == expected, (len(body), len(expected))


def h2_case(port, cert, mode, outgoing, expected):
    tls = ssl.create_default_context(cafile=cert)
    tls.set_alpn_protocols(["h2"])
    with socket.create_connection(("127.0.0.1", port), timeout=6) as raw, tls.wrap_socket(raw, server_hostname="localhost") as peer:
        h2 = H2Connection(config=H2Configuration(client_side=True))
        h2.initiate_connection()
        peer.sendall(h2.data_to_send())
        sent_head = False
        headers, body, pending = {}, bytearray(), bytearray()
        while True:
            block = peer.recv(65536)
            assert block, headers
            pending.extend(block)
            for wire in h2_frames(pending):
                if wire[3] == 7:
                    continue
                for item in h2.receive_data(wire):
                    if isinstance(item, ResponseReceived):
                        headers.update(item.headers)
                        if outgoing:
                            assert headers[b":status"] == b"200", headers
                            for offset in range(0, len(outgoing), h2.max_outbound_frame_size):
                                part = outgoing[offset:offset + h2.max_outbound_frame_size]
                                h2.send_data(1, part, end_stream=offset + len(part) == len(outgoing))
                    elif isinstance(item, DataReceived):
                        body.extend(item.data)
                        h2.acknowledge_received_data(item.flow_controlled_length, item.stream_id)
                    elif isinstance(item, StreamEnded):
                        verify(headers, body, mode, expected)
                        return
                    elif isinstance(item, StreamReset):
                        raise AssertionError(item)
            if not sent_head and h2.remote_settings.get(SettingCodes.ENABLE_CONNECT_PROTOCOL) == 1:
                h2.send_headers(1, fields(port, mode), end_stream=not outgoing)
                sent_head = True
            data = h2.data_to_send()
            if data:
                peer.sendall(data)


async def h3_case(port, cert, mode, outgoing, expected):
    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN, server_name="localhost")
    config.load_verify_locations(cafile=str(cert))

    class Peer(H3Peer):
        pending_send = None

        def quic_event_received(self, event):
            super().quic_event_received(event)
            stream = self.pending_send
            if stream is not None and self.requests[stream][0].get(b":status") == b"200":
                self.pending_send = None
                self.http.send_data(stream, outgoing, end_stream=True)
                self.transmit()

    async with connect("127.0.0.1", port, configuration=config, create_protocol=Peer) as peer:
        while peer.http.received_settings is None:
            await asyncio.sleep(0.01)
        assert peer.http.received_settings.get(Setting.ENABLE_CONNECT_PROTOCOL) == 1
        stream = peer._quic.get_next_available_stream_id()
        done = asyncio.get_running_loop().create_future()
        peer.requests[stream] = ({}, bytearray(), done)
        if outgoing:
            peer.pending_send = stream
        peer.http.send_headers(stream, fields(port, mode), end_stream=not outgoing)
        peer.transmit()
        headers, body = await done
        verify(headers, body, mode, expected)


def run_case(command, out, env, version, mode, cert, key):
    out.mkdir(parents=True, exist_ok=True)
    ready = out / "ready"
    ready.unlink(missing_ok=True)
    settings = dict(env, TN_HTTP_PROTOCOLS=str(version - 1), TN_HTTP_CERT=str(cert), TN_HTTP_KEY=str(key),
                    TN_HTTP_READY=str(ready), TN_WS_MODE=mode)
    process, port = start_app(command, settings, out)
    outgoing, expected = expected_exchange(mode)
    try:
        if version == 2:
            h2_case(port, cert, mode, outgoing, expected)
        else:
            asyncio.run(asyncio.wait_for(h3_case(port, cert, mode, outgoing, expected), timeout=12))
        stdout, stderr = process.communicate(timeout=8)
        assert process.returncode == 0, (process.returncode, stdout, stderr)
    except BaseException:
        if process.poll() is None:
            process.kill()
        stdout, stderr = process.communicate(timeout=5)
        print(f"WebSocket fixture exited {process.returncode}\n{stdout}{stderr}", flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).parent / "support/websocket_stream.tn")
    args = parser.parse_args()
    compiler, out, source = args.compiler.resolve(), args.out.resolve(), args.fixture.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    key, cert, _ = certificate(out, "localhost")
    executable = out / ("ws-stream.exe" if os.name == "nt" else "ws-stream")
    subprocess.run([compiler, "buildexe", source, executable, "--verify"], check=True, cwd=out, env=env, timeout=35)
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in (2, 3):
            for mode in ("echo", "origin", "version", "mask"):
                run_case(command, out / f"{backend}-{version}-{mode}", env, version, mode, cert, key)
            print(f"PASS {backend} WebSockets over HTTP/{version}", flush=True)


if __name__ == "__main__":
    main()
