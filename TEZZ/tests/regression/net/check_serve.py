"""Exercise the development server from a project outside the SDK."""

import argparse
import concurrent.futures
import contextlib
import http.client
import os
from pathlib import Path
import queue
import re
import shutil
import socket
import subprocess
import threading
import time


def request(port, path, method="GET", headers=None, host="127.0.0.1"):
    connection = http.client.HTTPConnection(host, port, timeout=4)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def check_static_validators(fetch, path, content):
    def get(method="GET", **fields):
        status, headers, body = fetch(path, method, {name.replace("_", "-"): value for name, value in fields.items()})
        return status, {name.lower(): value for name, value in headers.items()}, body

    status, headers, body = get()
    assert status == 200 and body == content
    etag, modified = headers["etag"], headers["last-modified"]
    assert etag.startswith('W/"') and headers["accept-ranges"] == "bytes"
    assert headers["cache-control"] == "private, no-cache"
    size = len(content)
    for spec, first, last in (
        ("bytes=19-34", 19, 34),
        (f"bytes={size - 4}-", size - 4, size - 1),
        ("bytes=-17000", size - 17000, size - 1),
        ("bytes=2-99999999999999999999999999", 2, size - 1),
    ):
        status, headers, body = get(Range=spec)
        assert status == 206 and body == content[first:last + 1], spec
        assert headers["content-range"] == f"bytes {first}-{last}/{size}"
        assert int(headers["content-length"]) == len(body)
    for spec in (f"bytes={size}-", "bytes=-0", "bytes=99999999999999999999999999-"):
        status, headers, body = get(Range=spec)
        assert status == 416 and headers["content-range"] == f"bytes */{size}" and not body
    for fields in (
        {"Range": "unknown=0-1"},
        {"Range": "bytes=9-1"},
        {"Range": "bytes=0-1,4-7"},
        {"Range": "bytes=0-1", "If_Range": etag},
        {"Range": "bytes=0-1", "If_Range": modified},
        {"If_None_Match": '"different"', "If_Modified_Since": modified},
    ):
        status, headers, body = get(**fields)
        assert status == 200 and "content-range" not in headers and body == content, fields
    for method, fields in (
        ("GET", {"If_None_Match": f'"old,tag", {etag[2:]}', "Range": "bytes=0-1"}),
        ("GET", {"If_None_Match": "*"}),
        ("GET", {"If_Modified_Since": modified}),
        ("HEAD", {"If_None_Match": etag}),
    ):
        status, headers, body = get(method, **fields)
        assert status == 304 and headers["etag"] == etag and not body, fields
        assert "content-length" not in headers and "content-range" not in headers
    status, headers, body = get("HEAD", Range="bytes=0-1")
    assert status == 200 and int(headers["content-length"]) == size and not body
    assert "content-range" not in headers
    return etag


