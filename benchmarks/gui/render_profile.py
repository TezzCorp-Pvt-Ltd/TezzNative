"""Measure the Workspace's first frame and sustained scrolling with a native SDK."""

import argparse
from hashlib import sha256
import json
import math
import os
import platform
from pathlib import Path
from queue import Queue
from statistics import median
import subprocess
from threading import Thread
from time import perf_counter_ns

from desktop_baseline import EXAMPLES, ROOT, process_output, process_sample, replace


TIMING_FIELDS = (
    "total_us", "layout_us", "prepare_us", "accessibility_us", "paint_us",
    "text_us", "present_us", "upload_us", "submit_us", "candidates",
)


def frame_values(trace, retained=False):
    expressions = ["elapsed"]
    if trace:
        expressions.extend(f"window.frame_timing.{name}" for name in TIMING_FIELDS[1:])
    if retained:
        expressions.extend(("tzgui.app.app_gpu_drawing(&window)", "gui_win.fb_present_mode()"))
    return ', " ", '.join(expressions)


def instrument_workspace(width, height, frames, mode, trace, compare_retained=False):
    source = (EXAMPLES / "workspace.tn").read_text(encoding="utf-8")
    source = replace(source, '"TezzNative Workspace", 920, 650',
                     f'"TezzNative Workspace", {width}, {height}')
    setup = ""
    if mode is not None:
        setup += f"        if gui_win.fb_present_set_mode({mode}) != 0: ret 70\n"
    if trace:
        setup += "        window.measure_frames = 1\n"
    stages = frame_values(trace, compare_retained)
    extra = ""
    ready_details = ""
    if compare_retained:
        source = replace(
            source,
            "        if tzgui.controls.text_input_sync(&work[0].search) < 0 || tzgui.controls.text_input_sync(&work[0].name) < 0: ret -1",
            "        if work[0].search.handle > 0 && tzgui.controls.text_input_sync(&work[0].search) < 0: ret -1\n"
            "        if work[0].name.handle > 0 && tzgui.controls.text_input_sync(&work[0].name) < 0: ret -1",
        )
        source = replace(source, "tzgui.component.component_on_paint(tree, work[0].chart, chart_paint)",
                         "tzgui.component.component_on_gpu_paint(tree, work[0].chart, chart_paint)")
        setup += """        search_anchor:int = work.search.anchor
        name_anchor:int = work.name.anchor
        if tzgui.controls.text_input_close(&work.search) < 0 || tzgui.controls.text_input_close(&work.name) < 0: ret 75
        work.search.anchor = search_anchor
        work.name.anchor = name_anchor
        if tzgui.widget_set_text_copy(&window.tree, search_anchor, "Search records") < 0: ret 76
        if tzgui.widget_set_text_copy(&window.tree, name_anchor, "Workspace name") < 0: ret 76
        if args_count() != 1 || work.index.count != 100000: ret 77
        gpu:bool = str.str_eq(arg(0), "gpu")
        if !gpu && !str.str_eq(arg(0), "software"): ret 78
        if tzgui.app.app_set_gpu_drawing(&window, gpu) != 0: ret 79
"""
        ready_details = ', " ", window.dpi, " ", work.index.count'
        extra = f"""        position:int = work.index.order[work.table.offset]
        key:int = tzgui.data.data_key(&work.index, position)
        if key <= 0: ret 80
        i = 0
        while i < 32:
            value:str = "Benchmark record A"
            if i % 2 != 0: value = "Benchmark record B"
            before:int = gui_win.fb_time_us()
            if tzgui.data.data_write(&work.index, key, 1, value) != 0 || tzgui.data_view.data_view_invalidate(&work.table) < 0: ret 81
            if tzgui.app.app_step(&app) != 1 || window.last_dirty_regions < 1: ret 82
            elapsed:int = gui_win.fb_time_us() - before
            say("RENDER_CELL ", {stages})
            i = i + 1
        if tzgui.navigation.navigation_show(&window.tree, &work.tabs, 2, true) != 1 || tzgui.app.app_step(&app) != 1: ret 83
        i = 0
        while i < 32:
            divider:int = 420
            if i % 2 != 0: divider = 580
            before:int = gui_win.fb_time_us()
            if tzgui.split.split_set_position(&work.collections_split, divider) != 1: ret 84
            if tzgui.app.app_step(&app) != 1 || window.last_dirty_regions < 1: ret 85
            elapsed:int = gui_win.fb_time_us() - before
            say("RENDER_SPLIT ", {stages})
            i = i + 1
"""
    done_details = ', " ", gui_win.fb_time_us()' if compare_retained else ""
    return replace(source, "        ret tzgui.app.app_run(&app)", setup + f"""        if tzgui.app.app_step(&app) != 1: ret 71
        say("RENDER_READY ", gui_win.fb_time_us(), " ", window.tree.width, " ", window.tree.height, " ", gui_win.fb_present_mode(){ready_details})
        area:TzRect
        if tzgui.widget_get_bounds(&window.tree, work.table.widget, &area) != 0: ret 72
        scroll:GuiEvent = GuiEvent{{kind:TZ_EVENT_SCROLL, x:area.x + 20, y:area.y + 65, data:-120}}
        i:int = 0
        while i < {frames}:
            if i > 0 && i % 32 == 0:
                scroll.data = 0 - scroll.data
            old:int = work.table.offset
            before:int = gui_win.fb_time_us()
            if tzgui.app.app_send_event(&window, &scroll) != 0 || work.table.offset == old: ret 73
            if tzgui.app.app_step(&app) != 1 || window.last_dirty_regions < 1: ret 74
            elapsed:int = gui_win.fb_time_us() - before
            say("RENDER_FRAME ", {stages})
            i = i + 1
{extra}        say("RENDER_DONE"{done_details})
        gui_win.sleep_ms(300)
        ret 0
""")


