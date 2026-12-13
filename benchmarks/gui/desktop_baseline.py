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

        editor:int = gui_win.fb_edit_add(20, window.tree.height - 40, 180, 30, 0, 100)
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


def workspace(source):
    return replace(source, "        ret tzgui.app.app_run(&app)", """        if tzgui.app.app_step(&app) != 1: ret 20
        area:TzRect
        if tzgui.widget_get_bounds(&window.tree, work.table.widget, &area) != 0: ret 21
        visible:int = (area.h - work.table.style.header_height + work.table.style.row_height - 1) / work.table.style.row_height
        if work.index.count != 100000 || work.rows.reads > 8 * visible || window.tree.widget_count > 40: ret 22
        if (gui_win.fb_desktop_caps() & 512) != 0 && window.accessibility_status != 0: ret 58
        if work.table.last_painted < 1 || work.table.last_painted > visible: ret 23
        say("WORKSPACE initial records ", work.index.count, " widgets ", window.tree.widget_count, " painted rows ", work.table.last_painted)
        key:int = row_key(0 as *char, 99999)
        if tzgui.data_view.data_view_select(&work.table, key, 1) < 0 || work.table.offset < 99900: ret 23
        if tzgui.app.app_step(&app) != 1 || work.table.last_painted > visible: ret 24

        wheel:GuiEvent = GuiEvent{kind:TZ_EVENT_SCROLL, x:area.x + 20, y:area.y + 65, data:120}
        previous_offset:int = work.table.offset
        if tzgui.app.app_send_event(&window, &wheel) != 0 || work.table.offset != previous_offset - 3: ret 25
        header:GuiEvent = GuiEvent{kind:TZ_EVENT_BUTTON, x:area.x + 20, y:area.y + 5, buttons:1}
        click:int = 0
        while click < 2:
            header.buttons = 1
            if tzgui.app.app_send_event(&window, &header) != 0: ret 26
            header.buttons = 0
            if tzgui.app.app_send_event(&window, &header) != 0: ret 26
            click = click + 1
        deadline:int = gui_win.fb_time_us() + 8000000
        while tzgui.data_view.data_view_query_busy(&work.table) && gui_win.fb_time_us() < deadline:
            if tzgui.app.app_step(&app) != 1: ret 26
            sleep_ms(1)
        if work.index.sort_column != 0 || !work.index.descending || work.index.order[0] != 99999 || work.index.selected != key: ret 27

        shortcut:GuiEvent = GuiEvent{kind:TZ_EVENT_KEY, key:70, mods:2}
        if tzgui.app.app_send_event(&window, &shortcut) != 0 || gui_win.fb_edit_focused() != work.search.handle: ret 28
        if tzgui.controls.text_input_set(&work.search, "task 100000") != 0: ret 29
        search:GuiEvent = GuiEvent{kind:TZ_EVENT_EDIT, key:TZ_EDIT_CHANGED, data:work.search.handle}
        if tzgui.app.app_send_event(&window, &search) != 0: ret 30
        deadline = gui_win.fb_time_us() + 8000000
        while tzgui.data_view.data_view_query_busy(&work.table) && gui_win.fb_time_us() < deadline:
            if tzgui.app.app_step(&app) != 1: ret 30
            sleep_ms(1)
        if work.index.count != 1 || work.index.selected != key: ret 30
        search.key = TZ_EDIT_SUBMIT
        if tzgui.app.app_send_event(&window, &search) != 0 || tzgui.tree_focus_get(&window.tree) != work.table.widget: ret 31
        if tzgui.data_view.data_view_select(&work.table, key, 1) < 0: ret 32
        edit:GuiEvent = GuiEvent{kind:TZ_EVENT_KEY, key:113}
        if tzgui.app.app_send_event(&window, &edit) != 0 || work.table.editor <= 0: ret 33
        if gui_win.fb_edit_set_text(work.table.editor, "") != 0: ret 34
        submit:GuiEvent = GuiEvent{kind:TZ_EVENT_EDIT, key:TZ_EDIT_SUBMIT, data:work.table.editor}
        if tzgui.app.app_send_event(&window, &submit) != 0 || !work.table.rejected || work.table.editor <= 0: ret 35
        if gui_win.fb_edit_set_text(work.table.editor, "Edited from the workspace") != 0: ret 36
        if tzgui.app.app_send_event(&window, &submit) != 0 || work.table.editor != 0 || work.index.selected != key || work.index.count != 0: ret 37
        value:[char;96]
        if tzgui.data.data_read(&work.index, 99999, 1, &value[0], 96) < 0 || !str.str_eq(&value[0], "Edited from the workspace"): ret 38
        if tzgui.controls.text_input_set(&work.search, "") != 0: ret 39
        search.key = TZ_EDIT_CHANGED
        if tzgui.app.app_send_event(&window, &search) != 0: ret 40
        deadline = gui_win.fb_time_us() + 8000000
        while tzgui.data_view.data_view_query_busy(&work.table) && gui_win.fb_time_us() < deadline:
            if tzgui.app.app_step(&app) != 1: ret 40
            sleep_ms(1)
        if work.index.count != 100000 || work.index.selected != key: ret 40

        if tzgui.navigation.navigation_show(&window.tree, &work.tabs, 2, true) != 1 || tzgui.app.app_step(&app) != 1: ret 41
        if tzgui.data.data_expand(&work.tree_index, 1, false) != 2 || tzgui.data.data_filter(&work.tree_index, "roadmap") != 2: ret 42
        if work.tree_index.order[0] != 0 || work.tree_index.order[1] != 2 || work.list_index.count != 4: ret 43
        if tzgui.navigation.navigation_show(&window.tree, &work.tabs, 3, true) != 1 || tzgui.app.app_step(&app) != 1: ret 44
        if workspace_action(&window, work.validate_button) != 0 || gui_win.fb_edit_focused() != work.name.handle: ret 45
        tab:GuiEvent = GuiEvent{kind:TZ_EVENT_EDIT, key:TZ_EDIT_TAB, data:work.name.handle}
        if tzgui.app.app_send_event(&window, &tab) != 0 || tzgui.tree_focus_get(&window.tree) != work.validate_button || gui_win.fb_edit_focused() != 0: ret 46
        if tzgui.controls.text_input_set(&work.name, "Research workspace") != 0 || workspace_action(&window, work.validate_button) != 0: ret 47
        error_slot:int = tzgui._tree_widget_slot_by_id(&window.tree, work.error)
        if !str.str_eq(window.tree.widgets[error_slot].text, "Name accepted."): ret 48
        if tzgui.app.app_focus(&window, work.enabled.widget) != 0: ret 49
        press:GuiEvent = GuiEvent{kind:TZ_EVENT_KEY, key:32}
        if tzgui.app.app_send_event(&window, &press) != 0 || work.enabled.value != 0: ret 50
        if tzgui.app.app_focus(&window, work.alerts.widget) != 0 || tzgui.app.app_send_event(&window, &press) != 0 || work.alerts.value != 1: ret 51
        if tzgui.app.app_focus(&window, work.manual_radio.widget) != 0 || tzgui.app.app_send_event(&window, &press) != 0: ret 52
        if tzgui.controls.control_value(&work.auto_radio) != 0 || tzgui.controls.control_value(&work.manual_radio) != 1: ret 53
        if tzgui.app.app_focus(&window, work.speed.widget) != 0: ret 54
        press.key = 39
        if tzgui.app.app_send_event(&window, &press) != 0 || work.speed.value != 60 || work.progress.value != 60: ret 55
        if tzgui.navigation.navigation_back(&window.tree, &work.tabs) != 1 || work.tabs.current != 2: ret 56
        if tzgui.navigation.navigation_back(&window.tree, &work.tabs) != 1 || work.tabs.current != 1: ret 57
        say("PASS Workspace filtering, stable sorting, virtual rows, edits, native focus, navigation and form controls")
        ret 0
""")