@contextlib.contextmanager
def server(command, directory, env, address="127.0.0.1", scheme="http", log=None):
    process = subprocess.Popen(command, cwd=directory, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    output = queue.Queue()
    threading.Thread(target=lambda: output.put(process.stdout.readline()), daemon=True).start()
    try:
        startup = output.get(timeout=12)
        match = re.search(re.escape(scheme + "://" + address) + r":(\d+)/", startup)
        assert match, startup
        yield int(match[1])
    finally:
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               capture_output=True, timeout=8, check=False)
                if process.poll() is None:
                    process.terminate()
            else:
                process.terminate()
        try:
            remaining = process.communicate(timeout=8)[0]
        except subprocess.TimeoutExpired:
            process.kill()
            remaining = process.communicate(timeout=8)[0]
        if os.name != "nt" and process.returncode != 0:
            raise AssertionError((process.returncode, remaining))
        if log is not None:
            log.append(remaining)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, help="SDK for an isolated compiler build")
    parser.add_argument("--launcher", nargs=argparse.REMAINDER, help="Optional launcher command, such as tezz")
    args = parser.parse_args()
    out = args.out.resolve()
    directory = out / "independent web project"
    directory.mkdir(parents=True, exist_ok=True)
    compiler = args.compiler.resolve()
    alone = out / compiler.name
    shutil.copy2(compiler, alone)
    (directory / "index.html").write_text("<title>Standalone</title>", encoding="ascii")
    (directory / "asset.bin").write_bytes(b"\x00\xff" * 32768)
    (directory / "empty.bin").write_bytes(b"")
    (directory / "space name.js").write_text("export const value = 42;", encoding="ascii")
    (directory / "sample.pdf").write_bytes(b"%PDF fixture")
    (directory / "Letter & notes.docx").write_bytes(b"document")
    (directory / "sample.zip").write_bytes(b"archive")
    (directory / ".env").write_text("local-only", encoding="ascii")
    nested = directory / "nested"
    nested.mkdir(exist_ok=True)
    (nested / "index.html").write_text("nested", encoding="ascii")
    files = directory / "files"
    files.mkdir(exist_ok=True)
    (files / "sample.csv").write_text("name,value\none,1\n", encoding="ascii")
    outside = out / "outside.txt"
    outside.write_text("outside web root", encoding="ascii")
    link = directory / "external.txt"
    try:
        if not link.is_symlink():
            link.symlink_to(outside)
        hidden_link = directory / "visible.txt"
        if not hidden_link.is_symlink():
            hidden_link.symlink_to(directory / ".env")
        symlink = True
    except OSError:
        symlink = False
    env = dict(os.environ, TN_ASYNC_THREADS="1")
    for name in ("TEZZ_SDK_ROOT", "TEZZ_SDK_DIR", "TEZZ_LIB_PATH", "TEZZC"):
        env.pop(name, None)

    log = []
    with server([alone, "serve", "0", "--spa"], directory, env, log=log) as port:
        assert request(port, "/")[2] == b"<title>Standalone</title>"
        status, _, listing = request(port, "/?list")
        assert status == 200 and b"sample.pdf" in listing and b"sample.zip" in listing
        assert b"Letter%20%26%20notes.docx" in listing and b"Letter &amp; notes.docx" in listing
        assert b".env" not in listing
        status, headers, _ = request(port, "/?list", headers={"If-None-Match": "*", "Range": "bytes=0-1"})
        assert status == 200 and headers["Cache-Control"] == "no-store" and "ETag" not in headers
        assert request(port, "/files/")[0] == 200 and b"sample.csv" in request(port, "/files/")[2]
        for name, mime, body in (
            ("sample.pdf", "application/pdf", b"%PDF fixture"),
            ("Letter%20%26%20notes.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"document"),
            ("sample.zip", "application/zip", b"archive"),
        ):
            status, headers, served = request(port, "/" + name)
            assert status == 200 and headers["Content-Type"] == mime and served == body
        with socket.create_connection(("127.0.0.1", port), timeout=4) as slow:
            slow.sendall(b"GET / HTTP/1.1\r\n")
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                responses = list(pool.map(lambda _: request(port, "/asset.bin"), range(12)))
            assert all(status == 200 and body == b"\x00\xff" * 32768 for status, _, body in responses)
        status, headers, body = request(port, "/asset.bin?cache=0", "HEAD")
        assert status == 200 and headers["Content-Length"] == "65536" and not body
        etag = check_static_validators(
            lambda path, method, headers: request(port, path, method, headers),
            "/asset.bin?range=1", b"\x00\xff" * 32768,
        )
        asset = directory / "asset.bin"
        modified_ns = asset.stat().st_mtime_ns
        asset.write_bytes(b"\xff\x00" * 32768)
        os.utime(asset, ns=(modified_ns + 1_000_000_000, modified_ns + 1_000_000_000))
        status, headers, body = request(port, "/asset.bin", headers={"If-None-Match": etag})
        assert status == 200 and headers["ETag"] != etag and body == asset.read_bytes()
        status, headers, body = request(port, "/empty.bin", headers={"Range": "bytes=0-1"})
        assert status == 416 and headers["Content-Range"] == "bytes */0" and not body
        assert request(port, "/space%20name.js")[1]["Content-Type"].startswith("text/javascript")
        assert request(port, "/nested/")[2] == b"nested"
        status, headers, body = request(port, "/nested?mode=dev")
        assert status == 308 and headers["Location"] == "/nested/?mode=dev" and not body
        assert request(port, "/profile/settings", headers={"Accept": "text/html"})[0] == 200
        assert request(port, "/profile/settings/", headers={"Accept": "text/html"})[0] == 200
        assert request(port, "/profile/settings")[0] == 404
        assert request(port, "/missing.css", headers={"Accept": "text/html"})[0] == 404
        for path in ("/.env", "/%2e%2e/outside.txt", "/%2Foutside.txt", "/asset.bin:ads"):
            assert request(port, path)[0] in (400, 403)
        if symlink:
            assert request(port, "/external.txt")[0] in (403, 404)
            assert request(port, "/visible.txt")[0] in (403, 404)
        assert request(port, "/", headers={"Host": "elsewhere.invalid"})[0] == 403
        assert request(port, "/", "POST")[0] == 405
        conflict = subprocess.run([alone, "serve", str(port), "--static"], cwd=directory, env=env,
                                  capture_output=True, text=True, timeout=5)
        assert conflict.returncode != 0 and "cannot listen" in conflict.stderr
    print("PASS binary-only serve, assets, SPA, concurrency and root boundaries")
    assert "GET /sample.pdf HTTP/1.1 200 12 bytes" in log[0], log
    assert "POST / HTTP/1.1 405" in log[0], log
    assert "GET /asset.bin HTTP/1.1 206 16 bytes" in log[0], log
    with server([alone, "serve", "0", "--list"], directory, env) as port:
        assert b"sample.pdf" in request(port, "/")[2]
    print("PASS directory listings, document downloads and request logs")

    with server([alone, "serve", "--port", "0", "--root", directory], out, env) as port:
        assert request(port, "/")[2] == b"<title>Standalone</title>"
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(("::1", 0))
        ipv6 = True
    except OSError:
        ipv6 = False
    if ipv6:
        with server([alone, "serve", "--port", "0", "--host", "::1", "--static"],
                    directory, env, "[::1]") as port:
            assert request(port, "/", host="::1")[2] == b"<title>Standalone</title>"
    print("PASS explicit web root and available loopback addresses")

    script = directory / "server.tn"
    script.write_text('extern fn get_env(name:str) -> str\n'
                      'extern fn args_count() -> int\nextern fn arg(index:int) -> str\n'
                      'fn main() -> int:\n  say(get_env("PORT"), get_env("TEZZ_HOST"), args_count(), arg(0))\n  ret 0\n',
                      encoding="ascii")
    if args.sdk:
        env["TEZZ_SDK_ROOT"] = str(args.sdk.resolve())
    result = subprocess.run([compiler, "serve", "9123", "--host", "localhost", "--", "project arg"],
                            cwd=directory, env=env, capture_output=True, text=True, timeout=8)
    assert result.returncode == 0 and all(s in result.stdout for s in ("9123", "localhost", "project arg")), result
    print("PASS project script and forwarded settings")
    with socket.create_server(("127.0.0.1", 0)) as reserved:
        port = reserved.getsockname()[1]
    script.write_text('import "net"\nextern fn get_env(name:str) -> str\n'
                      'fn main() -> int:\n'
                      '  listener:int = net.http_server_listen(get_env("TEZZ_HOST"), net._parse_int_dec(get_env("TEZZ_PORT")), 4)\n'
                      '  if listener < 0: ret 1\n  defer net.close(listener)\n'
                      '  result:int = net.http_server_serve_route_once(listener, 4000, 4096, "GET", "/health", 200, "text/plain", "healthy")\n'
                      '  if result != 1: ret 2\n  say("app GET /health 200")\n  ret 0\n',
                      encoding="ascii")
    with subprocess.Popen([compiler, "serve", str(port)], cwd=directory, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as app:
        deadline = time.monotonic() + 10
        try:
            while True:
                try:
                    status, _, body = request(port, "/health")
                    break
                except ConnectionRefusedError:
                    if app.poll() is not None or time.monotonic() >= deadline:
                        if app.poll() is None:
                            app.kill()
                        raise AssertionError(app.communicate(timeout=3)) from None
                    time.sleep(0.025)
            assert status == 200 and body == b"healthy"
            stdout, stderr = app.communicate(timeout=5)
            assert app.returncode == 0 and "app GET /health 200" in stdout, (stdout, stderr)
        finally:
            if app.poll() is None:
                app.kill()
    print("PASS TezzNative app route from a standalone project")
    if args.launcher:
        for command in ("serve", "server"):
            with server([*args.launcher, command, "--port", "0", "--static"], directory, os.environ.copy()) as port:
                assert request(port, "/")[2] == b"<title>Standalone</title>"
                status, headers, body = request(port, "/asset.bin", headers={"Range": "bytes=1-3"})
                assert status == 206 and headers["Content-Range"] == "bytes 1-3/65536" and body == b"\x00\xff\x00"
        print("PASS tezz serve and server from a standalone project")


if __name__ == "__main__":
    main()
