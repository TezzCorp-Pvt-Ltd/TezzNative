"""Set TEZZ_PREVIEW_SDK to a staged x64 kit to include the native rendering test."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

DEVKIT = Path(__file__).resolve().parents[3] / "tools" / "devkit"
sys.path.insert(0, str(DEVKIT))
import preview


def node(identity, x=1, scope=0, style=0):
    return preview.RECORD.pack(identity, 2, x, 2, 40, 20, 14, style, b"Go", b"A<B",
                               2, scope, 12, 34, 1, 0, 0, 0)


class PreviewTests(unittest.TestCase):
    def test_png_channels_and_rows(self):
        pixels = bytes.fromhex("03 02 01 00 06 05 04 00 09 08 07 00 0c 0b 0a 00")
        image = preview.png(pixels, 2, 2)
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack_from(">II", image, 16), (2, 2))
        self.assertEqual(zlib.decompress(image[41:]), b"\0" + bytes(range(1, 7)) +
                         b"\0" + bytes(range(7, 13)))
        with self.assertRaises(ValueError):
            preview.png(pixels[:-1], 2, 2)

    def test_scope_and_metadata(self):
        raw = (node(1, style=6) + node(2, 40) + node(3, 80) + node(4, scope=12) +
               node(5, style=128))
        report = preview.inspect(raw, 120, 22)
        self.assertEqual(report["overlaps"], [[1, 2]])
        self.assertEqual(report["controls"][0]["flags"], ["focus", "primary"])
        self.assertEqual(report["controls"][0]["key"], 34)
        html = preview.inspector(dict(report, source_sha256="test"), b"", True)
        self.assertIn("A&lt;B", html)
        self.assertNotIn("A<B", html)
        self.assertIn('href="#c5"', html)
        self.assertIn('http-equiv="refresh"', html)

    def test_invalid_records(self):
        for bad in (b"", node(0), node(1)[:-1], node(1) + node(1), node(3, 81),
                    node(3, -1), node(2, style=-1)):
            with self.assertRaises(ValueError):
                preview.inspect(bad, 120, 22)

    def test_watch_preserves_last_good_preview_and_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            src = out / "test.tn"
            src.write_bytes(b"initial")
            frames = []

            def render(sdk, source, width, height, theme, light):
                frames.append(source)
                if source == b"broken":
                    raise ValueError("parse error")
                return dict(preview.inspect(node(1), width, height),
                            source_sha256=source.decode()), source

            def advance(_):
                # A broken edit must never replace the last good capture.
                current = (out / "preview.png").read_bytes()
                if len(frames) == 1:
                    self.assertEqual(current, b"initial")
                    src.write_bytes(b"broken")
                elif len(frames) == 2:
                    self.assertEqual(current, b"initial")
                    src.write_bytes(b"repaired")
                else:
                    self.assertEqual(current, b"repaired")
                    raise KeyboardInterrupt

            with (patch.object(preview, "render", render),
                  patch.object(preview.time, "sleep", advance),
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err,
                  self.assertRaises(KeyboardInterrupt)):
                preview.main([str(src), "--out", tmp, "--watch"])
            self.assertIn("parse error", err.getvalue())
            self.assertEqual(frames, [b"initial", b"broken", b"repaired"])

    @unittest.skipUnless(os.environ.get("TEZZ_PREVIEW_SDK"), "Needs x64 SDK")
    def test_glass_material_preserves_scene(self):
        sdk = Path(os.environ["TEZZ_PREVIEW_SDK"]).resolve()
        component = (sdk / "tools/devkit/scene.tn").read_bytes()
        layouts = []

        def paint(theme, light=52):
            layout, image = preview.render(sdk, component, 392, 360, theme, light)
            self.assertEqual(layout["overlaps"], [])
            self.assertEqual(len(layout["controls"]), 5)
            layouts.append(layout["controls"])
            return hashlib.sha256(image).digest()

        modes = {mode: paint(mode) for mode in ("dark", "bright", "economy", "contrast", "opaque")}
        self.assertEqual(len(set(modes.values())), len(modes))
        self.assertNotEqual(paint("dark", 210), modes["dark"])
        for mode in ("contrast", "opaque"):
            self.assertEqual(paint(mode, 210), modes[mode])
        self.assertTrue(all(layout == layouts[0] for layout in layouts))

    @unittest.skipUnless(os.environ.get("TEZZ_PREVIEW_SDK"), "Needs x64 SDK")
    def test_native_width_failure_and_recovery(self):
        with tempfile.TemporaryDirectory(prefix="preview test ") as tmp:
            out = Path(tmp)
            component = out / "my preview.tn"
            original = (DEVKIT / "preview.tn").read_bytes()
            component.write_bytes(original)
            args = [str(component), "--sdk", os.environ["TEZZ_PREVIEW_SDK"], "--out", tmp]
            self.assertEqual(preview.main(args), 0)
            report = json.loads((out / "layout.json").read_bytes())
            self.assertEqual(report["overlaps"], [])
            self.assertEqual(report["controls"][2]["label"], "Saving 64%")
            self.assertEqual(report["controls"][-1]["x"] + report["controls"][-1]["w"], 372)
            digest = report["png_sha256"]
            self.assertEqual(digest, hashlib.sha256((out / "preview.png").read_bytes()).hexdigest())
            with redirect_stderr(io.StringIO()):
                self.assertEqual(preview.main(args + ["--width", "80"]), 1)
                component.write_bytes(b"fn broken(")
                self.assertEqual(preview.main(args), 1)
            self.assertEqual(digest, hashlib.sha256((out / "preview.png").read_bytes()).hexdigest())
            component.write_bytes(original.replace(b"Saving", b"Writing"))
            self.assertEqual(preview.main(args + ["--width", "273", "--height", "232"]), 0)
            updated = json.loads((out / "layout.json").read_bytes())
            self.assertEqual(updated["controls"][2]["label"], "Writing 64%")
            self.assertNotEqual(digest, updated["png_sha256"])


if __name__ == "__main__":
    unittest.main()
