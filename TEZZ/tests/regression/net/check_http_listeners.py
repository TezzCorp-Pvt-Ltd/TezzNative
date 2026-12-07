"""Interop for TezzNative HTTP/2 and HTTP/3 server listeners."""

import argparse
import asyncio
import contextlib
import os
from pathlib import Path
import socket
import ssl
import subprocess
import time

from aioquic.asyncio import QuicConnectionProtocol, connect
from aioquic.h3.connection import H3_ALPN, H3Connection, MessageError
from aioquic.h3.events import DataReceived as H3Data, HeadersReceived
from aioquic.quic.events import ConnectionTerminated, StreamReset as QuicStreamReset
from aioquic.quic.configuration import QuicConfiguration
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, ResponseReceived, StreamEnded, StreamReset

from check_serve import check_static_validators, server
from check_tls import ROOT, certificate, run


PAYLOAD = b"A\x00\xffB"
TRAILERS = [(b"x-finished", b"yes")]


def fields(port, path, method, extra, cleartext):
    return [(b":method", method), (b":scheme", b"http" if cleartext else b"https"),
            (b":authority", f"localhost:{port}".encode()), (b":path", path), *extra]


def query(path, method=b"GET", body=b"", extra=(), trailers=()):
    return path, method, body, extra, trailers


def h2_frames(buffer):
    while len(buffer) >= 9:
        size = int.from_bytes(buffer[:3], "big") + 9
        if len(buffer) < size:
            return
        frame = bytes(buffer[:size])
        del buffer[:size]
        yield frame


def h2_exchange(port, cert, requests, cleartext=False, on_data=None):
    context = ssl.create_default_context(cafile=cert)
    context.set_alpn_protocols(["h2"])
    with contextlib.ExitStack() as stack:
        raw = stack.enter_context(socket.create_connection(("127.0.0.1", port), timeout=5))
        peer = raw if cleartext else stack.enter_context(context.wrap_socket(raw, server_hostname="localhost"))
        if not cleartext:
            assert peer.selected_alpn_protocol() == "h2"
        h2 = H2Connection(config=H2Configuration(client_side=True))
        h2.initiate_connection()
        replies = {}
        finished = set()
        for path, method, body, extra, trailers in requests:
            stream = h2.get_next_available_stream_id()
            replies[stream] = ({}, bytearray())
            h2.send_headers(stream, fields(port, path, method, extra, cleartext), end_stream=not body and not trailers)
            if body:
                h2.send_data(stream, body, end_stream=not trailers)
            if trailers:
                h2.send_headers(stream, trailers, end_stream=True)
        peer.sendall(h2.data_to_send())
        buffer = bytearray()
        while len(finished) < len(replies):
            data = peer.recv(65536)
            assert data, replies
            buffer.extend(data)
            for frame in h2_frames(buffer):
                # hyper-h2 enters CLOSED on GOAWAY. Keep decoding streams the peer
                # explicitly allowed to finish during a graceful shutdown.
                if frame[3] == 7:
                    last = int.from_bytes(frame[9:13], "big") & 0x7fffffff
                    assert len(frame) >= 17 and int.from_bytes(frame[13:17], "big") == 0, frame
                    assert all(stream <= last for stream in replies.keys() - finished), last
                    continue
                for event in h2.receive_data(frame):
                    if isinstance(event, ResponseReceived):
                        replies[event.stream_id][0].update(event.headers)
                    elif isinstance(event, DataReceived):
                        replies[event.stream_id][1].extend(event.data)
                        if on_data:
                            on_data(event.data)
                        h2.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                    elif isinstance(event, StreamEnded):
                        finished.add(event.stream_id)
                    elif isinstance(event, StreamReset):
                        raise AssertionError(event)
            pending = h2.data_to_send()
            if pending and len(finished) < len(replies):
                peer.sendall(pending)
        return [(headers, bytes(body)) for headers, body in replies.values()]


class HeadAwareH3(H3Connection):
    def __init__(self, quic):
        super().__init__(quic)
        self.head_streams = set()

    def _check_content_length(self, stream):
        # HEAD carries the length a GET would send, even though the body is empty.
        if stream.stream_id in self.head_streams:
            if stream.content_length:
                raise MessageError("HEAD response carried data")
        else:
            super()._check_content_length(stream)


