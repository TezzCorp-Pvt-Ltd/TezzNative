"""Exercise the portable software path with locally generated synthetic media."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CASES = ((64, 36, 7), (640, 360, 3), (1920, 1080, 1), (3840, 2160, 1))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def ffmpeg(exe, *args, data):
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-xerror", *args, "pipe:1"]
    return subprocess.run(cmd, check=True, input=data, capture_output=True, timeout=40).stdout


def reference(raw, decoded, exported, w, h, count):
    """Compare all samples to the fixed-point transform and the floating model."""
    area = w * h
    frame_bytes = area * 3 // 2
    assert len(decoded) == 4 * area * count and len(exported) == count * frame_bytes
    pixels = np.frombuffer(decoded, np.uint8).reshape(count, h, w, 4)
    assert not np.any(pixels[..., 3])
    error = 0.0
    for frame in range(count):
        def planes(data):
            p = np.frombuffer(data, np.uint8, frame_bytes, frame * frame_bytes)
            return (p[:area].reshape(h, w),
                    p[area:].reshape(2, h // 2, w // 2))

        y0, uv0 = planes(raw)
        y1, uv1 = planes(exported)
        for top in range(0, h, 64):
            rows = slice(top, top + 64)
            half = slice(top // 2, top // 2 + 32)
            y = y0[rows].astype(np.int32) - 16
            u, v = uv0[:, half].astype(np.int32).repeat(2, 1).repeat(2, 2) - 128
            rgb = pixels[frame, rows, :, 2::-1].astype(np.int32)
            exact = np.stack([298*y + 409*v, 298*y - 100*u - 208*v, 298*y + 516*u], 2)
            assert np.array_equal(rgb, ((exact + 128) // 256).clip(0, 255))
            # Independent BT.601 limited-range transform.
            luma = y * (255.0 / 219)
            red = luma + v * (1.402 * 255 / 224)
            blue = luma + u * (1.772 * 255 / 224)
            green = (luma - 0.299*red - 0.114*blue) / 0.587
            ideal = np.stack([red, green, blue], 2).clip(0, 255)
            error = max(error, float(np.abs(ideal - rgb).max()))
            r, g, b = rgb.transpose(2, 0, 1)
            assert np.array_equal(y1[rows], 16 + (66*r + 129*g + 25*b + 128) // 256)
            sums = rgb.reshape(-1, 2, w//2, 2, 3).sum((1, 3))
            chroma = sums @ np.array([[-38, 112], [-74, -94], [112, -18]])
            assert np.array_equal(uv1[:, half], (128 + (chroma+512)//1024).transpose(2, 0, 1))
    assert error <= 1.0, error
    return error


def exercise(work, exe, ff, data, w, h, count):
    encoded = ffmpeg(ff, "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}",
                     "-r", "30000/1001", "-i", "pipe:0", "-f", "yuv4mpegpipe", data=data)
    (work / "input.y4m").write_bytes(encoded)
    limits = [math.ceil(Fraction(i*1001*48000, 30000)) for i in range(count+1)]
    pcm = np.arange(2*limits[-1], dtype="<i2").tobytes()
    (work / "stereo.pcm").write_bytes(pcm)
    expected = b"".join(pcm[4*limits[i]:4*limits[i+1]] for i in reversed(range(count)))
    result = subprocess.run([exe], cwd=work, check=True, capture_output=True, timeout=60)
    assert not result.stderr, result.stderr
    decode, encode = [int(x) for x in result.stdout.split()]
    assert min(decode, encode) > 0
    assert (work / "ordered.pcm").read_bytes() == expected
    output = (work / "decoded.xrgb").read_bytes()
    back = ffmpeg(ff, "-f", "yuv4mpegpipe", "-i", "pipe:0", "-pix_fmt", "yuv420p",
                  "-f", "rawvideo", data=(work / "exported.y4m").read_bytes())
    error = reference(data, output, back, w, h, count)
    return dict(width=w, height=h, frames=count, decode_ns=decode, encode_ns=encode,
                max_rgb_error=error, pcm_sample_frames=limits[-1],
                decoded=sha256(output).hexdigest(), encoded=sha256(back).hexdigest())


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--ffmpeg", type=Path, help="local ffmpeg executable, defaults to imageio_ffmpeg")
    args = cli.parse_args()
    if args.ffmpeg is None:
        import imageio_ffmpeg
        args.ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    ff = args.ffmpeg.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    cc = args.tezzc.resolve(strict=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    version = shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk))
    info = subprocess.check_output([ff, "-version"], timeout=10).decode().splitlines()[0]
    report = dict(passed=False, compiler=digest(cc), runtime=digest(dll), ffmpeg=info, numpy=np.__version__,
                  modules={n: digest(sdk / f"lib/media/{n}.tn") for n in ("video", "videotime")},
                  source=digest(HERE / "probe.tn"), modes={})
    try:
        for mode, flags in (("default", []), ("all", ["--ir-opt=all"])):
            work = out / mode
            work.mkdir()
            (work / "lib").mkdir()
            release = json.loads(version.read_text())["version"]
            (work / "tezz.mod").write_text("name = videohost\nversion = 0.1.0\nmodule_root = lib\n"
                                           f"sdk_version = {release}\n")
            shutil.copyfile(HERE / "probe.tn", work / "probe.tn")
            shutil.copyfile(dll, work / dll.name)
            exe = work / "video.exe"
            subprocess.run([cc, "buildexe", "probe.tn", exe.name, "--target", "x86_64",
                            "--verify", "--repro", *flags], env=env, cwd=work, check=True, timeout=90)
            assert digest(work / dll.name) == report["runtime"]
            rows = report["modes"][mode] = []
            rng = np.random.default_rng(7881)
            for w, h, count in CASES:
                data = rng.bytes(count*w*h*3//2)
                row = exercise(work, exe, ff, data, w, h, count)
                rows.append(row)
                print("PASS", mode, w, h, count, row["max_rgb_error"], flush=True)
        for first, second in zip(*report["modes"].values()):
            assert first["decoded"] == second["decoded"] and first["encoded"] == second["encoded"]
        report["passed"] = True
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