def summarize(values):
    ordered = sorted(values)
    return {"median": median(ordered), "p95": ordered[math.ceil(.95 * len(ordered)) - 1]}


def profile_run(target, output, env, arguments=()):
    started = perf_counter_ns()
    lines = []
    sample = None
    frames = 0
    resident = []
    with subprocess.Popen([target, *arguments], cwd=output, env=env, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as run:
        queue = Queue()
        reader = Thread(target=process_output, args=(run.stdout, queue), daemon=True)
        reader.start()
        try:
            while True:
                line = queue.get(timeout=120)
                if line is None:
                    break
                if line.startswith("RENDER_FRAME "):
                    frames += 1
                    if frames % 32 == 0:
                        resident.append(round(process_sample(run.pid)[1], 3))
                if line.startswith("RENDER_DONE"):
                    sample = process_sample(run.pid, include_peak=True)
                lines.append(line)
            status = run.wait(timeout=10)
            if status or sample is None:
                raise RuntimeError(f"Workspace probe exited with {status}\n" + "\n".join(lines[-12:]))
        finally:
            if run.poll() is None:
                run.kill()
    if not resident:
        raise RuntimeError("No working set samples during scrolling")
    return started, lines, sample, {
        "interval_frames": 32, "samples_mib": resident,
        "delta_mib": round(resident[-1] - resident[0], 3) if len(resident) > 1 else None,
    }


def profile_comparison(target, output, env, args):
    operations = {"scroll": ("RENDER_FRAME ", args.frames),
                  "cell_update": ("RENDER_CELL ", 32),
                  "split_resize": ("RENDER_SPLIT ", 32)}
    modes = ("software", "gpu")
    launches = {name: [] for name in modes}
    configurations = set()
    timings = {name: {operation: [] for operation in operations} for name in modes}
    for run in range(args.runs):
        for name in modes if run % 2 == 0 else reversed(modes):
            started, lines, (cpu, _, peak), growth = profile_run(target, output, env, (name,))
            ready = next(line.split()[1:] for line in lines if line.startswith("RENDER_READY "))
            timestamp, width, height, active, dpi, rows = map(int, ready)
            finished = int(next(line.split()[1] for line in lines if line.startswith("RENDER_DONE ")))
            startup = (timestamp * 1000 - started) / 1e6
            elapsed = (finished * 1000 - started) / 1e6
            if startup < 0 or elapsed < startup or rows != 100_000:
                raise RuntimeError("Workspace profile differs from the requested scene")
            launches[name].append({"startup_ms": round(startup, 3), "elapsed_ms": round(elapsed, 3),
                                   "cpu_ms": round(1000 * cpu, 3), "peak_working_set_mib": round(peak, 3),
                                   "first_present_mode": active, "scroll_working_set": growth})
            configurations.add((width, height, dpi, rows))
            for operation, (marker, count) in operations.items():
                sample = [list(map(int, line.split()[1:])) for line in lines if line.startswith(marker)]
                if len(sample) != count or any(len(row) != (12 if args.trace else 3) for row in sample):
                    raise RuntimeError(f"Incomplete {name} {operation} trace")
                timings[name][operation].extend(sample[1:])
    if len(configurations) != 1:
        raise RuntimeError(f"Framebuffer, DPI, or row count changed between launches: {configurations}")
    result = {
        "width": width, "height": height, "dpi": dpi, "rows": rows,
        "logical_width": args.width, "logical_height": args.height,
        "runs_per_mode": args.runs, "warmup_samples_omitted_per_operation": 1, "modes": {},
    }
    labels = TIMING_FIELDS if args.trace else TIMING_FIELDS[:1]
    for name, launches_for_mode in launches.items():
        result["modes"][name] = report = {
            "launches": launches_for_mode,
            "startup_ms": summarize([run["startup_ms"] for run in launches_for_mode]),
            "peak_working_set_mib": max(run["peak_working_set_mib"] for run in launches_for_mode),
            "cpu_ms": summarize([run["cpu_ms"] for run in launches_for_mode]),
            "elapsed_ms": summarize([run["elapsed_ms"] for run in launches_for_mode]),
            "operations": {},
        }
        for operation, sample in timings[name].items():
            drawing = sum(row[-2] == 1 for row in sample)
            gpu_presented = sum(row[-2:] == [1, 1] for row in sample)
            report["operations"][operation] = {
                "frames": len(sample),
                "retained_draw_frames": drawing,
                "gpu_presented_draw_frames": gpu_presented,
                "present_modes": sorted({row[-1] for row in sample}),
                "timing": dict(zip(labels, map(summarize, zip(*sample)))),
            }
            if (name == "gpu" and gpu_presented == 0) or (name == "software" and (gpu_presented or drawing)):
                raise RuntimeError(f"{name} {operation} did not run with the requested rendering path")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=lambda value: Path(value).resolve())
    parser.add_argument("output", type=lambda value: Path(value).resolve())
    parser.add_argument("--width", type=int, default=920)
    parser.add_argument("--height", type=int, default=650)
    parser.add_argument("--frames", type=int, default=192)
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--present", choices=("default", "software", "hardware"), default="default")
    parser.add_argument("--compare-retained", action="store_true",
                        help="Compare matched software and GPU widget drawing in the native-editor-free Workspace")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if args.width < 480 or args.height < 360 or args.runs < 2 or args.frames < 33:
        parser.error("Use a non-compact workspace, at least two runs, and at least 33 frames per run")
    suffix = ".exe" if os.name == "nt" else ""
    mode = {"default": None, "software": 0, "hardware": 1}[args.present]
    if mode is not None and os.name != "nt":
        parser.error("Presentation mode selection requires Windows")
    if args.compare_retained and (mode is not None or os.name != "nt"):
        parser.error("Retained comparison selects both native Windows modes itself")

    args.output.mkdir(parents=True, exist_ok=True)
    source = args.output / "workspace_scroll.tn"
    target = args.output / ("workspace_scroll" + suffix)
    source.write_text(instrument_workspace(args.width, args.height, args.frames, mode, args.trace,
                                          args.compare_retained), encoding="utf-8")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk), TN_STDOUT_FLUSH="1")
    compiler = args.sdk / "bin" / ("tezzc" + suffix)
    if args.compare_retained:
        env["TEZZ_LIB"] = str(args.sdk / "lib")
    subprocess.run([compiler, "buildexe", source, target, "--verify"], cwd=ROOT, env=env, check=True, timeout=90)
    if args.compare_retained:
        result = profile_comparison(target, args.output, env, args)
        result.update(platform=platform.platform(), machine=platform.machine())
        result["sha256"] = {
            "instrumented_workspace": sha256(source.read_bytes()).hexdigest(),
            "compiler": sha256(compiler.read_bytes()).hexdigest(),
            "runtime": sha256((args.sdk / "bin" / "tnrt.dll").read_bytes()).hexdigest(),
        }
        write_report(args.output, result)
        return
    first_frames, timings, memory, growths = [], [], [], []
    configurations = set()
    for _ in range(args.runs):
        started, lines, (_, _, peak), growth = profile_run(target, args.output, env)
        ready = next(line.split()[1:] for line in lines if line.startswith("RENDER_READY "))
        timestamp, width, height, active_mode = map(int, ready)
        configurations.add((width, height, active_mode))
        memory.append(peak)
        growths.append(growth)
        first_frames.append(round((timestamp * 1000 - started) / 1e6, 3))
        sample = [list(map(int, line.split()[1:])) for line in lines
                  if line.startswith("RENDER_FRAME ")]
        if len(sample) != args.frames or first_frames[-1] < 0 or any(len(row) != (10 if args.trace else 1) for row in sample):
            raise RuntimeError("Incomplete frame trace or incompatible process clock")
        timings.extend(sample[1:])
    if len(configurations) != 1:
        raise RuntimeError(f"Framebuffer size or presentation mode changed between launches: {configurations}")
    result = {"platform": platform.platform(), "machine": platform.machine(),
              "width": width, "height": height, "requested_present": args.present, "active_present": active_mode,
              "first_launch_ms": first_frames[0], "subsequent_launches_ms": summarize(first_frames[1:]),
              "peak_working_set_mib": round(max(memory), 3), "scroll_working_sets": growths,
              "scroll_frames": len(timings), "scroll": dict(zip(TIMING_FIELDS, map(summarize, zip(*timings))))}
    write_report(args.output, result)


def write_report(output, result):
    report = json.dumps(result, indent=2) + "\n"
    (output / "render_profile.json").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
