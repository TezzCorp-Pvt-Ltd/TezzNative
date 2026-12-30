"""Windows TezzKit key-to-paint probe. Shows only its own non-activating window."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import tempfile
import time

from window_glass import sha, stats


def run(app):
    ui = ct.WinDLL("user32", use_last_error=True)
    dwm = ct.WinDLL("dwmapi")
    ui.FindWindowW.argtypes = (wt.LPCWSTR, wt.LPCWSTR)
    ui.FindWindowW.restype = wt.HWND
    ui.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
    ui.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ct.c_int)
    ui.IsWindowVisible.argtypes = ui.IsIconic.argtypes = (wt.HWND,)
    ui.ShowWindow.argtypes = (wt.HWND, ct.c_int)
    ui.PostMessageW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    dwm.DwmGetWindowAttribute.argtypes = (wt.HWND, wt.DWORD, ct.c_void_p, wt.DWORD)
    owner = wt.DWORD()
    cloaked = wt.DWORD()
    title = ct.create_unicode_buffer(64)

    def owned():
        if app.poll() is not None:
            raise RuntimeError(f"probe exited early ({app.returncode})")
        if not ui.GetWindowThreadProcessId(hwnd, ct.byref(owner)) or owner.value != app.pid:
            raise RuntimeError("probe window ownership changed or title in use")

    def visible():
        owned()
        if (not ui.IsWindowVisible(hwnd) or ui.IsIconic(hwnd) or
                dwm.DwmGetWindowAttribute(hwnd, 14, ct.byref(cloaked), ct.sizeof(cloaked)) or
                cloaked.value):
            raise RuntimeError("probe needs a visible, non-minimized window on the active desktop")

    def key(code):
        for msg, flags in ((0x100, 1), (0x101, 0xc0000001)):
            owned()
            if not ui.PostMessageW(hwnd, msg, code, flags):
                raise ct.WinError(ct.get_last_error())

    deadline = time.monotonic() + 10
    while not (hwnd := ui.FindWindowW("TezzGuiWnd", "TezzKit timing - ready")):
        if app.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"probe did not initialize (exit={app.returncode})")
        time.sleep(.01)
    owned()
    ui.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
    times = []
    for i in range(28):
        visible()
        expected = "TezzKit timing - " + ("paused" if i % 2 else "playing")
        start = time.perf_counter_ns()
        key(119)  # F8, addressed to the probe only
        while True:
            owned()
            if ui.GetWindowTextW(hwnd, title, len(title)) and title.value == expected:
                break
            if time.perf_counter_ns() - start > 3_000_000_000:
                raise TimeoutError(f"missing frame {i + 1}")
            time.sleep(.0005)
        ack = time.perf_counter_ns()
        visible()
        # Caller-side compositor pacing only. Not a fence for the child.
        if dwm.DwmFlush():
            raise RuntimeError("DWM flush failed")
        times.append((ack - start, time.perf_counter_ns() - start))
    visible()
    key(27)  # clean exit, writes the sample buffer once
    if app.wait(timeout=5):
        raise RuntimeError(f"probe failed with {app.returncode}")
    return times


def measure(kit, work, large, gdi, full, observer=None, backdrop=None, device=False):
    source = Path(__file__).with_suffix(".tn").read_text(encoding="utf-8")
    w, h = (1366, 768) if large else (352, 192)
    for marker, replacement, count in (
            ("67584", str(w*h), 2), ("let w = 352", f"let w = {w}", 1),
            ("let h = 192", f"let h = {h}", 1),
            ("TZ_PRESENT_HARDWARE", "TZ_PRESENT_GDI" if gdi else "TZ_PRESENT_HARDWARE", 1),
            ("let retained = true", "let retained = " + str(not full).lower(), 1)):
        if source.count(marker) != count:
            raise ValueError(f"probe source changed at {marker}")
        source = source.replace(marker, replacement)
    if device and not backdrop:
        raise ValueError("device preparation needs a backdrop mode")
    if backdrop:
        # Preserve the original uncached workload for matching earlier kits.
        extra = Path(__file__).with_name("window_backdrop.tn").read_text(encoding="utf-8")
        extra = extra.replace("67584", str(w*h)).replace("let device = false",
                                                            "let device = " + str(device).lower())
        kind = {"static": 0, "moving": 1, "refresh": 2}[backdrop]
        extra = extra.replace("let change = 0", f"let change = {kind}")
        start = source.index("    if gui.kitbatch.redraw_glass(")
        end = source.index("    let painted", start)
        source = source[:start] + """    let resolved = draw_frame(w,h,t,pixels,pitch,style,dirty)
    if result_is_err(resolved): ret 17
    dirty = result_value(resolved)
