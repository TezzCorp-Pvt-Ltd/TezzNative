# TezzGraphics · tiled software surfaces

[gui.tiles](../TEZZ/lib/gui/tiles.tn) is a portable CPU renderer for a single owner. Import `gui.frames` for `GuiDamage` and `GUI_FRAME_*` errors, then `gui.tiles`. All coordinates and dimensions are device pixels. No display, provider, allocation or task starts on import.

## Lifecycle

1. Keep one zero-initialized `GuiTileSurface` per surface. Use static or provider-owned storage outside a guest stack. The fixed storage includes a 16 KiB XRGB scratch tile and a 2 KiB damage map. Do not copy or zero live state.
2. Call `configure(&surface,width,height)` on creation, resize, scale or theme change. Both dimensions must be 1 through 8192. A successful call returns a positive generation, invalidates outstanding work and marks every tile dirty. Rejected dimensions preserve the old generation. A later `close` also retires all tokens. Pass generation and token values only to the issuing surface.
3. After replay, feed the rectangles from `gui.frames.dirty` to `invalidate`. Repeated damage coalesces and the return value counts newly queued tiles. New damage during painting survives submission. `pending` counts scheduled work including the current tile. `next_tile` returns the first queued index, −1 when none remain, or `GUI_FRAME_STALE` for a retired generation. The provider chooses how many tiles to process per event-loop turn.
4. Call `begin` with a queued index and a background color. A positive result is the exclusive submission token. `bounds` yields the exact edge-clipped rectangle. Replay all overlapping content in paint order, including the backdrop. Each `set_clip` replaces the current clip after intersecting it with the tile. Pass the tile bounds to reset the clip. A clipped or fully transparent draw returns zero.
5. Submit once to the backing buffer or a temporary tile buffer. On failure retry with the same token and a valid buffer, or `cancel` to requeue the tile. Pending content is consumed only after successful copying. A provider must keep its own presentation and acknowledgement policy. Desktop composition and display timing are separate.

## Drawing and storage contracts

- Rectangles use half-open extents. Integer `transform` applies a scale of 1 through 8 and a translation. Invalid inputs or unrepresentable results return a typed error. Coordinates are limited to ±2³⁰ and extents to 0 through 2³⁰ before arithmetic.
- `gui.tiles.fill` and `gui.tiles.stroke` blend straight RGB into opaque XRGB with integer alpha from 0 through 255 and per-channel nearest rounding. The simple stroke uses an independent one-pixel segment with inclusive endpoints. Shared endpoints in translucent strokes blend twice. Rasterization retains the global slope across tiles and visits at most 64 samples per segment and tile. For antialiased filled geometry use the path renderer below.
- `gui.tiles.coverage_row` blends a horizontal A8 mask of 1–64 bytes. The origin is in absolute device pixels. A mask byte of 0 leaves the destination unchanged and 255 applies the full supplied opacity. Clipping adjusts the source offset. The caller must keep those bytes readable and separate from the destination until the call returns.
- Optional `GuiTileCache` objects each store one complete 16 KiB maximum tile plus metadata. Keep a cache dedicated to one surface. `save_layer` stores the entire current tile. `restore_layer` requires the matching generation, tile origin and positive content revision and restores only the current clip. Advance the revision on content changes. When storage is scarce, skip caching and replay the layer.
- `submit` accepts an exclusive, aligned `*u32` and pitch and capacity in **bytes**. Supply the true writable extent and ensure no alias with rendering state. Raw pointer validity is the provider's responsibility. Pitch must be a multiple of four covering each row, at most 2147483647 bytes. Capacity must cover the entire pitch times height. With `tile_only=true` use the tile dimensions and origin zero. Otherwise use the full target dimensions. Pixels are 0x00RRGGBB. Row padding is untouched. The renderer retains no destination pointer.

## Antialiased vector fills

[gui.vectorpath](../TEZZ/lib/gui/vectorpath.tn) builds reusable outlines in caller-owned storage. A point or matrix field stores signed units of 1/256. For example, x = 384 represents 1.5 pixels. The mapping is

~~~
x' = (a*x + c*y) / 256 + tx
y' = (b*x + d*y) / 256 + ty
~~~

