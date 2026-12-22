# Native glass material

[gui.glass](../../../lib/gui/glass.tn) is a software pass for 64-bit
TezzNative targets. It reads a frozen scene and paints a rounded pane into a
separate XRGB32 surface. The same code runs in the portable TEZX test and on
the host. It uses no OS calls, heap allocations or global clip state.

```tn
import "gui"
import "gui.viewport"
import "gui.glass"

unsafe fn panel(scene:*GuiSurface,bytes:int,frame:*GuiSurface,capacity:int,damage:GuiPixelBox) -> int:
  let box = GuiPixelBox{x:16,y:16,w:320,h:144}
  let material = gui.glass.style(24,false,false,false)
  ret gui.glass.paint(scene,bytes,frame,capacity,box,damage,material)
```

## Compositing order

1. Supply two disjoint surfaces with matching dimensions, 1–8192 pixels
   per axis. Each address must be 4-byte aligned and live for the call.
   Pitch is in bytes and may include padding. The caller guarantees at
   least `pitch*height` accessible bytes per surface and exclusive access
   to the destination. The pass checks the descriptors, capacities and
   address ranges before painting. Invalid inputs return −1.
2. Restore the destination from the scene in the damaged area. Pass an
   in-bounds, positive pane and an in-bounds clip in physical pixels.
   Coordinates use half-open intervals. Success returns zero, including
   empty clips. Fully outside pixels and padding remain untouched. Rounded
   edge coverage blends with the original scene.
3. On a backdrop change, expand its damage by `gui.glass.halo(material)`
   pixels on all sides and clip to the surface. For a move or resize,
   restore and repaint the union of the old and new bounds. A theme
   change requires repainting the whole pane. To layer overlapping panes,
   take a fresh, disjoint snapshot after painting the lower one.
4. Draw labels, controls and focus indicators last. Use
   `gui.glass.ink(material)` in the flat interior. Keep content clear of the
   rounded corners and at least `max(4,material.bend+3)` pixels inside the
   rim. Check contrast separately for custom colors.

## Appearance and limits

`gui.glass.style(radius,dark,reduced_transparency,high_contrast)` takes a
physical radius in pixels. Painting caps rounding at half the shorter side.
The default style chooses a blur radius of 2–7 pixels and inward lens
displacement of 0–6 pixels. Applications can set `blur` to 0–7 and `bend`
to 0–6 independently. Reduced transparency uses solid fill with rounded
antialiasing. High contrast takes precedence, with a black or white body
and a two-pixel opposing outline. Both skip filtering and refraction.
The pass is static and schedules no animation.

The filter clamps samples at the screen edge. It maintains packed channel
sums over strips of 96 pixels with a 15 × 15 maximum kernel. Two arrays of
110 64-bit integers use 1,760 bytes of scratch space independent of surface
dimensions. Lens displacement fades toward the interior. Corner distance
uses sixteenth-pixel coverage.

[material.tn](material.tn) checks a separate scalar convolution oracle,
split versus full repaint, pitched rows, guard words, overlap and capacity
rejection, lens displacement, rounded coverage, both opaque modes, and
body text contrast over extreme backdrops. Use the [T7 runner](../README.md)
with `--case glass_material` for a focused run.
