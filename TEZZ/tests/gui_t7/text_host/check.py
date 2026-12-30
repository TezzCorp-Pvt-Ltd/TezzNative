"""Exercise the Windows GUI text provider and cross-check its fallback font."""
import argparse
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def glyphs(family):
    """Ask GDI for the requested face's own glyphs, without font linking."""
    gdi = ct.WinDLL("gdi32")
    ptr = ct.c_void_p
    gdi.CreateCompatibleDC.restype = gdi.CreateFontW.restype = gdi.SelectObject.restype = ptr
    gdi.SelectObject.argtypes = (ptr, ptr)
    gdi.GetTextFaceW.argtypes = (ptr, ct.c_int, ct.c_wchar_p)
    gdi.GetGlyphIndicesW.argtypes = (ptr, ct.c_wchar_p, ct.c_int, ct.POINTER(ct.c_ushort), ct.c_uint)
    gdi.DeleteObject.argtypes = gdi.DeleteDC.argtypes = (ptr,)
    dc = gdi.CreateCompatibleDC(None)
    assert dc
    font = previous = None
    try:
        font = gdi.CreateFontW(-36, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 0, 0, family)
        assert font
        previous = gdi.SelectObject(dc, font)
        assert previous
        selected = ct.create_unicode_buffer(32)
        assert gdi.GetTextFaceW(dc, len(selected), selected) > 0
        assert selected.value == family, (family, selected.value)
        # GGI_MARK_NONEXISTING_GLYPHS returns 0xffff for missing characters.
        text = "Aक्षि"
        ids = (ct.c_ushort * len(text))()
        assert gdi.GetGlyphIndicesW(dc, text, len(text), ids, 1) == len(text)
        return list(ids)
    finally:
        if previous:
            gdi.SelectObject(dc, previous)
        if font:
            gdi.DeleteObject(font)
        gdi.DeleteDC(dc)


def measurements(output):
    values = [int(line) for line in output.splitlines()]
    assert len(values) == 8, values
    fields = ("mixed_advance", "conjunct_advance", "zwnj_advance", "matched_ink_pixels")
    assert all(0 < first < second for first, second in zip(values[:4], values[4:])), values
    return {"18px": dict(zip(fields, values[:4])), "36px": dict(zip(fields, values[4:]))}


def main():
    if not __debug__ or os.name != "nt":
        raise SystemExit("Use Python with assertions on Windows")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tezzc", type=Path, required=True)
    parser.add_argument("--runtime-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    compiler = args.tezzc.resolve(strict=True)
    out = args.out.resolve()
    out.mkdir(parents=True)
    sdk = out / "sdk"
    shutil.copytree(ROOT / "TEZZ/lib", sdk / "lib")
    shutil.copyfile(ROOT / "version.json", sdk / "version.json")
    (sdk / "bin").mkdir()
    runtime = shutil.copyfile(args.runtime_dir / "tnrt.dll", sdk / "bin/tnrt.dll")
    env = dict(os.environ, TEZZ_BUILD_CACHE="0", TEZZ_PACKAGE_CACHE=str(out / "cache"),
               TEZZ_SDK_ROOT=str(sdk), TEZZ_SDK_DIR=str(sdk))
    startup = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW,
                                     wShowWindow=subprocess.SW_HIDE)
    report = dict(passed=False, compiler=digest(compiler), runtime=digest(runtime),
                  typography=digest(sdk / "lib/gui/typography.tn"),
                  hd={m: digest(sdk / f"lib/gui/{m}.tn") for m in ("hd", "face", "facedata")}, runs={})
    try:
        fonts = report["glyph_ids"] = {face: glyphs(face) for face in ("Consolas", "Nirmala UI")}
        assert fonts["Consolas"][0] != 65535 and fonts["Consolas"][1:] == [65535] * 4, fonts
        assert 65535 not in fonts["Nirmala UI"], fonts
        for source in (HERE / "directwrite.tn", HERE / "hostglyph.tn", HERE / "borrowed.tn", HERE.parents[1] / "gui/retained_bidi.tn",
                       HERE.parents[1] / "gui/retained_input.tn"):
            copied = shutil.copyfile(source, out / source.name)
            row = report["runs"][source.stem] = {"source": digest(copied)}
            for mode, flags in (("default", []), ("all", ["--ir-opt=all"])):
                exe = out / f"{source.stem}-{mode}.exe"
                subprocess.run([compiler, "buildexe", copied.name, exe.name, "--target", "x86_64",
                                "--verify", "--repro", *flags], cwd=out, env=env,
                               check=True, timeout=90)
                assert digest(out / "tnrt.dll") == report["runtime"]
                run = subprocess.run([exe], cwd=out, env=env, startupinfo=startup,
                                     capture_output=True, timeout=30)
                row[mode] = dict(sha256=digest(exe), exit=run.returncode)
                if source.stem == "directwrite":
                    assert run.returncode == 42 and not run.stderr, run
                    metrics = measurements(run.stdout)
                    assert row.setdefault("metrics", metrics) == metrics
                else:
                    assert run.returncode == 0 and not run.stdout and not run.stderr, run
        report["passed"] = True
        print("PASS Windows GUI text, fallback pixels, shaping, bidi and retained editing")
    finally:
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
