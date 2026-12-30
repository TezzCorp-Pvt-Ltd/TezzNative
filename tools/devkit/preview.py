"""Build a trusted TezzKit component, inspect its submitted controls, and capture native pixels."""
import argparse
import base64
from contextlib import contextmanager
import hashlib
from html import escape
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = Path(__file__).resolve().parent
RECORD = struct.Struct("<8q64s64s8q")
ROLES = ("", "Label", "Button", "Field", "Progress", "Toggle", "List", "Menu", "Dialog",
         "Menu item", "Cell", "Title", "Subtitle", "Badge", "Play", "Pause")
FLAGS = ("checked", "focus", "primary", "disabled", "pressed", "selected", "paste", "panel")
HOST_ERRORS = {
    1: "cannot open the kit",
    2: "component rejected the canvas or did not submit its declared item count at serial 1",
    3: "cannot paint the frame, check font coverage and control widths",
    4: "cannot acknowledge the submitted frame",
    5: "incompatible frame metadata",
    6: "cannot save the capture",
}


def read_limit(path, maximum):
    with path.open("rb") as f:
        data = f.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError(f"{path.name} exceeds {maximum} bytes")
    return data


def png(raw, width, height):
    """Pack unchanged XRGB8888 channels as an opaque RGB PNG."""
    if len(raw) != width * height * 4:
        raise ValueError("incomplete XRGB frame")

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    rows = bytearray((1 + width * 3) * height)
    for y in range(height):
        start = y * (1 + width * 3) + 1
        src = y * width * 4
        for c in range(3):
            rows[start+c:start+width*3:3] = raw[src+2-c:src+width*4:4]
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def inspect(raw, width, height):
    if not 0 < len(raw) <= RECORD.size * 128 or len(raw) % RECORD.size:
        raise ValueError("invalid control count")
    nodes, ids, overlaps = [], set(), []
    for row in RECORD.iter_unpack(raw):
        (key, kind, x, y, w, h, font, style, caption, label,
         role, scope, group, identity, index, column, anchor, caret) = row
        if key in ids or not 1 <= key <= 255 or not 1 <= kind <= 6 or not 1 <= role < len(ROLES):
            raise ValueError(f"invalid control identity or role #{key}")
        if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
            raise ValueError(f"control #{key} exceeds the canvas")
        if b"\0" not in caption or b"\0" not in label or not label[0] or not 0 <= style <= 255:
            raise ValueError(f"invalid name or style for control #{key}")
        ids.add(key)
        flags = [name for i, name in enumerate(FLAGS) if style & (1 << i)]
        for other in nodes:
            # Panels overlap their background by design. Compare siblings only.
            if scope != other["scope"] or style & 128 or "panel" in other["flags"]:
                continue
            if (x < other["x"] + other["w"] and other["x"] < x + w
                    and y < other["y"] + other["h"] and other["y"] < y + h):
                overlaps.append([other["id"], key])
        nodes.append(dict(id=key, kind=kind, role=ROLES[role], x=x, y=y, w=w, h=h, font=font,
                          flags=flags, caption=caption.split(b"\0", 1)[0].decode(),
                          label=label.split(b"\0", 1)[0].decode(), scope=scope, group=group,
                          key=identity, row=index, column=column, anchor=anchor, caret=caret))
    return dict(width=width, height=height, controls=nodes, overlaps=overlaps)


@contextmanager
def workspace():
    directory = tempfile.TemporaryDirectory(prefix="tezz-preview-")
    try:
        yield Path(directory.name)
    finally:
        # Windows can hold the just-exited process image mapped briefly.
        for delay in (0.02, 0.05, 0.1, 0.25, 0.5, 1, 2, 3):
            try:
                directory.cleanup()
                break
            except PermissionError:
                time.sleep(delay)
        else:
            directory.cleanup()


