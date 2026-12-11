"""Build and run desktop GUI regressions and instrumented reference-app copies."""

import argparse
import json
import os
from pathlib import Path
import platform
from queue import Empty, Queue
import shlex
import shutil
from statistics import median
import subprocess
from threading import Thread
from time import perf_counter_ns


ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "TEZZ/examples/dx"
TESTS = ROOT / "TEZZ/tests/gui"


def replace(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError(f"Expected one reference-app instrumentation point: {anchor!r}")
    return source.replace(anchor, replacement)


def calculator(source):
    source = replace(source, 'import "tzgui.app"', 'import "tzgui.app"\nimport "gui_win"')
    source = replace(source, "fn main() -> int:", """fn bench_close(window:*TzAppWindow, context:*char) -> int:
  unsafe:
    say("GUI_FRAMES ", window[0].present_count)
  ret tzgui.app.app_close(window)

fn main() -> int:""")
    return replace(source, "    ret tzgui.app.app_run(&app)", """    if tzgui.app.app_step(&app) != 1 || g_calc_window.present_count != 1: ret 6
    bench_ready:int = gui_win.fb_time_us()
    say("GUI_READY ", bench_ready)
    bench_event:GuiEvent = GuiEvent{kind:TZ_EVENT_TEXT, key:55}
    bench_input:int = gui_win.fb_time_us()
    if tzgui.app.app_send_event(&g_calc_window, &bench_event) != 0 || tzgui.app.app_step(&app) != 1: ret 7
    if g_calc_window.last_dirty_regions <= 0: ret 8
    say("GUI_UPDATE ", gui_win.fb_time_us() - bench_input, " ", g_calc_window.last_dirty_regions, " ", g_calc_window.tree.present_w * g_calc_window.tree.present_h)
    if tzgui.app.app_timer(&g_calc_window, 0, 2000, 0, bench_close, 0 as *char, 0 as fn(*char)->int) <= 0: ret 9
    ret tzgui.app.app_run(&app)""")


def network_meter(source):
    source = replace(source, "        while gui_win.fb_is_open() != 0:", """        bench_ready:i64 = 0
        bench_frames:int = 0
        while gui_win.fb_is_open() != 0:""")
    source = replace(source, "            let now:i64 = gui_win.fb_time_us()", """            let now:i64 = gui_win.fb_time_us()
            if bench_ready != 0 && now >= bench_ready + 2000000:
                say("GUI_FRAMES ", bench_frames)
                break""")
    source = replace(source, "                redraw = 0\n                next_glass", """                bench_frames = bench_frames + 1
                if bench_ready == 0:
                    bench_ready = gui_win.fb_time_us()
                    say("GUI_READY ", bench_ready)
                    say("GUI_UPDATE ", bench_ready - now, " ", 1, " ", surface.width * surface.height)
                redraw = 0
                next_glass""")
    return replace(source, "                    next_glass = now + METER_GLASS_REFRESH_US",
                   "                    bench_frames = bench_frames + 1\n                    next_glass = now + METER_GLASS_REFRESH_US")


def two_windows(source):
    loop = "        while true:"
    if source.count(loop) != 1:
        raise ValueError("Two Windows reference loop changed")
    return source.split(loop)[0] + """        say("GUI_READY ", gui_win.fb_time_us())
        if tzgui_native.window_close(&first) != 0: ret 8
        if tzgui_native.window_is_open(&first) != 0 || tzgui_native.window_is_open(&second) == 0: ret 9
        if draw(&second, 0x221E36, 0xC3A7FF) != 0: ret 10
    ret 0
"""


def notification_settings(source):
    source = replace(source, 'import "tzgui.app"',
                     'import "tzgui.app"\nimport "event"\nimport "gui_win"\nimport "str"')
    return replace(source, "        ret tzgui.app.app_run(&app)", """        if tzgui.app.app_step(&app) != 1: ret 20
        bounds:TzRect
        if tzgui.widget_get_bounds(tree, toggle, &bounds) != 0: ret 21
        ev:GuiEvent = GuiEvent{kind:TZ_EVENT_BUTTON, buttons:1, x:bounds.x + bounds.w / 2, y:bounds.y + bounds.h / 2}
        if tzgui.app.app_send_event(&window, &ev) != 0: ret 22
        ev.buttons = 0
        if tzgui.app.app_send_event(&window, &ev) != 0 || view.enabled != 0: ret 23

        editor:int = gui_win.fb_edit_add(20, 360, 180, 30, 0, 100)
        if editor <= 0 || gui_win.fb_edit_set_text(editor, "Draft notification") < 0: ret 24
        if gui_win.fb_edit_focus(editor) < 0 || gui_win.fb_edit_select(editor, 2, 5) < 0: ret 25
        if notification_action(&window, view.theme_button) != 0 || tzgui.app.app_step(&app) != 1: ret 26
        if view.applied.theme != 3 || view.enabled != 0: ret 27
        text:[char;64]
        selection:[int;2]
        if gui_win.fb_edit_get_text(editor, &text[0], 64) < 0 || !str.str_eq(&text[0], "Draft notification"): ret 28
        if gui_win.fb_edit_selection(editor, &selection[0], 2) < 0 || selection[0] != 2 || selection[1] != 5: ret 29
        if gui_win.fb_edit_remove(editor) < 0: ret 30

        if notification_action(&window, view.language) != 0 || tzgui.app.app_step(&app) != 1: ret 31
        if view.locale != 1: ret 32
        if notification_action(&window, view.language) != 0 || tzgui.app.app_step(&app) != 1: ret 33
        if view.locale != 2: ret 34
        first:TzRect
        second:TzRect
        if tzgui.widget_get_bounds(tree, toggle, &first) != 0 || tzgui.widget_get_bounds(tree, preview, &second) != 0: ret 35
        if first.y == second.y && first.x <= second.x: ret 36
        if notification_action(&window, view.motion_button) != 0 || tzgui.app.app_step(&app) != 1: ret 37
        if view.applied.reduced_motion != 1: ret 38
        say("PASS Notification Settings theme, localization, RTL and native editor state")
    ret 0
""")


def process_output(stream, output):
    for line in stream:
        output.put(line.rstrip())
    output.put(None)


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class ProcessMemory(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("quota_peak_paged", ctypes.c_size_t), ("quota_paged", ctypes.c_size_t),
                    ("quota_peak_nonpaged", ctypes.c_size_t), ("quota_nonpaged", ctypes.c_size_t),
                    ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    memory_info = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    memory_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]

    def process_sample(pid):
        handle = kernel.OpenProcess(0x410, False, pid)  # Query information and read the working set.
        if not handle:
            raise ProcessLookupError(pid)
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            memory = ProcessMemory(size=ctypes.sizeof(ProcessMemory))
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in times)):
                raise ctypes.WinError(ctypes.get_last_error())
            if not memory_info(handle, ctypes.byref(memory), memory.size):
                raise ctypes.WinError(ctypes.get_last_error())
            seconds = sum((value.dwHighDateTime << 32) | value.dwLowDateTime for value in times[2:]) / 1e7
            return seconds, memory.working_set / 2**20
        finally:
            kernel.CloseHandle(handle)
