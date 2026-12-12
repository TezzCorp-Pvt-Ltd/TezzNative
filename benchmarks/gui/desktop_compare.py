"""Measure first visible frame, idle resources and desktop input response on Windows."""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
import math
from pathlib import Path
import statistics
import subprocess
import time

import psutil


def function(library, name, result, *args):
    call = getattr(library, name)
    call.restype = result
    call.argtypes = args
    return call


class Desktop:
    def __init__(self):
        user = c.windll.user32
        function(user, "SetProcessDpiAwarenessContext", w.BOOL, w.HANDLE)(-4)
        self.get_window = function(user, "FindWindowW", w.HWND, w.LPCWSTR, w.LPCWSTR)
        self.client = function(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
        self.screen = function(user, "ClientToScreen", w.BOOL, w.HWND, c.POINTER(w.POINT))
        self.dpi = function(user, "GetDpiForWindow", w.UINT, w.HWND)
        self.get_dc = function(user, "GetDC", w.HDC, w.HWND)
        self.release_dc = function(user, "ReleaseDC", c.c_int, w.HWND, w.HDC)
        self.raise_window = function(user, "SetWindowPos", w.BOOL, w.HWND, w.HWND, c.c_int,
                                     c.c_int, c.c_int, c.c_int, w.UINT)
        self.foreground = function(user, "SetForegroundWindow", w.BOOL, w.HWND)
        self.post = function(user, "PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
        self.child = function(user, "ChildWindowFromPointEx", w.HWND, w.HWND, w.POINT, w.UINT)
        self.convert = function(user, "MapWindowPoints", c.c_int, w.HWND, w.HWND, c.POINTER(w.POINT), w.UINT)

    def measure_geometry(self, window):
        origin, area = w.POINT(0, 0), w.RECT()
        if not self.screen(window, c.byref(origin)) or not self.client(window, c.byref(area)):
            raise RuntimeError("Unable to read client bounds")
        dpi = self.dpi(window)
        scale = dpi / 96
        return origin, (area.right, area.bottom), dpi, scale

    def place(self, window):
        origin, size, dpi, scale = self.measure_geometry(window)
        outer = w.RECT()
        get_window_rect = function(c.windll.user32, "GetWindowRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
        if not get_window_rect(window, c.byref(outer)):
            raise RuntimeError("Unable to place benchmark window")
        width = round(640 * scale) + outer.right - outer.left - size[0]
        height = round(480 * scale) + outer.bottom - outer.top - size[1]
        if not self.raise_window(window, -1, 70, 70, width, height, 0x40):
            raise RuntimeError("Unable to resize benchmark window")
        self.foreground(window)
        return self.measure_geometry(window)

    def input_at(self, window, x, y):
        point = w.POINT(x, y)
        target = self.child(window, point, 1 | 2 | 4) or window
        self.convert(window, target, c.byref(point), 1)
        return target, (point.y & 65535) << 16 | (point.x & 65535)


class Capture:
    def __init__(self, desktop, window):
        self.desktop, self.window = desktop, window
        gdi = c.windll.gdi32
        self.print_window = function(c.windll.user32, "PrintWindow", w.BOOL, w.HWND, w.HDC, w.UINT)
        self.create_dc = function(gdi, "CreateCompatibleDC", w.HDC, w.HDC)
        self.create_bitmap = function(gdi, "CreateCompatibleBitmap", w.HBITMAP, w.HDC, c.c_int, c.c_int)
        self.select = function(gdi, "SelectObject", w.HANDLE, w.HDC, w.HANDLE)
        self.delete_bitmap = function(gdi, "DeleteObject", w.BOOL, w.HANDLE)
        self.delete_dc = function(gdi, "DeleteDC", w.BOOL, w.HDC)
        self.get_pixel = function(gdi, "GetPixel", w.DWORD, w.HDC, c.c_int, c.c_int)
        self.dc = None
        self.size = None

    def resize(self, size):
        if self.size == size:
            return
        self.close()
        source = self.desktop.get_dc(self.window)
        if not source:
            raise RuntimeError("Unable to open window capture")
        try:
            self.dc = self.create_dc(source)
            self.bitmap = self.create_bitmap(source, *size)
        finally:
            self.desktop.release_dc(self.window, source)
        if not self.dc or not self.bitmap:
            if self.bitmap:
                self.delete_bitmap(self.bitmap)
            if self.dc:
                self.delete_dc(self.dc)
            self.dc = None
            raise RuntimeError("Unable to allocate window capture")
        self.previous = self.select(self.dc, self.bitmap)
        self.size = size

    def pixel(self, point):
        # Capture the compositor's whole client surface, including GPU paths.
        if not self.print_window(self.window, self.dc, 3):
            return 0xffffffff
        return self.get_pixel(self.dc, *point)

    def close(self):
        if self.dc:
            self.select(self.dc, self.previous)
            self.delete_bitmap(self.bitmap)
            self.delete_dc(self.dc)
            self.dc = None
        self.size = None


GREEN = 0x50b000
ORANGE = 0x0040ff


def wait_for(probe, seconds, description):
    deadline = time.perf_counter() + seconds
    while time.perf_counter() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(0.0005)
    raise RuntimeError(f"Timed out waiting for {description}")


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def run(desktop, title, command, count, idle_seconds):
    started = time.perf_counter()
    process = subprocess.Popen(command, cwd=Path(command[0]).parent)
    window = None
    capture = None
    try:
        window = wait_for(lambda: desktop.get_window(None, title), 15, title)
        desktop.raise_window(window, -1, 70, 70, 0, 0, 0x0041)
        capture = Capture(desktop, window)

        def first():
            _, size, _, scale = desktop.measure_geometry(window)
            if min(size) < 1:
                return False
            capture.resize(size)
            return capture.pixel((round(8 * scale), round(8 * scale))) == GREEN

        wait_for(first, 15, f"the first visible frame for {title}")
        startup = (time.perf_counter() - started) * 1000
        origin, size, dpi, scale = desktop.place(window)
        if size != (round(640 * scale), round(480 * scale)):
            raise RuntimeError(f"Unexpected client size {size} at {dpi} DPI")
        capture.resize(size)
        scroll_marker = (round(8 * scale), round(8 * scale))
        input_marker = (round(28 * scale), round(8 * scale))
        x, y = round(200 * scale), round(50 * scale)
        target_window, click_point = desktop.input_at(window, x, y)
        wheel_point = ((origin.y + y) & 65535) << 16 | ((origin.x + x) & 65535)
        resource = psutil.Process(process.pid)
        time.sleep(0.3)
        start_cpu = resource.cpu_times()
        time.sleep(idle_seconds)
        end_cpu = resource.cpu_times()
        idle_cpu = (end_cpu.user + end_cpu.system - start_cpu.user - start_cpu.system) * 100 / idle_seconds
        idle_memory = resource.memory_info().rss / (1024 * 1024)
        idle_private = resource.memory_info().private / (1024 * 1024)

        def sample(marker, action, interval):
            elapsed, visible = [], []
            target = time.perf_counter()
            for index in range(count + 4):
                time.sleep(max(0, target - time.perf_counter()))
                prior = capture.pixel(marker)
                if prior not in (GREEN, ORANGE):
                    raise RuntimeError(f"Unexpected marker {prior:06x} for {title}")
                expected = ORANGE if prior == GREEN else GREEN
                sent = time.perf_counter()
                action()
                wait_for(lambda: capture.pixel(marker) == expected, 4, f"input {index} for {title}")
                now = time.perf_counter()
                if index >= 4:
                    elapsed.append((now - sent) * 1000)
                    visible.append(now)
                target = max(target + interval, now)
            return elapsed, [(b - a) * 1000 for a, b in zip(visible, visible[1:])]

        scroll, cadence = sample(scroll_marker, lambda: desktop.post(target_window, 0x20a, (-120 & 65535) << 16, wheel_point), 1 / 30)

        def click():
            desktop.post(target_window, 0x201, 1, click_point)
            desktop.post(target_window, 0x202, 0, click_point)

        pointer, _ = sample(input_marker, click, 1 / 20)
        return {"dpi": dpi, "client_pixels": size, "startup_ms": startup, "idle_cpu_percent": idle_cpu,
                "idle_working_set_mib": idle_memory, "idle_private_mib": idle_private,
                "scroll_p95_ms": percentile(scroll, .95), "pointer_p95_ms": percentile(pointer, .95),
                "scroll_interval_p95_ms": percentile(cadence, .95), "scroll_interval_sd_ms": statistics.pstdev(cadence)}
    finally:
        if capture:
            capture.close()
        if window:
            desktop.post(window, 0x10, 0, 0)
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commands", type=Path, help="JSON mapping display names to title and absolute command")
    parser.add_argument("output", type=Path)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--idle-seconds", type=float, default=3)
    args = parser.parse_args()
    if args.runs < 1 or args.samples < 2 or args.idle_seconds <= 0:
        parser.error("Positive runs and idle duration and at least two samples are required")
    fixtures = json.loads(args.commands.read_text(encoding="utf-8-sig"))
    results = {name: [] for name in fixtures}
    desktop = Desktop()
    for _ in range(args.runs):
        for name, fixture in fixtures.items():
            results[name].append(run(desktop, fixture["title"], fixture["command"], args.samples, args.idle_seconds))
            args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            print(name, results[name][-1], flush=True)


if __name__ == "__main__":
    main()
