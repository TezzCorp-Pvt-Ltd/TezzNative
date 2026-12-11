"""Verify image and HTML transfers with independent X11 or Wayland clients."""

import argparse
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import time
import zlib


TITLE = "TezzNative clipboard test"
FALLBACK = b"TezzNative clipboard sample"


def sample_png():
    width, height = 192, 128
    random_bytes = random.Random(4286).randbytes(width * height * 4)
    rows = b"".join(b"\0" + random_bytes[i:i + width * 4] for i in range(0, len(random_bytes), width * 4))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def until(check, description):
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        try:
            if check():
                return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        time.sleep(0.04)
    raise AssertionError(description)


def terminate(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def read_clipboard(backend, mime):
    if backend == "x11":
        command = ["xclip", "-selection", "clipboard", "-out", "-target", mime]
    else:
        command = ["wl-paste", "--no-newline", "--type", mime]
    return subprocess.check_output(command, stderr=subprocess.DEVNULL, timeout=1.5)


def write_clipboard(backend, mime, path):
    if backend == "x11":
        command = ["xclip", "-selection", "clipboard", "-in", "-quiet", "-target", mime]
    else:
        command = ["wl-copy", "--foreground", "--type", mime]
    with path.open("rb") as stream:
        return subprocess.Popen(command, stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def copy_key(backend):
    if backend == "x11":
        window = subprocess.check_output(
            ["xdotool", "search", "--onlyvisible", "--name", f"^{TITLE}$"], timeout=1
        ).splitlines()[-1]
        subprocess.run(["xdotool", "windowfocus", window.decode(), "key", "s"], check=True, timeout=1)
    else:
        socket = os.environ.get("SWAYSOCK")
        if not socket:
            socket = next(Path(os.environ["XDG_RUNTIME_DIR"]).glob("sway-ipc.*.sock"), None)
        if not socket:
            return False
        tree = subprocess.check_output(["swaymsg", "-s", str(socket), "-t", "get_tree"], timeout=1)
        if TITLE.encode() not in tree:
            return False
        subprocess.run(["swaymsg", "-s", str(socket), f'[title="{TITLE}"] focus'],
                       check=True, timeout=1, stdout=subprocess.DEVNULL)
        subprocess.run(["wtype", "-s", "350", "s", "-s", "250"], check=True, timeout=2)
    return True


def test_format(backend, command, format_name, outbound_mime, inbound_mime, path):
    payload = path.read_bytes()
    owner = write_clipboard(backend, inbound_mime, path)
    try:
        until(lambda: read_clipboard(backend, inbound_mime) == payload, "External clipboard source did not respond")
        paste = subprocess.run(command + ["paste", format_name, str(path)], capture_output=True, timeout=9)
        assert paste.returncode == 0 and b"CLIPBOARD_PASTED" in paste.stdout, (paste.returncode, paste.stdout, paste.stderr)
    finally:
        terminate(owner)

    copy = subprocess.Popen(command + ["copy", format_name, str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        until(lambda: copy_key(backend), "Could not send input to TezzNative window")
        text_mime = "UTF8_STRING" if backend == "x11" else "text/plain;charset=utf-8"
        until(lambda: read_clipboard(backend, text_mime) == FALLBACK, "External client could not copy the text fallback")
        assert read_clipboard(backend, outbound_mime) == payload
        when_closed, error = copy.communicate(timeout=7)
        assert copy.returncode == 0 and b"CLIPBOARD_COPIED" in when_closed, (copy.returncode, when_closed, error)
    except (AssertionError, subprocess.SubprocessError) as failure:
        terminate(copy)
        stdout, stderr = copy.communicate()
        raise AssertionError((str(failure), copy.returncode, stdout, stderr[-6000:])) from failure
    finally:
        terminate(copy)
    print(f"PASS {backend} independent {format_name} copy and paste ({len(payload)} bytes)", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=("x11", "wayland"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error("supply a built clipboard contract or a tezzc run command")
    with tempfile.TemporaryDirectory(prefix="tezz-clipboard-") as tmp:
        html = Path(tmp) / "fixture.html"
        png = Path(tmp) / "fixture.png"
        html.write_bytes("<b>Café – clipboard ✓</b>".encode())
        png.write_bytes(sample_png())
        test_format(args.backend, args.command, "html", "text/html", "text/html;charset=utf-8", html)
        test_format(args.backend, args.command, "png", "image/png", "image/png", png)


if __name__ == "__main__":
    main()
