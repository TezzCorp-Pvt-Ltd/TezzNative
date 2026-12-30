"""Compare native preview captures. The HTML viewer only switches complete frames."""
import argparse
import base64
import json
from pathlib import Path
import sys


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sdk", type=Path, required=True)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    sdk = args.sdk.resolve(strict=True)
    previous = args.previous.resolve(strict=True)
    sys.path.insert(0, str(sdk / "tools/devkit"))
    from preview import render

    args.out.mkdir(parents=True)
    scene = (sdk / "tools/devkit/scene.tn").read_bytes()
    if scene != (previous / "tools/devkit/scene.tn").read_bytes():
        raise ValueError("Use identical scene sources")
    captures = {}
    reports = {}
    for name, kit, mode, centre in [
        ("Previous", previous, "dark", 52), ("Dark", sdk, "dark", 52),
        ("Light", sdk, "bright", 52), ("Right light", sdk, "dark", 218),
        ("Economy", sdk, "economy", 52), ("High contrast", sdk, "contrast", 52),
        ("Still", sdk, "contrast", 218), ("Original contrast", previous, "contrast", 52),
    ]:
        layout, frame = render(kit, scene, 720, 476, mode, centre)
        if layout["overlaps"] or len(layout["controls"]) != 5:
            raise ValueError((name, layout))
        reports[name] = layout
        captures[name] = base64.b64encode(frame).decode("ascii")
        (args.out / (name.lower().replace(" ", "-") + ".png")).write_bytes(frame)
    if any(row["controls"] != reports["Dark"]["controls"] for row in reports.values()):
        raise ValueError("geometry or accessibility drift")
    if captures.pop("Still") != captures["High contrast"] or captures.pop("Original contrast") != captures["High contrast"]:
        raise ValueError("contrast fallback drift")
    if len(set(captures.values())) != len(captures):
        raise ValueError("missing state change")
    viewer = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TezzKit · Glass comparison</title>
<style>
body{background:#0a0f1b;color:#f7f9ff;font:16px system-ui;margin:6vh auto;max-width:720px;padding:20px}
h1{font-size:26px;margin-bottom:8px}p{color:#c2cde4;line-height:1.5}
nav{display:flex;flex-wrap:wrap;gap:8px;margin:24px 0 14px}
button{font:inherit;font-size:14px;background:#172133;color:inherit;border:1px solid #424e63;padding:9px 14px;border-radius:20px;cursor:pointer}
button[aria-pressed=true]{background:#e3f5ff;color:#0e2144}
img{width:100%;height:auto;border-radius:16px;outline:1px solid #ffffff30}
</style><h1>TezzKit · Liquid Glass</h1>
<p>Compare the same playback controls across two SDK versions and lighting modes.</p>
<nav aria-label="Native captures"></nav><img width="720" height="476" alt="">
<p>Native Windows x64 captures at 720 × 476. Controls in the images are static.</p>
<script>
const frames=FRAMES, img=document.querySelector('img'), nav=document.querySelector('nav');
for(const name of Object.keys(frames)){
 const b=document.createElement('button'); b.textContent=name; nav.append(b);
 b.onclick=()=>{for(const el of nav.children) el.setAttribute('aria-pressed',String(el===b));
 img.src='data:image/png;base64,'+frames[name];img.alt=name+' playback preview';};
}
nav.children[1].click();
</script></html>"""
    (args.out / "index.html").write_text(viewer.replace("FRAMES", json.dumps(captures)), encoding="utf8")
    (args.out / "inspection.json").write_text(json.dumps(reports, indent=2), encoding="utf8")
    print("PASS 8 native captures, matched controls, stable high contrast")


if __name__ == "__main__":
    main()
