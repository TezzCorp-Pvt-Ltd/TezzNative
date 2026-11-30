"""Verify streaming uploads and downloads with independent HTTP/2 and HTTP/3 peers."""

import argparse
import asyncio
import os
from pathlib import Path
import socket
import ssl
import subprocess

from aioquic.asyncio import connect
from aioquic.h3.connection import H3_ALPN
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamReset as QuicStreamReset
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, ResponseReceived, StreamEnded, StreamReset

from check_http_listeners import H3Peer, fields, h2_frames, start_app
from check_tls import ROOT, certificate


PAYLOAD = (b"A\x00\xffB" + bytes(range(256)) * 384)


def h2_upload(port, cert, cancel):
    tls = ssl.create_default_context(cafile=cert)
    tls.set_alpn_protocols(["h2"])
    with socket.create_connection(("127.0.0.1", port), timeout=6) as raw, tls.wrap_socket(raw, server_hostname="localhost") as peer:
        h2 = H2Connection(config=H2Configuration(client_side=True))
        h2.initiate_connection()
        path = b"/cancel" if cancel else b"/relay"
        h2.send_headers(1, fields(port, path, b"POST", [], False))
        offset = 0
        if not cancel:
            h2.send_data(1, PAYLOAD[:4])
            offset = 4
        peer.sendall(h2.data_to_send())
        incoming, result = bytearray(), bytearray()
        while True:
            block = peer.recv(65536)
            assert block, (cancel, len(result))
            incoming.extend(block)
            for frame in h2_frames(incoming):
                if frame[3] == 7:
                    continue
                for event in h2.receive_data(frame):
                    if isinstance(event, ResponseReceived):
                        assert dict(event.headers)[b":status"] == b"200"
                    elif isinstance(event, DataReceived):
                        result.extend(event.data)
                        h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                    elif isinstance(event, StreamReset):
                        assert cancel, event
                        return
                    elif isinstance(event, StreamEnded):
                        assert not cancel and result == PAYLOAD
                        return
            if len(result) >= 4:
                assert result[:4] == PAYLOAD[:4]
                while offset < len(PAYLOAD):
                    count = min(h2.local_flow_control_window(1), h2.max_outbound_frame_size, len(PAYLOAD) - offset)
                    if count <= 0:
                        break
                    next_offset = offset + count
                    h2.send_data(1, PAYLOAD[offset:next_offset], end_stream=next_offset == len(PAYLOAD))
                    offset = next_offset
            pending = h2.data_to_send()
            if pending:
                peer.sendall(pending)


async def h3_upload(port, cert, cancel):
    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN, server_name="localhost")
    config.load_verify_locations(cafile=str(cert))
    async with connect("127.0.0.1", port, configuration=config, create_protocol=H3Peer) as peer:
        stream = peer._quic.get_next_available_stream_id()
        done = asyncio.get_running_loop().create_future()
        peer.requests[stream] = ({}, bytearray(), done)
        path = b"/cancel" if cancel else b"/relay"
        peer.http.send_headers(stream, fields(port, path, b"POST", [], False))
        if not cancel:
            def send_rest(data):
                if len(peer.requests[stream][1]) >= 4:
                    assert peer.requests[stream][1][:4] == PAYLOAD[:4]
                    peer.on_data = None
                    peer.http.send_data(stream, PAYLOAD[4:], end_stream=True)
                    peer.transmit()

            peer.on_data = send_rest
            peer.http.send_data(stream, PAYLOAD[:4], end_stream=False)
        peer.transmit()
        try:
            headers, result = await asyncio.wait_for(done, timeout=7)
        except AssertionError as error:
            assert cancel and isinstance(error.args[0], QuicStreamReset), error
        else:
            assert not cancel and headers[b":status"] == b"200" and result == PAYLOAD


def check_case(command, out, env, cert, key, version, cancel):
    out.mkdir(parents=True, exist_ok=True)
    ready = out / "ready"
    ready.unlink(missing_ok=True)
    settings = dict(env, TN_HTTP_PROTOCOLS=str(version - 1), TN_HTTP_CERT=str(cert), TN_HTTP_KEY=str(key),
                    TN_HTTP_READY=str(ready))
    app, port = start_app(command, settings, out)
    try:
        if version == 2:
            h2_upload(port, cert, cancel)
        else:
            asyncio.run(asyncio.wait_for(h3_upload(port, cert, cancel), timeout=12))
        stdout, stderr = app.communicate(timeout=8)
        assert app.returncode == 0, (app.returncode, stdout, stderr)
    except BaseException:
        if app.poll() is None:
            app.kill()
        stdout, stderr = app.communicate(timeout=5)
        print(f"Upload fixture exited {app.returncode}\n{stdout}{stderr}", flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).parent / "support/http_request_stream.tn")
    args = parser.parse_args()
    compiler, out, source = args.compiler.resolve(), args.out.resolve(), args.fixture.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    key, cert, _ = certificate(out, "localhost")
    executable = out / ("request-stream.exe" if os.name == "nt" else "request-stream")
    subprocess.run([compiler, "buildexe", source, executable, "--verify"], env=env, cwd=out, check=True, timeout=35)
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", source, f"--{backend}"]
        for version in (2, 3):
            for case in ("relay", "cancel"):
                check_case(command, out / f"{backend}-{version}-{case}", env, cert, key, version, case == "cancel")
            print(f"PASS {backend} HTTP/{version} request streaming and cancellation", flush=True)


if __name__ == "__main__":
    main()