def compact_workspace(source):
    source = replace(source, '"TezzNative Workspace", 920, 650', '"TezzNative Workspace", 190, 210')
    return replace(source, "        ret tzgui.app.app_run(&app)", """        if tzgui.app.app_step(&app) != 1: ret 60
        tree:*TzWidgetTree = &window.tree
        pane:TzRect
        field:TzRect
        edit:TzRect
        if tzgui.widget_get_bounds(tree, work.records, &pane) != 0 || pane.x + pane.w > tree[0].width: ret 61
        if tzgui.widget_get_bounds(tree, work.search.anchor, &field) != 0 || tzgui.widget_get_bounds(tree, work.edit_button, &edit) != 0: ret 62
        if field.x + field.w > pane.x + pane.w || edit.y < field.y + field.h: ret 63
        if tzgui.navigation.navigation_show(tree, &work.tabs, 3, true) != 1 || tzgui.app.app_step(&app) != 1: ret 64
        if tzgui.widget_get_bounds(tree, work.form, &pane) != 0 || pane.y + pane.h > tree[0].height: ret 65
        if tzgui.app.app_focus(&window, work.form) != 0: ret 66
        page:GuiEvent = GuiEvent{kind:TZ_EVENT_KEY, key:35}
        if tzgui.app.app_send_event(&window, &page) != 0 || tzgui.app.app_step(&app) != 1: ret 67
        scroll_x:int
        scroll_y:int
        if tzgui.widget_scroll_get(tree, work.form, &scroll_x, &scroll_y) != 0 || scroll_x != 0 || scroll_y <= 0: ret 68
        if tzgui.widget_get_bounds(tree, work.chart, &edit) != 0 || edit.y + edit.h != pane.y + pane.h: ret 69
        page.key = 36
        if tzgui.app.app_send_event(&window, &page) != 0 || tzgui.app.app_step(&app) != 1: ret 70
        if tzgui.app.app_focus(&window, work.name.anchor) != 0 || gui_win.fb_edit_focused() != work.name.handle: ret 71
        say("PASS Compact Workspace reflow, keyboard scrolling and native editor")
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

    def process_sample(pid, include_peak=False):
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
            sample = (seconds, memory.working_set / 2**20)
            return (*sample, memory.peak_working_set / 2**20) if include_peak else sample
        finally:
            kernel.CloseHandle(handle)
else:
    def process_sample(pid, include_peak=False):
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        seconds = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
        sample = (seconds, int(fields[21]) * os.sysconf("SC_PAGE_SIZE") / 2**20)
        if include_peak:
            status = Path(f"/proc/{pid}/status").read_text().splitlines()
            peak_kib = int(next(line.split()[1] for line in status if line.startswith("VmHWM:")))
            return (*sample, peak_kib / 1024)
        return sample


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
    workspace_source = args.output / "workspace_probe.tn"
    workspace_source.write_text(workspace((EXAMPLES / "workspace.tn").read_text(encoding="utf-8")),
                                encoding="utf-8")
    compact = args.output / "compact_workspace_probe.tn"
    compact.write_text(compact_workspace((EXAMPLES / "workspace.tn").read_text(encoding="utf-8")),
                       encoding="utf-8")
    for source in (TESTS / "desktop_framework.tn", TESTS / "desktop_work.tn",
                   regression / "tzgui_data_index.tn",
                   regression / "tzcss_responsive.tn", TESTS / "overflow.tn",
                   TESTS / "compact_toolbar.tn", TESTS / "automatic_viewport.tn",
                   TESTS / "collection_viewport.tn", TESTS / "virtual_rows.tn",
                   TESTS / "display_metrics.tn",
                   settings, workspace_source, compact):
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
