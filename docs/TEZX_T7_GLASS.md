# Liquid glass and high-definition fonts

**T7 extension, verified on 21 December 2026.** Six opt-in TezzNative library
modules implement the material, controls, interaction and text paths in
software. The portable tests run on the unchanged TEZX SDK guest. The
interactive [Appearance example](../TEZZ/examples/dx/liquid_glass.tn)
runs on the Windows development host. Its settings only affect that window.

[Light at 125%](../TEZZ/tests/gui_t7/liquid_host/reference/light.png) ·
[Dark at 150%](../TEZZ/tests/gui_t7/liquid_host/reference/dark.png) ·
[Reduced transparency](../TEZZ/tests/gui_t7/liquid_host/reference/compact.png) ·
[High contrast at 200%](../TEZZ/tests/gui_t7/liquid_host/reference/contrast.png)

## Use in a TezzNative application

See the [shared example scene](../TEZZ/examples/dx/lib/liquid/appearance.tn)
for the complete layout, event and paint sequence.

1. Keep one `GuiGlassUX` per session window and set its preferences before
   drawing. Feed pointer motion, press, release, cancellation and keyboard
   events through [gui.glassux](../TEZZ/tests/gui_t7/glassux/README.md).
   The session remains the authority for hit testing, focus, accessibility
   and actions. Use a monotonic microsecond clock. Tick through the last
   transition and wait for input when settled. A switch changes its semantic
   value immediately and slides over 120 ms. Reduced motion and high contrast
   finish transitions immediately.
2. Use `gui.liquid.theme` for a material and the embedded font. Keep a frozen
   XRGB32 backdrop and a separate cache. Copy the backdrop with `restore`
   and use [gui.glass.paint](../TEZZ/tests/gui_t7/glass/README.md) for the
   panel. It applies a sliding box filter, edge displacement, rounded coverage,
   tint and highlights. Reduced transparency uses a solid fill. High contrast
   also adds a contrasting outline.
3. Cache the panel before drawing controls. For pointer feedback restore
   only the damaged region and repaint overlapping controls in order. When
   the backdrop changes, expand its damage by `gui.glass.halo`. Rebuild
   the material for size, theme or transparency changes. All pitched buffers
   must be aligned, disjoint and large enough for their declared dimensions.
4. Call [gui.liquid.control](../TEZZ/lib/gui/liquid.tn) with a session ID,
   control key, damage clip and type style. It supports labels, buttons,
   switches, edit field display and menu actions. A null text argument uses
   the node name. The editor owns the value and selection. A return of
   `GUI_FULL` means the application must reflow or supply a shorter visible
   text range. `GUI_STALE` means the node is unavailable or preferences
   changed after constructing the theme.

Use the [HD provider](../TEZZ/lib/gui/hd.tn) to adopt the typeface independently.
The window copies the function table. Binding or removing it invalidates
retained layout and paint. The [borrowed-window test](../TEZZ/tests/gui_t7/text_host/borrowed.tn)
checks restoration of the original pixels after removal.

```tn
let font = gui.hd.provider()
if tzgui.app.app_set_surface_font(&window,&font) != 0: ret 1
```

`gui.hd.style` resolves caption, body, action, heading and title sizes from
DPI and a 75–200% user text scale. A zero size requests another layout or
a provider supporting a larger range. Reserve enough room for the measured
ink, including accent and descender overhang.

## Font coverage

[gui.face](../TEZZ/tests/gui_t7/face/README.md) uses DejaVu Sans regular
and bold with fractional advances, ASCII pair kerning and grayscale
antialiasing. The [embedded atlas](../TEZZ/lib/gui/facedata.tn) covers 224
characters at 15 hinted sizes. Intermediate sizes use bilinear sampling
within the 10–64 px range. Glyph decoding uses a fixed 4 KiB scratch buffer.
The default portable controls test image measured 1,032,312 bytes as TEZX,
including the test itself. Only import the atlas in programs that need it.
Include the [font license](../TEZZ/tests/gui_t7/face/LICENSE.txt) with
redistributed data.

The embedded face covers precomposed Latin and selected symbols. It substitutes
a replacement glyph for an unsupported scalar. Where a system shaper exists,
use `gui.hd.with_fallback` with a complete, immutable `GuiSurfaceFont` table.
Keep that table and context alive. All measurement, caret and paint operations
for a run with missing characters go to the alternate provider together.
The Windows test checks Hebrew and Devanagari with DirectWrite. A TEZZOS
complex-script provider still needs integration.

## Measurements and acceptance

The [reproduction guide](../TEZZ/tests/gui_t7/README.md) covers the build
inputs and command lines. The updated portable suite passed 544 checks for
17 programs and 34 QEMU guest executions. The font oracle matched all
6,720 glyph masks. Both Windows compiler modes passed all four glass
reference images, full versus cached paint, the live window resize and
keyboard test, and four text programs. The earlier T7 panel and worker
regressions also passed.

| Hosted example | First paint | Cached paint |
| --- | ---: | ---: |
| 900 × 600, 120 DPI, light | 18.98 ms | 1.89 ms |
| 1366 × 768, 144 DPI, dark | 22.36 ms | 3.35 ms |
| 360 × 360, 96 DPI, reduced transparency | 3.61 ms | 1.38 ms |
| 1040 × 900, 192 DPI, high contrast | 23.34 ms | 10.65 ms |

These are individual default-build Windows samples. The first paint includes
glass construction and a full copy. The cached sample restores the panel
and draws its controls. Wallpaper generation, window presentation and physical
display latency are excluded. The example uses two additional full-size
pixel buffers, 8,392,704 bytes in total at 1366 × 768. Measure the target
hardware before selecting a desktop default.

The live TEZZOS compositor still exposes its existing V1 operations.
Applications need a writable rendering surface and an authorized backdrop
from the compositor to use the full effect. Use opaque rendering when a
backdrop is unavailable. Never read another application's private surface.
The kernel, installed desktop, signed updates and SSD layout remain unchanged.
Carry these checks into T8 and retain the [original T7 handoff](TEZX_T7_GUI.md#t8-handoff).
