"""Windows x64 offscreen raster, semantic snapshot and GUI regression checks."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
VIEWS = {"desktop": (1366, 768, 96), "compact": (480, 360, 96),
         "scaled": (1366, 768, 144), "fractional": (801, 601, 120)}
REGRESSIONS = ("gui/host_surface", "gui/virtual_rows", "gui/automatic_viewport",
               "gui/localized_data", "regression/modularization/tzcss_grid",
               "regression/modularization/tzcss_stylesheet")


class MemoryCounters(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("faults", ct.c_uint32),
                ("peak_working_set", ct.c_size_t), ("other", ct.c_size_t * 7)]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def expected(width, height, dpi, step):
    """Independent physical layout and accessibility oracle, in traversal order."""
    def snap(dp):
        return (dp * dpi + 48) // 96

    available = width * 96 // dpi
    span = min(500, available - 48)
    margin = (available - span) // 2
    top = (height * 96 // dpi - 252) // 2
    x = snap(margin)
    right = snap(margin + span)
    gap = snap(12)
    split = x + (right - x - gap) // 2
    result = [[1, 1, 0, 0, width, height, 1, 0, "Account"]]
    for key, (role, y, h, name) in enumerate([
            (3, 0, 36, "Your profile"), (3, 56, 24, "Display name"),
            (6, 84, 44, "Name"), (5, 144, 32, "Show name on desktop"),
            (4, 208, 44, "Cancel"), (4, 208, 44, "Save")], 1):
        left = split + gap if key == 6 else x
        end = split if key == 5 else right
        result.append([key, role, left, snap(top + y), end - left, snap(top + y + h) - snap(top + y),
                       int(key == (6 if step else 3)), int(key == 4 and step), name])
    return result


def snapshots(output, folder):
    rows = iter(output.splitlines())
    views = {}
    for name, (w, h, dpi) in VIEWS.items():
        kind, *data = next(rows).split()
        assert kind == "view"
        width, height, scale, backing, state = map(int, data)
        assert (width, height, scale, backing) == (w, h, dpi, w*h*4)
        assert 0 < state <= 96*1024
        frames = []
        for step in (0, 1):
            kind, *data = next(rows).split()
            index, input_ns, ready_ns, pixels, hits = map(int, data)
            assert kind == "frame" and index == step and min(input_ns, ready_ns) >= 0
            tree = []
            for _ in range(7):
                kind, *data, label = next(rows).split(maxsplit=9)
                assert kind == "node"
                tree.append([*map(int, data), label])
            assert tree == expected(w, h, dpi, step), (name, step, tree)
            damaged = sum(tree[key][4] * tree[key][5] for key in (3, 4, 6))
            assert (pixels, hits) == ((damaged, 5) if step else (w*h, 0))
            frames.append(dict(input_to_submit_ns=input_ns, submit_to_offscreen_ns=ready_ns,
                               damaged_pixels=pixels, decoded_hits=hits, tree=tree))
        image = folder / (name + ".ppm")
        assert image.read_bytes() == image.with_suffix(".ppm.full").read_bytes(), name
        baseline = HERE / "reference" / (name + ".png")
        with Image.open(image) as actual, Image.open(baseline) as ref:
            assert actual.size == ref.size == (w, h)
            assert actual.mode == ref.mode == "RGB" and actual.tobytes() == ref.tobytes(), name
        views[name] = dict(dpi=dpi, backing_bytes=backing, state_bytes=state,
                           reference=digest(baseline), frames=frames)
    assert next(rows, None) is None
    return views


def measured(exe, env):
    # Keep the process handle open after exit. Account for the child only,
    # including startup, control checks, reporting and writing test images.
    with subprocess.Popen([exe], cwd=exe.parent, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW) as p:
        try:
            output, errors = p.communicate(timeout=45)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise
        assert p.returncode == 0 and not errors, (p.returncode, output, errors)
        handle = ct.c_void_p(int(p._handle))
        created, exited, kernel, user = (ct.c_uint64() for _ in range(4))
        if not ct.WinDLL("kernel32").GetProcessTimes(
                handle, ct.byref(created), ct.byref(exited), ct.byref(kernel), ct.byref(user)):
            raise ct.WinError()
        counters = MemoryCounters(size=ct.sizeof(MemoryCounters))
        if not ct.WinDLL("psapi").GetProcessMemoryInfo(handle, ct.byref(counters), counters.size):
            raise ct.WinError()
        assert counters.peak_working_set > 0
        return output.decode("ascii"), (kernel.value + user.value)*100, counters.peak_working_set


def main():
    if not __debug__ or os.name != "nt":
        raise SystemExit("Requires Windows and Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tezzc", "runtime-dir", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    cc, out = args.tezzc.resolve(strict=True), args.out.resolve()
    out.mkdir(parents=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    dll = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk))
    source = (HERE.parent / "scenario.tn").read_bytes() + b"\n" + (HERE / "replay.tn").read_bytes()
    report = dict(passed=False, compiler=digest(cc), runtime=digest(dll), modes={})
    try:
        for mode, options in (("default", []), ("all", ["--ir-opt=all"])):
            folder = out / mode
            folder.mkdir()
            shutil.copyfile(dll, folder / dll.name)
            row = report["modes"][mode] = dict(regressions=[])
            for test in ("panel", "worker", *REGRESSIONS):
                src = folder / (Path(test).name + ".tn")
                if test == "panel":
                    src.write_bytes(source)
                elif test == "worker":
                    shutil.copyfile(HERE / "worker.tn", src)
                else:
                    shutil.copyfile(ROOT / f"TEZZ/tests/{test}.tn", src)
                exe = src.with_suffix(".exe")
                subprocess.run([cc, "buildexe", src, exe, "--target", "x86_64", "--verify",
                                "--repro", *options], env=env, cwd=folder, check=True, timeout=90)
                if test == "panel":
                    output, row["cpu_ns"], row["peak_working_set_bytes"] = measured(exe, env)
                    (folder / "output.txt").write_text(output, encoding="ascii")
                    row["views"] = snapshots(output, folder)
                else:
                    # Grid loads an existing theme using a repository-relative path.
                    subprocess.run([exe], env=env, cwd=ROOT, check=True, timeout=60,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
                    row["regressions"].append(test)
        report["passed"] = True
        print("PASS 8 image pairs, 16 semantic trees, 2 slow worker runs and 12 GUI regressions")
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
