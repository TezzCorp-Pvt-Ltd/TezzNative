"""Build the live example and compare headless replays against reviewed RGB output."""
import argparse
import ctypes as ct
from ctypes import wintypes as wt
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
EXAMPLES = ROOT / "TEZZ/examples/dx"
VIEWS = {"light": (900, 600, 120), "dark": (1366, 768, 144),
         "compact": (360, 360, 96), "contrast": (1040, 900, 192)}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def window_check(exe):
    user = ct.WinDLL("user32", use_last_error=True)
    user.PostMessageW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    user.SetWindowPos.argtypes = (wt.HWND, wt.HWND, ct.c_int, ct.c_int, ct.c_int, ct.c_int, wt.UINT)
    user.GetWindowThreadProcessId.argtypes = (wt.HWND, ct.POINTER(wt.DWORD))
    user.GetWindowTextW.argtypes = (wt.HWND, wt.LPWSTR, ct.c_int)
    info = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW,
                                  wShowWindow=subprocess.SW_HIDE)
    with subprocess.Popen([exe], cwd=exe.parent, startupinfo=info,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        windows = []
        @ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def find(hwnd, data):
            pid = wt.DWORD()
            user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
            if pid.value == p.pid:
                title = ct.create_unicode_buffer(128)
                user.GetWindowTextW(hwnd, title, len(title))
                if title.value == "TezzNative | Appearance":
                    windows.append(hwnd)
            return True

        try:
            for i in range(120):
                if p.poll() is not None:
                    raise AssertionError((p.returncode, p.communicate()))
                user.EnumWindows(find, 0)
                if windows:
                    break
                time.sleep(0.05)
            assert windows, "missing Appearance window"
            hwnd = windows[0]
            time.sleep(0.35)
            assert user.SetWindowPos(hwnd, None, 0, 0, 560, 490, 0x16)
            time.sleep(0.25)
            # Tab to Dark mode, toggle, tab to Done, then activate.
            for key in (9, 32, 9, 9, 9, 9, 9, 13):
                assert user.PostMessageW(hwnd, 0x100, key, 1)
                assert user.PostMessageW(hwnd, 0x101, key, 0xC0000001)
                time.sleep(0.06)
            out, err = p.communicate(timeout=4)
            assert p.returncode == 0 and not out and not err, (p.returncode, out, err)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()


def snapshots(folder, output):
    timings = [list(map(int, line.split())) for line in output.splitlines()]
    assert len(timings) == len(VIEWS), timings
    views = {}
    for index, (name, geometry) in enumerate(VIEWS.items()):
        width, height, dpi, mode, first, cached = timings[index]
        assert (width, height, dpi) == geometry and mode == index
        assert min(first, cached) >= 0
        path = folder / (name + ".ppm")
        assert path.read_bytes() == path.with_suffix(".ppm.cached").read_bytes(), name
        baseline = HERE / "reference" / (name + ".png")
        with Image.open(path) as actual, Image.open(baseline) as ref:
            assert actual.mode == ref.mode == "RGB"
            assert actual.size == ref.size == (width, height)
            assert actual.tobytes() == ref.tobytes(), name
        views[name] = dict(first_ns=first, cached_ns=cached, reference=digest(baseline))
    return views


def main():
    if not __debug__:
        raise SystemExit("Assertions required")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--window", action="store_true", help="also exercise a Windows desktop window")
    args = cli.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    cc = args.tezzc.resolve(strict=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk))
    report = dict(passed=False, compiler=digest(cc), runtime=digest(dll), modes={})
    try:
        for mode, flags in (("default", []), ("all", ["--ir-opt=all"])):
            work = out / mode
            work.mkdir()
            shutil.copyfile(dll, work / dll.name)
            shutil.copytree(EXAMPLES / "lib/liquid", work / "lib/liquid")
            for src in (EXAMPLES / "liquid_glass.tn", HERE / "preview.tn"):
                shutil.copyfile(src, work / src.name)
                subprocess.run([cc, "buildexe", src.name, src.stem + ".exe", "--target",
                                "x86_64", "--verify", "--repro", *flags], env=env,
                               cwd=work, check=True, timeout=90)
            assert digest(work / dll.name) == report["runtime"]
            run = subprocess.run([work / "preview.exe"], cwd=work, check=True,
                                 env=env, capture_output=True, timeout=35)
            assert not run.stderr, run
            row = report["modes"][mode] = dict(views=snapshots(work, run.stdout), window=False)
            if args.window:
                window_check(work / "liquid_glass.exe")
                row["window"] = True
        report["passed"] = True
        print("PASS 8 glass comparisons with full and cached rendering, window test", args.window)
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