else:
    def process_sample(pid):
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        seconds = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        return seconds, int(fields[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20


def probe(command, env, collect_idle):
    started = perf_counter_ns()
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") as child:
        output = Queue()
        reader = Thread(target=process_output, args=(child.stdout, output), daemon=True)
        reader.start()
        results = {}
        logs = []
        samples = []
        try:
            while True:
                try:
                    line = output.get(timeout=0.1)
                except Empty as exc:
                    if perf_counter_ns() - started > 30_000_000_000:
                        raise RuntimeError(f"GUI probe timed out: {command}") from exc
                    if collect_idle:
                        try:
                            cpu, rss = process_sample(child.pid)
                            samples.append((perf_counter_ns(), cpu, rss))
                        except (ProcessLookupError, FileNotFoundError):
                            pass
                    continue
                if line is None:
                    break
                logs.append(line)
                if not line:
                    continue
                name, *values = line.split()
                if name == "GUI_READY":
                    frame_ns = int(values[0]) * 1000
                    if frame_ns < started:
                        raise RuntimeError("Application and runner monotonic clocks disagree")
                    results["first_frame_ms"] = (frame_ns - started) / 1e6
                elif name == "GUI_UPDATE":
                    latency, regions, pixels = map(int, values)
                    if latency < 0 or regions < 1 or pixels < 1:
                        raise RuntimeError(f"Invalid paint metrics: {line}")
                    results.update(update_to_present_ms=latency / 1000, dirty_regions=regions,
                                   present_bounds_pixels=pixels)
                elif name == "GUI_FRAMES":
                    results["present_calls"] = int(values[0])
            status = child.wait(timeout=5)
            if status != 0 or "first_frame_ms" not in results:
                raise RuntimeError(f"GUI probe failed (exit {status}): {command}\n" + "\n".join(logs))
            if collect_idle:
                idle = [sample for sample in samples if frame_ns + 200_000_000 <= sample[0] <= frame_ns + 2_000_000_000]
                if len(idle) < 2:
                    raise RuntimeError(f"GUI probe exited before idle sampling: {command}")
                wall = (idle[-1][0] - idle[0][0]) / 1e9
                results["working_set_mib"] = median(sample[2] for sample in idle)
                results["idle_cpu_percent_one_core"] = max(0, (idle[-1][1] - idle[0][1]) / wall * 100)
            return results
        finally:
            if child.poll() is None:
                child.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=lambda value: Path(value).resolve())
    parser.add_argument("output", type=lambda value: Path(value).resolve())
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--backend", required=True, choices=("win32", "x11", "wayland"))
    parser.add_argument("--hosted-runtime", type=lambda value: Path(value).resolve(),
                        help="Use hosted C, linking against libtnrt-native.so in this directory")
    parser.add_argument("--cflags", default="", help="Optional target flags for hosted C")
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    sdk = args.output / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib", dirs_exist_ok=True)
    (sdk / "bin").mkdir(exist_ok=True)
    for name in (("tnrt.dll", "tnargs.dll", "tzcpu.dll") if windows
                 else ("libtnrt-native.so", "libtzcpu-native.so")):
        candidate = args.compiler.parent / name
        if candidate.is_file():
            shutil.copy2(candidate, sdk / "bin" / name)
        elif name in ("tnrt.dll", "libtnrt-native.so"):
            parser.error(f"missing matched runtime {candidate}")
    if (ROOT / "version.json").is_file():
        shutil.copy2(ROOT / "version.json", sdk / "version.json")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TN_STDOUT_FLUSH="1")
    executable_suffix = ".exe" if windows else ""
    if not windows:
        env["TEZZ_GUI_PLATFORM"] = args.backend

    def run(command):
        return subprocess.run(command, cwd=ROOT, env=env, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=90).stdout

    def build(source):
        output = args.output / (source.stem + executable_suffix)
        if args.hosted_runtime:
            generated = output.with_suffix(".c")
            run([args.compiler, "buildir", source, generated, "--target", "hosted-c"])
            run([*shlex.split(os.environ.get("CC", "cc")), *shlex.split(args.cflags),
                 "-O2", generated, "-o", output, "-L" + str(args.hosted_runtime),
                 "-ltnrt-native", "-lm", "-Wl,-rpath," + str(args.hosted_runtime)])
        else:
            run([args.compiler, "buildexe", source, output, "--verify"])
        return output

    regression = ROOT / "TEZZ/tests/regression/modularization"
    for source in (TESTS / "tzcalc_backend.tn", *(regression / (name + ".tn") for name in
                   ("tzcss_grid", "tzcss_stylesheet", "tzgui_tree", "tzgui_viewport"))):
        run([args.compiler, "run", source, "--bc"])
    contract = TESTS / "desktop_contract.tn"
    expected_backend = {"win32": 1, "x11": 2, "wayland": 3}[args.backend]
    for command in ([args.compiler, "run", contract, "--bc"], [build(contract)]):
        report = run(command)
        match = next((line for line in report.splitlines() if line.startswith("GUI_CAPS ")), None)
        if match is None:
            raise RuntimeError(f"Desktop contract returned without reporting capabilities: {command}\n{report}")
        capability = int(match.split()[1])
        if capability & 3 != expected_backend:
            raise RuntimeError(f"Requested {args.backend}, got capability mask {capability}")

    settings = args.output / "notification_settings_probe.tn"
    settings.write_text(notification_settings((EXAMPLES / "native_theme.tn").read_text(encoding="utf-8")),
                        encoding="utf-8")
    for source in (TESTS / "desktop_framework.tn", TESTS / "desktop_work.tn", regression / "tzcss_responsive.tn", settings):
        for command in ([args.compiler, "run", source, "--bc"], [build(source)]):
            print(run(command).strip(), flush=True)

    results = {}
    for name, instrument, collect_idle in (("tzcalculator", calculator, True),
                                           ("native_two_windows", two_windows, False),
                                           ("network_meter", network_meter, True)):
        source = EXAMPLES / (name + ".tn")
        run([args.compiler, "check", source])
        if args.backend == "wayland" and name == "network_meter" and os.getenv("TN_TEST_WAYLAND_NO_LAYER_SHELL"):
            continue
        transformed = args.output / (name + "_probe.tn")
        transformed.write_text(instrument(source.read_text(encoding="utf-8")), encoding="utf-8")
        commands = {"bytecode": [args.compiler, "run", transformed, "--bc"], "native": [build(transformed)]}
        results[name] = {}
        for mode, command in commands.items():
            runs = [probe(command, env, collect_idle) for _ in range(args.samples)]
            results[name][mode] = {key: round(median(sample[key] for sample in runs), 3) for key in runs[0]}
    report = {"platform": platform.platform(), "machine": platform.machine(), "backend": args.backend,
              "samples_per_mode": args.samples, "capabilities": capability, "results": results}
    print(json.dumps(report, indent=2))
    (args.output / "baseline.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"{error}\n{error.output}") from None