class H3Peer(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.http = HeadAwareH3(self._quic)
        self.requests = {}
        self.on_data = None

    def quic_event_received(self, event):
        if isinstance(event, (ConnectionTerminated, QuicStreamReset)):
            for stream, (_, _, done) in self.requests.items():
                if not done.done() and (isinstance(event, ConnectionTerminated) or event.stream_id == stream):
                    done.set_exception(AssertionError(event))
        for item in self.http.handle_event(event):
            if not isinstance(item, (HeadersReceived, H3Data)) or item.stream_id not in self.requests:
                continue
            headers, body, done = self.requests[item.stream_id]
            if isinstance(item, HeadersReceived):
                headers.update(item.headers)
            elif isinstance(item, H3Data):
                body.extend(item.data)
                if self.on_data:
                    self.on_data(item.data)
            if item.stream_ended and not done.done():
                done.set_result((headers, bytes(body)))

    async def exchange(self, port, requests, on_data=None):
        self.on_data = on_data
        pending = []
        for path, method, body, extra, trailers in requests:
            stream = self._quic.get_next_available_stream_id()
            done = asyncio.get_running_loop().create_future()
            self.requests[stream] = ({}, bytearray(), done)
            if method == b"HEAD":
                self.http.head_streams.add(stream)
            pending.append(done)
            self.http.send_headers(stream, fields(port, path, method, extra, False), end_stream=not body and not trailers)
            if body:
                self.http.send_data(stream, body, end_stream=not trailers)
            if trailers:
                self.http.send_headers(stream, trailers, end_stream=True)
        self.transmit()
        return await asyncio.wait_for(asyncio.gather(*pending), timeout=8)


async def h3_exchange(port, cert, requests, on_data=None):
    config = QuicConfiguration(is_client=True, alpn_protocols=H3_ALPN, server_name="localhost")
    config.load_verify_locations(cafile=str(cert))
    async def exchange():
        async with connect("127.0.0.1", port, configuration=config, create_protocol=H3Peer) as peer:
            return await peer.exchange(port, requests, on_data)
    return await asyncio.wait_for(exchange(), timeout=12)


def exchange(version, port, cert, requests, cleartext=False, on_data=None):
    if version == 2:
        return h2_exchange(port, cert, requests, cleartext, on_data)
    return asyncio.run(h3_exchange(port, cert, requests, on_data))


def start_app(command, config, directory):
    app = subprocess.Popen(command, cwd=directory, env=config, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
    ready = Path(config["TN_HTTP_READY"])
    deadline = time.monotonic() + 12
    while app.poll() is None and time.monotonic() < deadline:
        if ready.exists():
            value = ready.read_text().strip()
            if value.isdecimal() and int(value) > 0:
                return app, int(value)
        time.sleep(0.025)
    if app.poll() is None:
        app.kill()
    raise AssertionError((app.returncode, app.communicate(timeout=5)))


def check_app(command, protocols, env, directory, cert, key):
    directory.mkdir(parents=True, exist_ok=True)
    ready = directory / "ready"
    ready.unlink(missing_ok=True)
    config = dict(env, TN_HTTP_PROTOCOLS=str(protocols), TN_HTTP_CERT=str(cert), TN_HTTP_KEY=str(key),
                  TN_HTTP_READY=str(ready))
    app, port = start_app(command, config, directory)
    try:
        for version in ((2, 3) if protocols == 3 else (3,) if protocols == 2 else (2,)):
            oversized = exchange(version, port, cert, [
                query(b"/oversized", b"POST", b"x" * 17, [(b"content-length", b"17")]),
                query(b"/oversized", b"POST", b"x" * 17),
            ], protocols == 4)
            assert all(headers[b":status"] == b"413" for headers, _ in oversized), oversized
            request = query(b"/echo?binary=1", b"POST", PAYLOAD, [(b"content-length", b"4")], TRAILERS)
            results = exchange(version, port, cert, [request, request], protocols == 4)
            for headers, body in results:
                assert headers[b":status"] == b"201" and body == PAYLOAD, (headers, body)
                assert headers[b"x-tezz-protocol"] == str(version).encode(), headers
                if protocols == 3 and version == 2:
                    assert headers[b"alt-svc"].startswith(f'h3=":{port}"'.encode()), headers
        stdout, stderr = app.communicate(timeout=8)
        assert app.returncode == 0, (app.returncode, stdout, stderr)
    except BaseException:
        if app.poll() is None:
            app.kill()
        stdout, stderr = app.communicate(timeout=5)
        print(f"Server exited {app.returncode}\n{stdout}{stderr}", flush=True)
        raise


@contextlib.contextmanager
def reserve_udp_with_free_tcp():
    for _ in range(16):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            # Windows can allocate UDP ephemeral ports that are excluded for TCP.
            with socket.create_server(("127.0.0.1", 0)) as tcp:
                address = tcp.getsockname()
                try:
                    udp.bind(address)
                except OSError:
                    continue
            port = address[1]
            yield port
            return
    raise RuntimeError("Could not reserve an available UDP port with a free TCP port")


def check_cli(command, out, env, cert, key):
    site = out / "static site"
    site.mkdir(exist_ok=True)
    index = b"<title>Protocol test</title>"
    asset = bytes(range(256)) * 8192
    (site / "index.html").write_bytes(index)
    (site / "asset.bin").write_bytes(asset)
    (site / "range.bin").write_bytes(asset[:65536])
    nested = site / "nested"
    nested.mkdir(exist_ok=True)
    (nested / "index.html").write_bytes(b"nested")
    protected = site / "credential-link.txt"
    try:
        protected.unlink(missing_ok=True)
        os.link(key, protected)
    except OSError:
        pass
    inside_key = site / "inside.key"
    inside_key.write_bytes(key.read_bytes())
    common = [*command, "serve", "0", "--root", site, "--spa"]
    rejected = run([*common, "--http2", "--cert", cert, "--key", inside_key], env, out)
    assert rejected["exit"] != 0 and "outside the served directory" in rejected["stderr"], rejected
    inside_key.unlink()
    with reserve_udp_with_free_tcp() as busy:
        conflict = run([*command, "serve", str(busy), "--root", site, "--http2", "--http3",
                        "--cert", cert, "--key", key], env, out)
        assert conflict["exit"] != 0 and "cannot start listener" in conflict["stderr"], conflict
        with socket.create_server(("127.0.0.1", busy)):
            pass
    log = []
    with server([*common, "--http2", "--http3", "--cert", cert, "--key", key], out, env,
                scheme="https", log=log) as port:
        for version in (2, 3):
            results = exchange(version, port, cert, [
                query(b"/asset.bin", b"HEAD"), query(b"/asset.bin"),
                query(b"/profile", extra=[(b"accept", b"text/html")]), query(b"/nested?test=1"),
                query(b"/credential-link.txt"), query(b"/", b"POST"), query(b"/?list"),
            ])
            assert results[0][0][b":status"] == b"200" and results[0][1] == b""
            assert results[0][0][b"content-length"] == str(len(asset)).encode()
            assert results[1][0][b":status"] == b"200" and results[1][1] == asset
            assert results[2][1] == index
            assert results[3][0][b":status"] == b"308" and results[3][0][b"location"] == b"/nested/?test=1"
            assert results[4][0][b":status"] in (b"403", b"404")
            assert results[5][0][b":status"] == b"405" and results[5][0][b"allow"] == b"GET, HEAD"
            assert b"asset.bin" in results[6][1] and b"credential-link.txt" not in results[6][1]
            if version == 2:
                assert results[2][0][b"alt-svc"].startswith(f'h3=":{port}"'.encode())

            def fetch(path, method, fields):
                extra = [(name.lower().encode(), value.encode()) for name, value in fields.items()]
                (headers, body), = exchange(version, port, cert, [query(path.encode(), method.encode(), extra=extra)])
                return int(headers[b":status"]), {name.decode(): value.decode() for name, value in headers.items()}, body

            check_static_validators(fetch, "/range.bin", asset[:65536])
            print(f"PASS standalone HTTP/{version} static streaming, ranges, caching, HEAD, SPA and key protection", flush=True)
    for version in (2, 3):
        assert f"GET /asset.bin HTTP/{version} 200 {len(asset)} bytes" in log[0], log
    with server([*common, "--h2c"], out, env) as port:
        result, partial = h2_exchange(port, cert, [query(b"/"), query(b"/range.bin", extra=[(b"range", b"bytes=1-4")])],
                                      cleartext=True)
        assert result[0][b":status"] == b"200" and result[1] == index
        assert partial[0][b":status"] == b"206" and partial[1] == asset[1:5]
    print("PASS standalone HTTP/2 prior knowledge", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=ROOT)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--launcher", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    compiler, out = args.compiler.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = args.fixture or Path(__file__).parent.resolve() / "support/http_listener.tn"
    source = source.resolve()
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk.resolve()), TN_ASYNC_THREADS="1")
    executable = out / ("http-listener.exe" if os.name == "nt" else "http-listener")
    built = run([compiler, "buildexe", source, executable, "--verify"], env, out)
    assert built["exit"] == 0, built
    provider = out / ("tezzhttp.dll" if os.name == "nt" else "libtezzhttp.so")
    assert provider.is_file(), "buildexe did not deploy the listener provider"
    key, cert, _ = certificate(out, "localhost")
    for backend in ("bc", "ir", "native"):
        command = [executable] if backend == "native" else [compiler, "run", f"--{backend}", source]
        for protocols in (1, 2, 3, 4):
            check_app(command, protocols, env, out / f"{backend}-{protocols}", cert, key)
            print(f"PASS {backend} protocol mask {protocols}, concurrent streams, binary data and trailers", flush=True)
    check_cli([compiler], out, env, cert, key)
    if args.launcher:
        launcher_out = out / "tezz"
        launcher_out.mkdir(exist_ok=True)
        check_cli(args.launcher, launcher_out, env, cert, key)


if __name__ == "__main__":
    main()
