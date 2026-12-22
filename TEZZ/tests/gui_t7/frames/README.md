# Retained frames

The [portable display list](../../../lib/gui/frames.tn) has a single owner per
surface. Give each surface separate, zero-initialized storage outside the guest
stack. The test caps its size at 84 KiB, excluding pixel storage. The caller
supplies a monotonic microsecond clock and keeps input strings readable through
their NUL terminator during each call.

## Compatibility

Select a mutually supported version before `open`. Query `limit` and `supports`
before building an application view.

| Profile | Items per frame | Kinds | Text and accessible names |
| --- | ---: | --- | --- |
| V1 | 1–32 | Label, button | Printable ASCII |
| V2 | 1–128 | V1 plus field, progress, check and list | Single-line UTF-8 |

Both profiles require unique IDs from 1 through 255, boxes inside the surface,
12–32 px fonts, an 8-bit style and a nonempty accessible name. Each string
fits in 63 bytes plus NUL. Style flag `0x02` marks focus on at most one item.
Flag `0x40` is reserved
for a nonoverlapping **Paste** button. Surface dimensions range from 1 to
8192 px on each axis.

The portable API returns `GUI_FRAME_UNSUPPORTED` for unknown versions and
unsupported kinds and `GUI_FRAME_LIMIT` for invalid counts. Keep the previous
frame visible. A client may explicitly rebuild a smaller complete view with
equivalent actions or show an unsupported message. Never truncate a frame,
split it across visible submissions or silently change control semantics.

V1 models [Build 100](../../../../TEZZ-OS/kernel/tezx_gui.h) constraints.
The existing OS provider rejects oversized submissions with −5 and unknown
kinds with −1. Its [private SDK](../../../../TEZZ-OS/sdk/v1/os/gui.tn) uses
160-byte rows. These portable records stay in the caller's address space.
V2 requires a future OS adapter before live deployment.

## Transaction and feedback

1. Call `begin` with a strictly increasing positive serial, exact item count and
   input timestamp. Keep increasing serials after resize and close/reopen.
2. Append `item` in zero-based order. Each call copies text. The first item
   error invalidates the entire transaction. A stale serial has no effect.
3. Call `submit` to atomically replace the readable list or `cancel` to abandon
   it. Invalid or incomplete submissions discard staging. A pacing response of
   `GUI_FRAME_AGAIN` preserves staging for retry after the configured interval.
4. For each `dirty` region clear the clip and replay intersecting `read` items
   in paint order. Up to eight disjoint damage clips cover old and new bounds.
   More clips trigger full repaint. A name-only change causes zero damage.
   `read_run` caches decoded Unicode scalars by slot, text and font. Font
   shaping belongs to the text provider.
5. Resolve the single outstanding frame with `present` or `discard`. Discard
   forces a full repaint on the next submission. `stats` measures input to
   submission separately from submission to presentation. The latter remains
   −1 until successful feedback. These tests use synthetic timestamps.

Use `resize` for size, DPI or theme changes to invalidate the cache. Each
surface has eight animation slots. `animate` replaces an existing ID in place,
and `tick` emits completed values once. Enabling `reduced_motion` completes
queued and new transitions on the next tick. Stop scheduling ticks when
`animations` returns zero.

## Checks

* `transactions.tn` covers version boundaries, validation, retained copies
  and recovery after rejected frames.
* `damage.tn` compares dirty-rectangle output with an independent full-scene
  pixel oracle including occlusion, restacking, removal and clip overflow.
* `pacing.tn` checks independent surfaces, timestamps, dropped frames, stale
  feedback after reuse, animation limits and reduced motion.
