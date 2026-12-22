"""Offline TEZX fault, probe replay and frame inspection. Outputs are redacted by default."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import struct
import sys

# The SDK puts this tool alongside its tezsdk directory.
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS if (TOOLS / "tezsdk").is_dir() else TOOLS.parent / "TEZZ-OS/tools"))
from tezsdk import image, project

RECORD = struct.Struct("<6q")
EVENTS = ("", "enter", "exit", "alloc", "free", "wait", "resume")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(n, lo=0, hi=2**63-1):
    require(type(n) is int and lo <= n <= hi, "expected a bounded integer")
    return n


class Symbols:
    def __init__(self, path, symbols_path=None, local=False):
        path = Path(path)
        self.info = image.inspect_image(project.read(path, image.SPEC["max_file_bytes"]))
        self.build = self.info["build_id"]
        self.rows = project.source_map(self.info, Path(symbols_path) if symbols_path else path.with_suffix(".tezdbg"))
        self.starts = [r["start_rva"] for r in self.rows]
        self.files, self.functions, self.local = {}, {}, local

    def verify(self, result):
        require(isinstance(result, dict) and result.get("build_id") == self.build, "guest build mismatch")

    def source(self, row):
        # Accept only fields from the hash-matched map. Never echo guest text,
        # command lines, source paths from the host, allocation IDs or task IDs.
        name, func = row["file"], row["function"]
        if not self.local:
            if name != "main.tn":
                name = self.files.setdefault(name, f"module-{len(self.files)+1}.tn")
            if func not in ("app_main", "main", "worker"):
                func = self.functions.setdefault((name, func), f"fn-{len(self.functions)+1}")
        return {"file": name, "function": func, "line": row["line"]}

    def at(self, rva):
        integer(rva, 0, self.info["image_bytes"]-1)
        index = bisect_right(self.starts, rva) - 1
        if index < 0 or self.rows[index]["end_rva"] <= rva:
            # Keep startup and alignment holes unattributed.
            return dict(rva=rva, file=None, function=None, line=None)
        return dict(rva=rva, **self.source(self.rows[index]))

    def sites(self, file, line):
        integer(line, 1)
        rows = [r for r in self.rows if r["line"] == line and r["file"] == file]
        require(rows, "no executable range for that source line")
        return [dict(rva=r["start_rva"], end_rva=r["end_rva"], **self.source(r)) for r in rows]


def diagnose(image_path, guest_dict, symbols_path=None, local=False, recorded=False):
    """Resolve the fault PC and optional debugger-provided, innermost-first return RVAs."""
    symbols = Symbols(image_path, symbols_path, local)
    symbols.verify(guest_dict)
    require(guest_dict.get("reason") == "fault", "expected a fault result")
    pc = guest_dict.get("fault_rva")
    callers = guest_dict.get("return_rvas", [])
    require(isinstance(callers, list) and len(callers) <= 63, "invalid return stack")
    # A return address points one instruction past the call. Stay inside the
    # call's range even when the next statement begins at the return PC.
    stack = [symbols.at(pc)] + [symbols.at(integer(rva, 1)-1) for rva in callers]
    if recorded:
        require(not callers, "choose one caller source")
        tasks = _replay(symbols, guest_dict, None)["tasks"]
        candidates = [t["stack"] for t in tasks if t["stack"] and not t["waiting"]]
        require(len(candidates) == 1, "recorded fault task is ambiguous")
        frames = candidates[0]
        require(all(frames[0][key] == stack[0][key] for key in ("file", "function")),
                "recorded frame does not match fault site")
        # Entry probes describe logical callers. Only the fault PC is a
        # machine address. A probe does not identify the call instruction.
        stack.extend(dict(rva=None, **src) for src in frames[1:])
    return dict(build_id=symbols.build, fault_rva=pc, stack=stack)


def _events(result):
    raw = result.get("stdout_hex")
    require(isinstance(raw, str) and 0 < len(raw) <= 8192, "missing or oversized trace")
    data = bytes.fromhex(raw)
    require(data and len(data) % RECORD.size == 0, "truncated probe stream")
    events, previous = [], {}
    for magic, at, tid, kind, key, size in RECORD.iter_unpack(data):
        require(magic == 0x315A54 and 0 < kind < len(EVENTS), "unknown probe record")
        require(at >= previous.get(tid, 0) and tid > 0, "invalid task clock")
        require((key > 0 if kind <= 4 else key == 0) and
                (size > 0 if kind == 3 else size == 0), "invalid probe fields")
        previous[tid] = at
        events.append((at, tid, EVENTS[kind], key, size))
    # A guest can switch tasks between reading the clock and the console
    # write. Preserve the stream order for equal timestamps.
    return sorted(events, key=lambda row: row[0])


def profile(image_path, guest_dict, symbols_path=None, local=False, stop_at=None):
    """Replay an explicitly instrumented guest. Durations are observed elapsed time."""
    symbols = Symbols(image_path, symbols_path, local)
    symbols.verify(guest_dict)
    return _replay(symbols, guest_dict, stop_at)


def _replay(symbols, guest_dict, stop_at):
    reason = guest_dict.get("reason")
    require(reason in ("exit", "fault", "expired", "cancel"), "unexpected guest result")
    events = _events(guest_dict)
    origin = events[0][0]
    timeline, tasks, live, functions = [], {}, {}, {}
    peak, total, live_bytes, allocated = 0, 0, 0, 0
    stopped = None
    if stop_at is not None:
        symbols.sites("main.tn", stop_at)
    for now, tid, kind, key, size in events:
        if tid not in tasks:
            tasks[tid] = dict(task=len(tasks)+1, active_ns=0, wait_ns=0, waiting=False,
                              last=now, frames=[], allocated_bytes=0, peak_depth=0)
        task = tasks[tid]
        number = task["task"]
        stack = task["frames"]
        dt = now - task["last"]
        task["last"] = now
        if task["waiting"]:
            require(kind == "resume", "unbalanced wait")
            task["wait_ns"] += dt
        elif stack:
            task["active_ns"] += dt
            stack[-1]["stats"]["self_ns"] += dt
            for frame in stack:
                frame["stats"]["inclusive_ns"] += dt
        row = dict(task=number, event=kind, ns=now-origin)
        if kind == "enter":
            sites = symbols.sites("main.tn", key)
            site = sites[0]
            require(all(s["function"] == site["function"] for s in sites), "ambiguous entry line")
            src = {k: site[k] for k in ("file", "function", "line")}
            fn = (number, src["file"], src["function"])
            stats = functions.setdefault(fn, dict(task=number, file=src["file"], function=src["function"],
                                                   calls=0, self_ns=0, inclusive_ns=0, allocated_bytes=0))
            stats["calls"] += 1
            stack.append(dict(src=src, stats=stats))
            task["peak_depth"] = max(task["peak_depth"], len(stack))
            row.update(src)
            if key == stop_at:
                stopped = dict(task=number, stack=[f["src"] for f in reversed(stack)])
        else:
            require(stack, "event outside instrumented frame")
            if kind == "exit":
                require(stack[-1]["src"]["line"] == key, "unbalanced frame")
                stack.pop()
            elif kind == "wait":
                task["waiting"] = True
            elif kind == "resume":
                require(task["waiting"], "resume without wait")
                task["waiting"] = False
            elif kind == "alloc":
                require((tid, key) not in live, "duplicate live allocation")
                live[tid, key] = dict(task=number, bytes=size, source=stack[-1]["src"])
                task["allocated_bytes"] += size
                stack[-1]["stats"]["allocated_bytes"] += size
                allocated += 1
                total += size
                live_bytes += size
                peak = max(peak, live_bytes)
            elif kind == "free":
                require((tid, key) in live, "release of unknown allocation")
                live_bytes -= live.pop((tid, key))["bytes"]
        timeline.append(row)
        if stopped:
            break
    require(stop_at is None or stopped, "breakpoint did not execute at a recorded entry")
    finished = reason == "exit" and not stopped
    if finished:
        require(all(not t["frames"] for t in tasks.values()), "incomplete trace")
    for task in tasks.values():
        task.pop("last")
        task["stack"] = [f["src"] for f in reversed(task.pop("frames"))]
    return dict(build_id=symbols.build, stop=stopped, tasks=list(tasks.values()),
                functions=list(functions.values()), timeline=timeline,
                allocation=dict(count=allocated, bytes=total, peak_bytes=peak,
                                outstanding=list(live.values()), leak_bytes=live_bytes if finished else None))


ROLES = ("", "Window", "Dialog", "Label", "Button", "Check", "Edit", "List", "Tree", "Table", "Menu", "Item")


def layout(report, budget_ns=16666667):
    """Read T7 offscreen capture geometry and timings. Text labels are private."""
    integer(budget_ns, 1)
    modes = report.get("modes")
    require(isinstance(modes, dict) and 1 <= len(modes) <= 16, "missing capture modes")
    result = []
    for mode, row in enumerate(modes.values(), 1):
        require(isinstance(row, dict) and isinstance(row.get("views"), dict), "missing views")
        for view, data in enumerate(row["views"].values(), 1):
            require(isinstance(data, dict) and isinstance(data.get("frames"), list), "missing frames")
            for index, frame in enumerate(data["frames"]):
                require(len(result) < 512 and isinstance(frame, dict), "invalid frame")
                tree = frame.get("tree")
                require(isinstance(tree, list) and 1 <= len(tree) <= 128, "invalid node count")
                nodes = []
                for i, item in enumerate(tree):
                    require(isinstance(item, list) and len(item) == 9, "invalid capture node")
                    _, role, x, y, w, h, focused, checked, _ = item
                    integer(role, 1, len(ROLES)-1)
                    for n in (x, y, w, h):
                        integer(n, -65536, 65536)
                    if not i:
                        require(role in (1, 2) and x == y == 0 and min(w, h) > 0, "invalid root")
                        width, height = w, h
                    clipped = min(w, h) <= 0 or min(x, y) < 0 or x+w > width or y+h > height
                    nodes.append(dict(role=ROLES[role], x=x, y=y, width=w, height=h,
                                      focused=bool(integer(focused, 0, 1)),
                                      checked=bool(integer(checked, 0, 1)), clipped=clipped))
                submit = integer(frame.get("input_to_submit_ns"))
                ready = integer(frame.get("submit_to_offscreen_ns"))
                result.append(dict(mode=mode, view=view, index=index, width=width, height=height,
                                   dpi=integer(data.get("dpi"), 1, 8192), input_to_submit_ns=submit,
                                   submit_to_offscreen_ns=ready, over_budget=submit+ready > budget_ns,
                                   damaged_pixels=integer(frame.get("damaged_pixels"), 0, width*height),
                                   nodes=nodes, clipped=sum(n["clipped"] for n in nodes),
                                   focused_controls=sum(n["focused"] for n in nodes[1:])))
    require(result, "no captured frames")
    return dict(budget_ns=budget_ns, frames=result)


def layout_page(report, budget_ns=16666667):
    """No script, external fonts, screenshots, user labels, keys or raw report fields."""
    data = layout(report, budget_ns)
    chunks = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>TEZX frame inspector</title><style>
*{box-sizing:border-box}body{margin:auto;padding:3vw;max-width:1080px;font:16px/1.55 system-ui;
color:#e5eaf7;background:#111621;font-variant-numeric:tabular-nums}
p{color:#c1ccdf}details{background:#1c2535;border:1px solid #3c4759;border-radius:10px;
margin:10px 0;padding:14px}summary{cursor:pointer}summary:focus-visible{outline:2px solid #7ee6d7}
table{width:100%;text-align:left;border-collapse:collapse}td,th{padding:6px;border-top:1px solid #394962}
svg{display:block;width:100%;max-height:42vh;margin:1em auto}
rect{fill:#263347;stroke:#8da6ce;stroke-width:2}.focus{stroke:#5de7c2}.clip{stroke:#ff8d72}
rect:hover{fill:#425979}.warn{color:#ffac90;font-weight:600}.ok{color:#6de4c4}
</style><main><h1>TEZX frame inspector</h1>""",
              f"<p>{len(data['frames'])} frames · {budget_ns/1e6:.2f} ms offscreen budget · "
              "Green marks focus. Coral marks clipped bounds. Expand a frame for node details.</p>"]
    for i, frame in enumerate(data["frames"]):
        total = (frame["input_to_submit_ns"] + frame["submit_to_offscreen_ns"])/1e6
        flag = "warn" if frame["over_budget"] or frame["clipped"] else "ok"
        w, h = frame["width"], frame["height"]
        area = frame["damaged_pixels"] * 100 / (w*h)
        chunks.append(f'<details{" open" if not i else ""}><summary>'
                      f'Mode {frame["mode"]} · View {frame["view"]} · Frame {frame["index"]} · '
                      f'{w} × {h} at {frame["dpi"]} dpi · <span class="{flag}">{total:.3f} ms · '
                      f'{frame["clipped"]} clipped</span></summary>'
                      f'<p>Input to submission {frame["input_to_submit_ns"]/1e6:.3f} ms · '
                      f'Submission to offscreen {frame["submit_to_offscreen_ns"]/1e6:.3f} ms · '
                      f'{area:.1f}% damaged</p><svg role="img" aria-label="Control bounds" viewBox="0 0 {w} {h}">')
        rows = []
        for j, node in enumerate(frame["nodes"]):
            label = f'{j} {node["role"]}'
            x, y, a, b = [node[k] for k in ("x", "y", "width", "height")]
            tags = ", ".join(k for k in ("clipped", "focused", "checked") if node[k])
            style = "clip" if node["clipped"] else "focus" if j and node["focused"] else ""
            chunks.append(f'<rect class="{style}" x="{x}" y="{y}" width="{max(0,a)}" height="{max(0,b)}">'
                          f'<title>{label} {tags}</title></rect>')
            rows.append(f"<tr><td>{label}</td><td>{x}, {y}</td><td>{a} × {b}</td><td>{tags}</td></tr>")
        chunks.append("</svg><table><tr><th>Node</th><th>Origin</th><th>Size</th><th>State</th></tr>")
        chunks.extend(rows)
        chunks.append("</table></details>")
    return "\n".join(chunks) + "</main></html>\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="command", required=True)
    for command in ("fault", "profile", "breakpoints"):
        sub = actions.add_parser(command)
        sub.add_argument("--image", required=True, type=Path)
        sub.add_argument("--symbols", type=Path)
        sub.add_argument("--local", action="store_true", help="show trusted project file and function names locally")
        if command == "breakpoints":
            sub.add_argument("--site", required=True, help="project-relative file.tn:line")
        else:
            sub.add_argument("--guest-result", type=Path, required=True)
        if command == "profile":
            sub.add_argument("--stop-at", type=int, help="pause replay at a recorded main.tn entry line")
        if command == "fault":
            sub.add_argument("--recorded", action="store_true", help="include callers from a probe-only trace")
    sub = actions.add_parser("frames")
    sub.add_argument("--report", type=Path, required=True)
    sub.add_argument("--budget-ns", type=int, default=16666667)
    sub.add_argument("--html", type=Path, help="also create a new standalone interactive report")
    args = parser.parse_args()
    try:
        if args.command == "frames":
            report = project.document(args.report, 8388608)
            result = layout(report, args.budget_ns)
            if args.html:
                page = layout_page(report, args.budget_ns)
                with args.html.open("x", encoding="utf-8") as f:
                    f.write(page)
        elif args.command == "breakpoints":
            symbols = Symbols(args.image, args.symbols, args.local)
            name, line = args.site.rsplit(":", 1)
            result = dict(build_id=symbols.build, ranges=symbols.sites(name, int(line)))
        else:
            guest = project.document(args.guest_result, 131072)
            if args.command == "profile":
                result = profile(args.image, guest, args.symbols, args.local, args.stop_at)
            else:
                result = diagnose(args.image, guest, args.symbols, args.local, args.recorded)
    except (OSError, ValueError, RecursionError):
        # Third-party and SDK exceptions can contain input strings or absolute paths.
        parser.error("check the image, matching source map, selected event, report and output path")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
