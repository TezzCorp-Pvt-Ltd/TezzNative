"""Observe the TezzKit probe's changing button in the Windows composited desktop.

Only the test process receives input. Only its single unobscured marker pixel
is sampled. A desktop-wide DWM confirmation alone cannot identify this window.
Run one probe at a time on an unlocked SDR desktop. An overlay or a display
color transform can invalidate the exact match. The elapsed time includes
the observer flush and readback, so it is an upper bound for observing that
pixel. Measuring photons or inferring per-window drops requires other data.

https://learn.microsoft.com/windows/win32/api/dwmapi/nf-dwmapi-dwmgetcompositiontiminginfo
https://learn.microsoft.com/windows/win32/api/wingdi/nf-wingdi-getpixel
"""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import tempfile
import time

from window_glass import sha, stats
from window_latency import measure


class Timing(ct.Structure):
    # Windows SDK dwmapi.h DWM_TIMING_INFO has one-byte packing.
    _pack_ = 1
    _fields_ = [
        ("size", ct.c_uint32), ("refresh", ct.c_uint32 * 2),
        ("period", ct.c_uint64), ("compose", ct.c_uint32 * 2),
        ("vblank", ct.c_uint64), ("refresh_count", ct.c_uint64),
        ("dx_refresh", ct.c_uint32), ("compose_tick", ct.c_uint64),
        ("frame", ct.c_uint64), ("dx_present", ct.c_uint32),
        ("refresh_frame", ct.c_uint64), ("submitted", ct.c_uint64),
        ("dx_submitted", ct.c_uint32), ("confirmed", ct.c_uint64),
        ("dx_confirmed", ct.c_uint32), ("refresh_confirmed", ct.c_uint64),
        ("dx_refresh_confirmed", ct.c_uint32), ("late", ct.c_uint64),
        ("outstanding", ct.c_uint32), ("unused", ct.c_uint64 * 21),
    ]


def colorref(rgb):
    return ((rgb & 255) << 16) | (rgb & 65280) | ((rgb >> 16) & 255)


def check_sample(before, after, ack, flush, seen, marker, expected):
    if marker != colorref(expected):
        raise ValueError("desktop pixel differs from the probe's submitted button")
    if not (0 < ack <= flush <= seen):
        raise ValueError("invalid feedback timing")
    if (not before.period or before.period != after.period or
            after.refresh_count <= before.refresh_count or
            after.confirmed <= before.confirmed or after.late < before.late):
        raise ValueError("DWM timing unavailable, stalled or changed display mode")
    return [seen, after.refresh_count - before.refresh_count,
            after.confirmed - before.confirmed, after.late - before.late]