def render(sdk, source, width, height, theme="auto", light=52):
    compiler_dir = sdk / "bin" if (sdk / "bin/tezzc.exe").is_file() else sdk / "TEZZC"
    compiler = compiler_dir / "tezzc.exe"
    if not compiler.is_file():
        raise ValueError(f"missing x64 compiler in {sdk}")
    host = (HERE / "preview_host.tn").read_text(encoding="utf-8")
    host = (host.replace("PREVIEW_PIXELS", str(width * height))
            .replace("PREVIEW_WIDTH", str(width)).replace("PREVIEW_HEIGHT", str(height))
            .replace("PREVIEW_LIGHT", str(light)))
    for name in ("auto", "bright", "opaque", "contrast", "economy"):
        host = host.replace("PREVIEW_" + name.upper(), "true" if theme == name else "false")
    with workspace() as work:
        (work / "component.tn").write_bytes(source)
        (work / "main.tn").write_text(host, encoding="utf-8")
        shutil.copyfile(compiler_dir / "tnrt.dll", work / "tnrt.dll")
        env = dict(os.environ, TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk),
                   TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "cache"))
        with tempfile.TemporaryFile() as log:
            compiled = subprocess.run([compiler, "buildexe", "main.tn", "preview.exe", "--target",
                                       "x86_64", "--verify", "--repro", "--ir-opt=all"],
                                      env=env, cwd=work, stdin=subprocess.DEVNULL,
                                      stdout=log, stderr=subprocess.STDOUT, timeout=60)
            if compiled.returncode:
                log.seek(0)
                diagnostic = log.read(8192).decode(errors="replace").replace("\r\n", "\n")
                raise ValueError(diagnostic.strip() or "compile failed")
        run = subprocess.run([work / "preview.exe"], cwd=work, env=env, timeout=10,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        if run.returncode:
            raise ValueError(HOST_ERRORS.get(run.returncode, f"host exited {run.returncode}"))
        layout = inspect(read_limit(work / "nodes.bin", RECORD.size * 128), width, height)
        image = png(read_limit(work / "image.xrgb", width * height * 4), width, height)
        layout["source_sha256"] = hashlib.sha256(source).hexdigest()
        layout["png_sha256"] = hashlib.sha256(image).hexdigest()
        return layout, image


def inspector(layout, image, live):
    width, height = layout["width"], layout["height"]
    rows, boxes, selectors = [], [], []
    for p in layout["controls"]:
        key = p["id"]
        label = escape(p["label"])
        details = escape(" · ".join([p["role"], *p["flags"]]))
        if p["role"] == "Cell":
            details += f' · row {p["row"]} · column {p["column"]} · key {p["key"]}'
        if p["role"] == "Field":
            details += f' · anchor {p["anchor"]} · caret {p["caret"]}'
        rows.append(f'<a id="c{key}" href="#c{key}"><b>#{key} &nbsp;{label}</b><small>{details}</small>'
                    f'<code>({p["x"]}, {p["y"]}) &nbsp; {p["w"]} × {p["h"]} &nbsp; {p["font"]} px</code></a>')
        box = (f'left:{p["x"]*100/width}%;top:{p["y"]*100/height}%;'
               f'width:{p["w"]*100/width}%;height:{p["h"]*100/height}%')
        boxes.append(f'<a href="#c{key}" id="b{key}" title="{label}" tabindex="-1" style="{box}"></a>')
        selectors += [f'main:has(#c{key}:is(:target,:hover,:focus)) #b{key}',
                      f'main:has(#b{key}:hover) #c{key}']
    refresh = '<meta http-equiv="refresh" content="2">' if live else ""
    pairs = ", ".join(f"#{a} and #{b}" for a, b in layout["overlaps"][:12])
    warning = f"<p>Review overlapping siblings · {pairs}</p>" if pairs else ""
    data = base64.b64encode(image).decode("ascii")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">{refresh}
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TezzKit · Layout inspector</title>
<style>
body{{margin:4vw auto;width:min(92%,1160px);background:#091220;color:#edf6ff;font:15px system-ui}}
header,main{{display:flex;align-items:baseline;justify-content:space-between;gap:24px;flex-wrap:wrap}}
header{{margin-bottom:20px}}h1{{font-size:22px;margin:0}}p{{color:#ffcb87}}
figure{{position:relative;max-width:100%;margin:0;align-self:start}}
img{{width:100%;display:block}}figure a{{position:absolute}}
nav{{flex:1;min-width:min(290px,100%);align-self:start}}small,code{{display:block;color:#b6d3ec;margin-top:4px}}
nav a{{display:block;padding:12px;color:inherit;text-decoration:none;border-top:1px solid #24405a;overflow-wrap:anywhere}}
a:hover,a:target,a:focus-visible,{",".join(selectors)}{{outline:2px solid #6fe7fa;outline-offset:-2px;background:#69ddfa18}}
</style><header><h1>TezzKit · Layout inspector</h1>
<span>{width} × {height} &nbsp; · &nbsp; {len(rows)} controls &nbsp; · &nbsp; {layout["source_sha256"][:10]}</span></header>
{warning}<main><figure style="width:{width}px"><img alt="Native preview" src="data:image/png;base64,{data}">
{''.join(boxes)}</figure><nav aria-label="Controls">{''.join(rows)}</nav></main></html>"""


def publish(out, layout, image, live):
    # Each file is replaced atomically. The HTML embeds its own matching PNG.
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp)
        (stage / "preview.png").write_bytes(image)
        (stage / "layout.json").write_text(json.dumps(layout, indent=2) + "\n", encoding="utf-8")
        (stage / "preview.html").write_text(inspector(layout, image, live), encoding="utf-8")
        for name in ("preview.png", "layout.json", "preview.html"):
            os.replace(stage / name, out / name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=HERE / "preview.tn")
    parser.add_argument("--sdk", type=Path, default=HERE.parents[1])
    parser.add_argument("--out", type=Path, default=Path("build/preview"))
    parser.add_argument("--width", type=int, default=392)
    parser.add_argument("--height", type=int, default=272)
    parser.add_argument("--watch", action="store_true", help="rebuild on edits until Ctrl+C")
    parser.add_argument("--theme", choices=("auto", "bright", "dark", "opaque", "contrast", "economy"), default="auto")
    parser.add_argument("--light", type=int, default=52, help="reflection centre from 0 to 256")
    args = parser.parse_args(argv)
    if not 0 <= args.light <= 256:
        parser.error("light must be between 0 and 256")
    if not (1 <= args.width <= 2048 and 1 <= args.height <= 2048):
        parser.error("each dimension must be between 1 and 2048")
    if args.source.suffix.lower() != ".tn":
        parser.error("expected a .tn component")
    sdk, out = args.sdk.resolve(), args.out.resolve()
    if (sdk / "devkit.json").exists() and out.is_relative_to(sdk):
        parser.error("choose a preview output outside the extracted SDK")
    last, failure = None, ""
    while True:
        try:
            source = read_limit(args.source, 1024 * 1024)
            if source != last:
                last = source
                layout, image = render(sdk, source, args.width, args.height, args.theme, args.light)
                out.mkdir(parents=True, exist_ok=True)
                publish(out, layout, image, args.watch)
                failure = ""
                print(f'{out / "preview.html"} · {len(layout["controls"])} controls'
                      f' · {len(layout["overlaps"])} overlap pairs', flush=True)
            if not args.watch:
                return 0
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            message = str(exc).replace("component.tn", str(args.source))
            if failure != message:
                print(f"Preview failed · {message}", file=sys.stderr, flush=True)
                failure = message
            if not args.watch:
                return 1
        time.sleep(0.4)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
