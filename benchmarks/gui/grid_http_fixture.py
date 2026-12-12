"""Run the paged grid contract against a delayed, loopback-only HTTP provider."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import subprocess
import sys
from threading import Thread
from time import sleep
from urllib.parse import parse_qs, urlsplit


class PageHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        request = urlsplit(self.path)
        if request.path != "/page":
            self.send_error(404)
            return
        try:
            start = int(parse_qs(request.query)["start"][0])
        except (KeyError, ValueError):
            self.send_error(400)
            return
        sleep(0.025)
        body = f"Remote page {start}".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), PageHandler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/page"
            subprocess.run([*sys.argv[1:], url], timeout=35, check=True)
        finally:
            server.shutdown()
            thread.join()