`identity()` sets a and d to 256. Set b to 256, c to −256 and both diagonal fields to zero for a clockwise quarter turn in downward-positive screen coordinates. Translation, reflection, shear and fractional scaling use the same six fields. `compose(outer,inner)` applies the inner transform first. `map_point`, `compose` and `inverse` return typed results. Components are rounded to nearest with ties away from zero. Quantization can make an inverse approximate. Singular or unrepresentable inverses return an error.

Coordinates and translation fields accept ±32768 pixels. Each linear coefficient accepts ±256 in real units. Both input and mapped coordinates are checked. A path stores at most 256 nonhorizontal edges. Place this reusable storage outside a small guest stack. Use one owner for building and drawing.

~~~tn
import "gui.frames"
import "gui.tiles"
import "gui.vectorpath"

static let badge:GuiVectorPath

unsafe fn build_badge() -> int:
  let m = GuiAffine{a:256,d:256,tx:64*256,ty:8*256}
  if gui.vectorpath.start(&badge,m) != 0: ret 1
  if gui.vectorpath.move_to(&badge,GuiPathPoint{x:-8*256}) != 0: ret 2
  let tip = GuiPathPoint{x:8*256}
  if gui.vectorpath.quad_to(&badge,GuiPathPoint{y:-12*256},tip) != 0: ret 3
  if gui.vectorpath.line_to(&badge,GuiPathPoint{y:8*256}) != 0: ret 4
  ret gui.vectorpath.close_path(&badge)
~~~

After a successful build, call `gui.vectorpath.fill(&surface,token,&badge,0x3288ff,255)` once per intersecting tile. It returns the number of pixels with nonzero effective opacity, or a negative error. A closed path may have multiple contours. The even-odd rule cuts holes regardless of winding. Open contours reject fill. An invalid or over-budget command leaves the earlier geometry intact. Restart with `start` to abandon a failed build.

`quad_to` takes a control and endpoint. `cubic_to` takes two controls and an endpoint. Subdivision uses the device-space second differences to select a power-of-two segment count with at most 1/8 pixel per-axis interpolation and rounding error. The renderer reserves room for all subdivisions before adding a curve. Oversized curves return `GUI_FRAME_LIMIT`. Horizontal edges need no scan crossings. Each scanline uses four vertical and four horizontal sample positions per pixel. Exact rational edge crossings select the first covered sample in each row. Coverage is then composited once per pixel. Samples are anchored to the full image across tile boundaries. Antialiased strokes currently require a filled outline.

## Checks

The [lifecycle](../TEZZ/tests/regression/libraries/graphics_tiles.tn) and [path](../TEZZ/tests/regression/libraries/graphics_tiles_path.tn) cases cover stale tokens, admission, invalid bounds, destination pressure, retries, re-invalidation, clipped alpha, seams, cached layers and final partial tiles. [Affine](../TEZZ/tests/regression/libraries/graphics_tiles_affine.tn) checks transform ordering, mapped geometry, inverse errors and capacity. [Vector](../TEZZ/tests/regression/libraries/graphics_tiles_vector.tn) checks fractional coverage, holes, translated curves spanning a seam and mask clipping. All four run in the TEZX guest with a small destination. The [host fixture](../TEZZ/tests/gui_t7/tiles_host/full_frame.tn) renders complete 1366×768, 1920×1080 and 3840×2160 frames and checks every pixel and both buffer guards. Its large backing buffer is for hosted builds.

~~~powershell
python -B TEZZ/tests/run.py --compiler $env:TEZZC --sdk-root TEZZ --backend all --filter /libraries/graphics_tiles --out build/l6-regression
& $env:TEZZC buildexe TEZZ/tests/gui_t7/tiles_host/full_frame.tn build/l6-full.exe --target x86_64 --verify --repro --ir-opt=all
if ($LASTEXITCODE) { throw "Compilation failed" }
& ./build/l6-full.exe
if ($LASTEXITCODE) { throw "Full-frame pixel check failed" }
~~~

The [isolated tile example](../TEZZ/examples/dx/isolated_tile.tn) keeps the surface, destination and preferences on the owner. An isolated worker receives integers and returns a layout by value. The example resizes before applying the first result and checks that the earlier generation is rejected. Use the [T4 setup](TEZX_T4_CONCURRENCY.md) to run both paths.

~~~powershell
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest $env:TEZZ_SDK_VM --guest-task isolated_tile --out build/l6-tile-guest
python -B TEZZ/tests/concurrency_t4/hosted/check.py --tezzc $env:TEZZC --case isolated_tile --pin-cpus --out build/l6-tile-host
~~~
