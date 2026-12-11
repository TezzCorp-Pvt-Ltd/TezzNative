"""Measure the Workspace's first frame and sustained scrolling with a native SDK."""

import argparse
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


def instrument_workspace(width, height, frames, mode, trace):
    source = (EXAMPLES / "workspace.tn").read_text(encoding="utf-8")
    source = replace(source, '"TezzNative Workspace", 920, 650',
                     f'"TezzNative Workspace", {width}, {height}')
    setup = ""
    if mode is not None:
        setup += f"        if gui_win.fb_present_set_mode({mode}) != 0: ret 70\n"
    if trace:
        setup += "        window.measure_frames = 1\n"
    stages = ""
    if trace:
        stages = ', " ", '.join(('elapsed', 'window.frame_timing.layout_us', 'window.frame_timing.prepare_us',
                                  'window.frame_timing.accessibility_us', 'window.frame_timing.paint_us',
                                  'window.frame_timing.text_us', 'window.frame_timing.present_us',
                                  'window.frame_timing.upload_us', 'window.frame_timing.submit_us',
                                  'window.frame_timing.candidates'))
    return replace(source, "        ret tzgui.app.app_run(&app)", setup + f"""        if tzgui.app.app_step(&app) != 1: ret 71
        say("RENDER_READY ", gui_win.fb_time_us(), " ", window.tree.width, " ", window.tree.height, " ", gui_win.fb_present_mode())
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
            say("RENDER_FRAME ", {stages or 'elapsed'})
            i = i + 1
        say("RENDER_DONE")
        gui_win.sleep_ms(300)
        ret 0
""")


def summarize(values):
    ordered = sorted(values)
    return {"median": median(ordered), "p95": ordered[math.ceil(.95 * len(ordered)) - 1]}


def profile_run(target, output, env):
    started = perf_counter_ns()
    lines = []
    peak = None
    with subprocess.Popen([target], cwd=output, env=env, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as run:
        queue = Queue()
        reader = Thread(target=process_output, args=(run.stdout, queue), daemon=True)
        reader.start()
        try:
            while True:
                line = queue.get(timeout=120)
                if line is None:
                    break
                if line == "RENDER_DONE":
                    _, _, peak = process_sample(run.pid, include_peak=True)
                lines.append(line)
            status = run.wait(timeout=10)
            if status or peak is None:
                raise RuntimeError(f"Workspace probe exited with {status}\n" + "\n".join(lines))
        finally:
            if run.poll() is None:
                run.kill()
    return started, lines, peak


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=lambda value: Path(value).resolve())
    parser.add_argument("output", type=lambda value: Path(value).resolve())
    parser.add_argument("--width", type=int, default=920)
    parser.add_argument("--height", type=int, default=650)
    parser.add_argument("--frames", type=int, default=192)
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--present", choices=("default", "software", "hardware"), default="default")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if args.width < 480 or args.height < 360 or args.runs < 2 or args.frames < 33:
        parser.error("Use a non-compact workspace, at least two runs, and at least 33 frames per run")
    suffix = ".exe" if os.name == "nt" else ""
    mode = {"default": None, "software": 0, "hardware": 1}[args.present]
    if mode is not None and os.name != "nt":
        parser.error("Presentation mode selection requires Windows")

    args.output.mkdir(parents=True, exist_ok=True)
    source = args.output / "workspace_scroll.tn"
    target = args.output / ("workspace_scroll" + suffix)
    source.write_text(instrument_workspace(args.width, args.height, args.frames, mode, args.trace), encoding="utf-8")
    env = dict(os.environ, TEZZ_SDK_ROOT=str(args.sdk), TN_STDOUT_FLUSH="1")
    compiler = args.sdk / "bin" / ("tezzc" + suffix)
    subprocess.run([compiler, "buildexe", source, target, "--verify"], cwd=ROOT, env=env, check=True, timeout=90)
    first_frames, timings, memory = [], [], []
    configurations = set()
    for _ in range(args.runs):
        started, lines, peak = profile_run(target, args.output, env)
        ready = next(line.split()[1:] for line in lines if line.startswith("RENDER_READY "))
        timestamp, width, height, active_mode = map(int, ready)
        configurations.add((width, height, active_mode))
        memory.append(peak)
        first_frames.append(round((timestamp * 1000 - started) / 1e6, 3))
        sample = [list(map(int, line.split()[1:])) for line in lines
                  if line.startswith("RENDER_FRAME ")]
        if len(sample) != args.frames or first_frames[-1] < 0 or any(len(row) != (10 if args.trace else 1) for row in sample):
            raise RuntimeError("Incomplete frame trace or incompatible process clock")
        timings.extend(sample[1:])
    if len(configurations) != 1:
        raise RuntimeError(f"Framebuffer size or presentation mode changed between launches: {configurations}")
    labels = ("total_us", "layout_us", "prepare_us", "accessibility_us", "paint_us", "text_us",
              "present_us", "upload_us", "submit_us", "candidates")
    result = {"platform": platform.platform(), "machine": platform.machine(),
              "width": width, "height": height, "requested_present": args.present, "active_present": active_mode,
              "first_launch_ms": first_frames[0], "subsequent_launches_ms": summarize(first_frames[1:]),
              "peak_working_set_mib": round(max(memory), 3),
              "scroll_frames": len(timings), "scroll": dict(zip(labels, map(summarize, zip(*timings))))}
    report = json.dumps(result, indent=2) + "\n"
    (args.output / "render_profile.json").write_text(report, encoding="utf-8")
    print(report, end="")


if __name__ == "__main__":
    main()
