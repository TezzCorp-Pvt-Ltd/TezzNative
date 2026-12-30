# Native UI face

[gui.face](../../../lib/gui/face.tn) draws directly into a caller-owned XRGB32
surface. The portable TEZX path reads a compiled coverage atlas and needs
neither an installed font nor a host text API. Import it only where required.
The [generated module](../../../lib/gui/facedata.tn) is about 0.76 MB of
source. Rasterization uses a fixed 4 KiB glyph scratch buffer on the stack.

## Text and coordinates

- Supply a NUL-terminated UTF-8 line of at most 4,096 bytes. Keep it
  readable, unchanged and separate from the destination while drawing.
  Invalid UTF-8, control characters and line separators fail before painting.
- Pick a physical size from 10 through 64 px and a weight from 100 through
  900. Weights below 600 select regular. Heavier weights select bold.
  Native hinted sizes are 10, 12, 13, 14, 15, 16, 18, 20, 22, 24, 28,
  32, 36, 40 and 48 px. Other sizes use bilinear sampling of the nearest
  strike. The renderer composites 55 levels of grayscale coverage.
- `width(text,px,weight)` returns the advance. `metrics(text,px,weight)`
  also returns the baseline and half-open ink bounds relative to the line
  origin. A negative advance indicates failure. The advance includes spaces
  and the ASCII pair kerning. For optical centering, use the ink bounds.
  Descenders and accents may extend beyond the nominal line height.
- `draw(dst,capacity,clip,x,y,text,ink,px,weight)` positions the line top
  at `(x,y)` and returns zero on success or −1 on failure. Supply a byte
  capacity covering every row including padding, a four-byte aligned
  pointer and pitch, and an absolute `GuiPixelBox` inside the target.
  Origins may be offscreen. Use an opaque RGB ink value.
- `edges` forwards geometry to the T7 editor. Provide strictly increasing
  UTF-8 byte offsets at scalar boundaries and room for two signed 32-bit
  coordinates per offset. Ignore the output after an error. See
  [the test adapter](coverage.tn) for use with `gui.typography.shape`.

## Coverage and fallback

Both weights include 224 characters covering printable ASCII, Latin-1,
selected additional Latin letters, punctuation, arrows, symbols and U+FFFD.
The [generator](generate.py) lists each selection. `missing(text)` counts
unsupported Unicode scalars and returns −1 on malformed input. Drawing
substitutes U+FFFD once per unsupported scalar. Prefer a shaping provider
for complete runs with missing characters, bidirectional scripts or combining
sequences. The atlas handles left-to-right text with precomposed accents.
For Windows platform shaping see the [T7 hosted tests](../text_host/check.py).

## Reproduce

The checked-in atlas uses Pillow 12.3.0 and the two pinned DejaVu Sans
2.37 files. The generator checks the SHA-256 of each input. Keep
[the font notice](LICENSE.txt) with redistributed font data. The notice
is also present in the generated source. No Python code runs on TEZZOS.

Run these optional commands from the project root. Set `$fonts` to a
directory containing `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf`.

```powershell
$tests = "TEZZ/tests/gui_t7/face"
python -B "$tests/generate.py" $fonts --check
python -B "$tests/oracle.py" $fonts
```

The first command compares the entire generated source. The second
independently reconstructs all 6,720 packed glyph masks and compares them
with the original FreeType coverage quantized to 55 levels. It also checks
the five expected raster sums in [coverage.tn](coverage.tn). The
[portable matrix](../README.md) runs those sums on each target along with
clipping, padded pitch, partial redraw, metrics, kerning, fallback and
invalid input checks.

For an intentional atlas rebuild, omit `--check`, inspect the changes,
update the GUI package and lock checksums together and repeat the checks.

## Portable Devanagari

The independent [Devanagari generator](devanagari.py) uses Pillow 12.3.0 and
uharfbuzz 0.57.0 (HarfBuzz 15.0.0) during the offline build. Pass a folder
containing the pinned `NotoSansDevanagari-Regular.ttf` and
`NotoSansDevanagari-Bold.ttf` from the Linux fonts-noto-core package.
The generator rejects other font digests. Preserve the [font notice](OFL-Devanagari.txt).

```powershell
python -B TEZZ/tests/gui_t7/face/devanagari.py $noto --check
```

The output contains positions in 1/2048 em units and a 24 px atlas per
weight. Glyphs without public codepoints get temporary private mappings
only during rasterization. Six base-128 digits plus a leading sentinel
preserve exact sequence identity, including a possible U+0900.