class Desktop:
    def __init__(self):
        self.ui = ui = ct.WinDLL("user32", use_last_error=True)
        self.dwm = dwm = ct.WinDLL("dwmapi")
        self.gdi = gdi = ct.WinDLL("gdi32")
        ui.SetThreadDpiAwarenessContext.argtypes = [ct.c_void_p]
        ui.SetThreadDpiAwarenessContext.restype = ct.c_void_p
        ui.FindWindowW.argtypes = (wt.LPCWSTR, wt.LPCWSTR)
        ui.FindWindowW.restype = wt.HWND
        ui.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
        ui.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ct.c_int)
        ui.IsWindowVisible.argtypes = ui.IsIconic.argtypes = (wt.HWND,)
        ui.ShowWindow.argtypes = (wt.HWND, ct.c_int)
        ui.SetWindowPos.argtypes = (wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT)
        ui.PostMessageW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        ui.GetClientRect.argtypes = (wt.HWND, ct.POINTER(wt.RECT))
        ui.ClientToScreen.argtypes = (wt.HWND, ct.POINTER(wt.POINT))
        ui.WindowFromPoint.argtypes = (wt.POINT,)
        ui.WindowFromPoint.restype = wt.HWND
        ui.GetDC.argtypes = (wt.HWND,)
        ui.GetDC.restype = wt.HDC
        ui.ReleaseDC.argtypes = (wt.HWND, wt.HDC)
        gdi.GetPixel.argtypes = (wt.HDC, ct.c_int, ct.c_int)
        gdi.GetPixel.restype = wt.DWORD
        dwm.DwmGetCompositionTimingInfo.argtypes = (wt.HWND, ct.POINTER(Timing))
        dwm.DwmGetWindowAttribute.argtypes = (wt.HWND, wt.DWORD, ct.c_void_p, wt.DWORD)
        self.samples = []

    def timing(self):
        t = Timing(ct.sizeof(Timing))
        if self.dwm.DwmGetCompositionTimingInfo(None, ct.byref(t)):
            raise RuntimeError("DWM composition timing unavailable")
        return t

    def owned(self):
        pid = wt.DWORD()
        if (self.app.poll() is not None or
                not self.ui.GetWindowThreadProcessId(self.hwnd, ct.byref(pid)) or
                pid.value != self.app.pid):
            raise RuntimeError("probe exited or window owner changed")

    def point(self):
        self.owned()
        ui = self.ui
        cloaked, rect = wt.DWORD(), wt.RECT()
        if (not ui.IsWindowVisible(self.hwnd) or ui.IsIconic(self.hwnd) or
                self.dwm.DwmGetWindowAttribute(self.hwnd, 14, ct.byref(cloaked), ct.sizeof(cloaked)) or
                cloaked.value or not ui.GetClientRect(self.hwnd, ct.byref(rect))):
            raise RuntimeError("probe must stay visible on the active desktop")
        # Physical pixel corresponding to the TN fixture's XRGB marker.
        p = wt.POINT((1366 // 2 - 96) * rect.right // 1366,
                     (768 // 2 + 20) * rect.bottom // 768)
        if not ui.ClientToScreen(self.hwnd, ct.byref(p)) or ui.WindowFromPoint(p) != self.hwnd:
            raise RuntimeError("probe marker is covered or off screen")
        return p.x, p.y

    def key(self, code):
        for msg, flags in ((0x100, 1), (0x101, 0xc0000001)):
            self.owned()
            if not self.ui.PostMessageW(self.hwnd, msg, code, flags):
                raise ct.WinError(ct.get_last_error())

    def __call__(self, app):
        self.app = app
        ui = self.ui
        previous = ui.SetThreadDpiAwarenessContext(-4)
        if not previous:
            raise ct.WinError(ct.get_last_error())
        try:
            deadline = time.monotonic() + 10
            while True:
                self.hwnd = ui.FindWindowW("TezzGuiWnd", "TezzKit timing - ready")
                if self.hwnd:
                    break
                if app.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("probe did not initialize")
                time.sleep(.01)
            self.owned()
            ui.ShowWindow(self.hwnd, 4)
            # Put this probe above ordinary windows without taking focus,
            # changing its size or location, or creating a topmost window.
            if not ui.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x13):
                raise ct.WinError(ct.get_last_error())
            # Allow the system window-opening fade to finish before reading
            # either calibration color. Startup isn't part of this workload.
            time.sleep(.5)
            dc = ui.GetDC(None)
            if not dc:
                raise ct.WinError(ct.get_last_error())
            try:
                return self.collect(dc)
            finally:
                ui.ReleaseDC(None, dc)
        finally:
            ui.SetThreadDpiAwarenessContext(previous)

    def collect(self, dc):
        title = ct.create_unicode_buffer(64)
        palette = []
        times = []
        for i in range(28):
            point = self.point()
            state = "TezzKit timing - " + ("paused" if i % 2 else "playing")
            before = self.timing()
            start = time.perf_counter_ns()
            self.key(119)
            while True:
                self.owned()
                if self.ui.GetWindowTextW(self.hwnd, title, len(title)) and title.value == state:
                    break
                if time.perf_counter_ns() - start > 3_000_000_000:
                    raise TimeoutError("missing paint acknowledgement")
                time.sleep(.0005)
            ack = time.perf_counter_ns() - start
            for attempt in range(20):
                if self.dwm.DwmFlush():
                    raise RuntimeError("DWM flush failed")
                if not attempt:
                    flush = time.perf_counter_ns() - start
                # Let both calibration states settle during warmup.
                if i < 2 and attempt < 5:
                    continue
                if self.point() != point:
                    raise RuntimeError("probe moved during measurement")
                marker = self.gdi.GetPixel(dc, *point)
                seen = time.perf_counter_ns() - start
                if marker == 0xffffffff or self.point() != point:
                    raise RuntimeError("invalid marker readback")
                if i < 2:
                    palette.append(marker)
                if marker == palette[i % 2]:
                    break
            else:
                raise TimeoutError(f"button marker did not match calibration at frame {i+1}")
            self.samples.append((before, self.timing(), ack, flush, seen, marker))
            times.append((ack, flush))
        self.key(27)
        if self.app.wait(timeout=5):
            raise RuntimeError("probe did not shut down cleanly")
        return times


def benchmark(sdk, gdi=False, full=False, backdrop=None, device=False):
    observer = Desktop()
    folder = tempfile.TemporaryDirectory(prefix="TezzKit feedback ")
    try:
        result = measure(sdk, Path(folder.name), True, gdi, full, observer=observer,
                         backdrop=backdrop, device=device)
    finally:
        # Windows may hold the executable briefly after process exit.
        for attempt in range(10):
            try:
                folder.cleanup()
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.1)
    rows = result["samples"]
    column = result["columns"].index("button_pixel")
    feedback = [check_sample(*sample, row[column]) for sample, row in zip(observer.samples, rows, strict=True)]
    timed = feedback[result["warmups"]:]
    result["feedback"] = dict(
        desktop_marker=stats([r[0] for r in timed]),
        refresh_ratio=list(observer.samples[0][0].refresh),
        columns=["key_to_marker_ns", "desktop_refreshes", "desktop_confirmations", "desktop_late"],
        samples=feedback, scope="Single composited desktop pixel. DWM counters are desktop-wide. No optical measurement.")
    result["inventory_sha256"] = sha((sdk / "SHA256SUMS").read_bytes())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--gdi", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--backdrop", choices=("static", "moving", "refresh"))
    parser.add_argument("--device", action="store_true")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("requires an interactive Windows desktop")
    if args.out.exists():
        raise FileExistsError(args.out)
    data = benchmark(args.sdk.resolve(), args.gdi, args.full, args.backdrop, args.device)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(data, f, indent=2)
    print(data["modes"], data["feedback"]["desktop_marker"])
