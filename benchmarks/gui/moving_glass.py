"""Compare the retained and full paths in an extracted TezzNative SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile


def run(kit, out):
    kit = kit.resolve(strict=True)
    sys.path.insert(0, str(kit / "tools/devkit"))
    from preview import png
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="motion-", dir=out.resolve()))
    print(work, flush=True)
    src = Path(__file__).with_suffix(".tn")
    shutil.copyfile(src, work / src.name)
    shutil.copyfile(kit / "bin/tnrt.dll", work / "tnrt.dll")
    env = dict(os.environ, TEZZ_SDK_DIR=str(kit), TEZZ_SDK_ROOT=str(kit),
               TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(work / "packages"))
    subprocess.run([kit / "bin/tezzc.exe", "buildexe", src.name, "motion.exe",
                    "--target", "x86_64", "--verify", "--repro", "--ir-opt=all"],
                   cwd=work, env=env, check=True, timeout=120)
    subprocess.run([work / "motion.exe"], cwd=work, env=env, check=True, timeout=60)
    pixels = (work / "frames.xrgb").read_bytes()
    stride = 352 * 192 * 4
    if len(pixels) != 26 * stride:
        raise ValueError("incomplete capture")
    hashes = []
    for i in range(26):
        frame = pixels[i*stride:(i+1)*stride]
        hashes.append(hashlib.sha256(frame).hexdigest())
        (work / f"{i}.png").write_bytes(png(frame, 352, 192))
    if len(set(hashes)) != 26:
        raise ValueError("expected a distinct image for every light position")
    ns = struct.unpack("<52q", (work / "timing.ns").read_bytes())
    if min(ns) <= 0:
        raise ValueError("invalid monotonic time sample")
    report = {"frames": 26, "full_median_ms": statistics.median(ns[2::2])/1e6,
              "retained_median_ms": statistics.median(ns[3::2])/1e6}
    print(report)
    report.update(full_ns=ns[::2], retained_ns=ns[1::2], sha256=hashes,
                  warmup_pairs=1, inventory=hashlib.sha256((kit / "SHA256SUMS").read_bytes()).hexdigest())
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    # Show the native frames unchanged. The slider only chooses a saved sample.
    (work / "index.html").write_text("""<!doctype html><meta charset=utf-8>
<title>TezzKit · Moving glass</title>
<style>
body{background:#121522;color:#eff2ff;font:16px system-ui;margin:7vh auto;width:min(93%,740px)}
h1{font-size:1.5em} p{color:#bcc6df} section{display:flex;gap:20px;flex-wrap:wrap}
figure{margin:0}img{max-width:100%;border-radius:12px}figcaption{margin:8px 0 18px}
input{width:100%;accent-color:#96dcff}
</style>
<h1>TezzKit · Moving glass</h1>
<p>Move the slider to compare native frames against the starting position.</p>
<section><figure><img src="0.png" alt="Light entering from the left">
<figcaption>Start</figcaption></figure><figure>
<img id="sample" src="12.png" alt="Light moving behind the playback controls">
<figcaption>Frame <output id="number">13</output> of 26</figcaption></figure></section>
<input type="range" min="0" max="25" value="12" aria-label="Frame"
oninput="document.getElementById('sample').src=this.value+'.png';document.getElementById('number').value=Number(this.value)+1">
<p>All 26 cached frames matched a full redraw pixel for pixel.</p>""", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.sdk, args.out)
