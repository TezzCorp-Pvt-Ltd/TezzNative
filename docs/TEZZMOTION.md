# TezzMotion and portable glass

The application owns each timeline and cache. The display provider supplies
monotonic time in microseconds, a tile token and, optionally, a readable
application-owned backdrop. These modules work without timers, device calls
or heap allocation.

## Animate on presentation

Start with a zero-initialized `GuiMotion`. Call `target` on a state change.
Sample immediately, including when reduced motion is enabled. Keep requesting
presentation callbacks only while `running` is true.

```tn
import "gui.frames"
import "gui.motion"

static let slide:GuiMotion

unsafe fn select_panel(open:bool,now_us:int,reduced:bool) -> int:
  let x = 0
  if open: x = 160
  ret gui.motion.target(&slide,x,now_us,180000,reduced)

unsafe fn frame(now_us:int,reduced:bool) -> int:
  let changed = gui.motion.tick(&slide,now_us,reduced)
  if changed <= 0: ret changed
  let x = gui.motion.value(&slide)
  // Use x for painting and hit testing in this frame.
  ret 1
```

- `target` returns zero on success. Values fit signed 32-bit integers.
  Durations range from zero through 60,000,000 microseconds. Invalid inputs
  and earlier timestamps return `GUI_FRAME_INVALID` without advancing time.
- The curve uses integer smoothstep. Selecting the opposite endpoint at the
  same duration reverses the phase. The same endpoint does not restart an
  active transition. A different target starts from the value at that instant.
- `tick` returns 1 when the sampled integer changes, 0 otherwise.
  Early samples can round to the same pixel while the timeline is active.
  Reduced motion or a zero duration reaches the destination immediately.
- `gui.motion.damage(old,new)` returns the union of the two half-open paint
  bounds. An empty rectangle represents an absent panel. Inputs allow origins
  from -8192 through 8192 and extents from 0 through 8192. Invalidate the
  result through `gui.tiles.invalidate` and redraw the underlying scene too.

## Paint a panel

Import `gui.frames`, `gui.tiles` and `gui.material`. Keep large objects in
surface storage outside the guest stack. A cache contains a single 64 × 64
ARGB layer (16 KiB of pixels plus its key). Reuse one cache per frequently
repainted tile when memory permits. A single rotating entry is also valid.

```tn
static let panel:GuiGlassCache

unsafe fn draw(s:*GuiTileSurface,token:int,src:*u32,pitch:int,bytes:int,revision:int) -> int:
  let box = GuiDamage{x:8,y:8,w:240,h:48}
  let g = gui.material.style(10,true,false,false,false)
  ret gui.material.paint(s,token,&panel,box,g,src,pitch,bytes,revision)
```

Call `draw` after `gui.tiles.begin`, over a fresh base layer and before
text. Use `gui.material.ink(g)` for the foreground. Submit the tile normally.
Composition observes the active clip. Cache entries hold material colours and
corner coverage, leaving the base intact outside the pane. The material draws
no external shadow.

| Result | Meaning |
| --- | --- |
| 0 | The active clip misses the pane |
| 1 | A new layer was rasterized and composited |
| 2 | A cached layer was composited |
| Negative | Stale token, invalid argument or insufficient capacity |

Pass immutable XRGB8888 pixels for the complete configured surface. Pitch
and capacity are in bytes. The aligned source must be readable for
`pitch * height` bytes and disjoint from the cache and surface. Only the
provider can establish ownership of that memory. Never pass an untrusted
address or an image containing another application's private content.
The cache retains no source pointer. Give every new or changed image a new
positive revision. Changing the generation, pitch, panel placement, tile
or appearance also discards the old match. Call `gui.material.clear` to
scrub derived pixels before transferring storage between owners.

### Appearance and cost

`style(radius,dark,reduced_transparency,high_contrast,low_cost)` preserves
the same layout and rounded silhouette in every mode. Default glass uses
a rolling box filter and a displaced rim. Low cost samples the corresponding
source pixel once with tint and rim lighting. Both use the same optics as the
[existing surface renderer](TEZX_T7_GLASS.md).

High contrast uses an opaque black or white pane and a two-pixel internal
outline. Reduced transparency uses the opaque theme tint. Passing a null
backdrop, zero pitch, zero capacity and revision zero also selects opaque
rendering. None of these paths read backdrop pixels. Choose them when no
approved image is available or the system needs to conserve resources.

For a changing backdrop, `gui.material.damage(pane,changed,g)` expands the
changed source rectangle by the filter halo, then clips it to the pane.
Opaque styles return empty source damage. Use the opaque preference when
computing source damage for a permanently absent backdrop. Geometry and
theme changes still require repainting old and new panel bounds.

The [regression fixture](../TEZZ/tests/regression/libraries/glass_motion.tn)
checks reversal, interruption, clock ordering, cancellation through reduced
motion, clipped repaint, partial tiles, source limits, opaque fallback and
cache invalidation.

## Adapt rendering to the display

Keep one `GuiEffectsProfile` per presentation surface. At initialization and
after display, power, accessibility or permission changes, call
`gui.effects.configure(&profile,refresh_hz,power_save,allow_backdrop,reduced_motion)`.
The display provider supplies a refresh rate from 1 through 1000 Hz and
the current policies. The SDK does not query hardware itself. Unconfigured
profiles select opaque paint and reject animation requests.

1. Set the destination with `gui.effects.target(profile,&slide,x,now_us,180000)`.
   Sample immediately with `gui.effects.sample(profile,&slide,now_us)`, including
   when changing the reduced-motion preference. Use the same presentation
   timestamp for each timeline in a frame. Paint only when the sample changes
   or another cause invalidates the pane.
2. After sampling, request the next callback in
   `gui.effects.delay(profile,&slide)` microseconds. Zero means settled.
   The delay respects the remaining transition time in either direction.
   Power saving uses a whole number of display periods to cap animation
   callbacks at 30 Hz. At 144 Hz that is every fifth presentation. Input
   events and redraw requests remain independent of this cadence.
3. Pass `gui.effects.choose(profile,base_style)` to material painting and
   damage calculation. Always keep the original style for future selections.
   The policy preserves the requested geometry and accessibility preferences.
4. Once per completed frame, report active rendering time, excluding sleep,
   with `gui.effects.observe(&profile,render_us)`. A return value of one
   requests repainting affected glass panes. A zero leaves the tier unchanged.
   Three consecutive overruns lower quality one step from filtered glass to
   tint, then to opaque. Twelve consecutive frames at half budget or less
   restore one step. Power saving starts at tint and never enables filtering.
   With backdrop access disabled the policy stays opaque regardless of timing.

These thresholds are policy defaults for the portable renderer. A provider
must still authorize and bound every image it passes. On permission loss
stop passing images and clear all associated caches immediately, including
those for hidden panes. An opaque paint also clears its own transparent
cache before testing the clip.

### Preserve unaffected glass tiles

When only a known region of the same immutable image changes between
presentations, call `gui.material.advance(&cache,previous,revision,changed)`
for each retained transparent tile. Supply the enclosing rectangle of
**all** changed source pixels, including changes behind another pane.
The function returns one when the cache survives. A zero means the change
may affect the tile, including its filter halo. The next paint with the
new revision then recomputes it. An invalid rectangle or a revision mismatch
returns a negative status. Skip this optimization on source replacement,
incomplete damage information or policy changes. Always use a new positive
revision for a new image.

The [adaptive fixture](../TEZZ/tests/regression/libraries/glass_motion_adaptive.tn)
checks render-budget transitions, power saving, reversal deadlines, reduced
motion, clipped permission loss and the exact boundary of a blur halo.