""" + source[end:]
        source = source.replace("if retained && (t == 2 || t == 3):", "if t == 2 || t == 3:")
        if device:
            start = source.index("    if gui.kitglass.aurora")
            source = source[:start] + """    defer gui.hostglass.close()
    if gui.hostglass.warm_surface(w,h) < 0 || !gui.hostglass.ready(): ret 24
""" + source[start:]
        source = 'import "gui.hostglass"\n' + source + "\n" + extra
    (work / "test.tn").write_text(source, encoding="utf-8")
    shutil.copyfile(kit / "bin/tnrt.dll", work / "tnrt.dll")
    env = dict(os.environ, TEZZ_SDK_DIR=str(kit), TEZZ_SDK_ROOT=str(kit),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "packages"))
    subprocess.run([kit / "bin/tezzc.exe", "buildexe", "test.tn", "bench.exe",
                    "--target", "x86_64", "--windows-gui", "--verify", "--repro", "--ir-opt=all"],
                   cwd=work, env=env, check=True, timeout=120)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    with subprocess.Popen([work / "bench.exe"], cwd=work, env=env, startupinfo=startup) as app:
        try:
            times = (observer or run)(app)
        finally:
            if app.poll() is None:
                app.kill()
    rows = list(struct.iter_unpack("<6q", (work / "samples").read_bytes()))
    if len(rows) != len(times) or any(r[0] not in (0, 1, 2) or min(r[1:3]) <= 0 or
                                      min(r[3:5]) < 0 or not any(r[3:5]) for r in rows):
        raise ValueError("missing timed paint or invalid timings")
    if gdi and any(r[0] != 0 for r in rows):
        raise ValueError("forced GDI presentation unavailable")
    if any(a[5] == b[5] for a, b in zip(rows, rows[1:])):
        raise ValueError("unchanged button pixel")
    if any(ack < r[1] + r[2] for (ack, _), r in zip(times, rows)):
        raise ValueError("acknowledgement preceded paint")
    # Four warmups include both state comparisons. Keep any presentation fallback.
    return dict(platform=platform.platform(), logical_size=[w, h], request="gdi" if gdi else "hardware",
                source_sha256=sha(source.encode()), runtime_sha256=sha((work / "tnrt.dll").read_bytes()),
                modes=sorted(set(r[0] for r in rows)), paint_callbacks=len(rows), warmups=4,
                damage="full" if full else "button", pixel_comparisons=0 if full and not backdrop else 2,
                backdrop=backdrop, device=device,
                draw=stats([r[1] for r in rows[4:]]), present=stats([r[2] for r in rows[4:]]),
                key_to_ack=stats([ack for ack, _ in times[4:]]),
                key_to_observer_flush=stats([flush for _, flush in times[4:]]),
                columns=["mode", "draw_ns", "present_ns", "copy_us", "submit_us", "button_pixel",
                         "key_to_ack_ns", "key_to_observer_flush_ns"],
                samples=[r + t for r, t in zip(rows, times)])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sdk", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--large", action="store_true", help="Use a 1366 x 768 logical framebuffer")
    p.add_argument("--gdi", action="store_true", help="Request Windows GDI explicitly")
    p.add_argument("--full", action="store_true", help="Invalidate the entire scene on every key")
    p.add_argument("--backdrop", choices=("static", "moving", "refresh"),
                   help="Separate window damage from unchanged, locally changed or fully invalidated glass")
    p.add_argument("--device", action="store_true", help="Warm the glass device before timing and require its use")
    args = p.parse_args()
    if os.name != "nt":
        p.error("requires an interactive Windows desktop")
    if args.out.exists():
        raise FileExistsError(args.out)
    folder = tempfile.TemporaryDirectory(prefix="TezzKit timing ")
    try:
        result = measure(args.sdk.resolve(), Path(folder.name), args.large, args.gdi, args.full,
                         backdrop=args.backdrop, device=args.device)
    finally:
        # Windows can hold the executable briefly after process termination.
        for attempt in range(10):
            try:
                folder.cleanup()
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(.1)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(result["modes"], result["key_to_ack"])
