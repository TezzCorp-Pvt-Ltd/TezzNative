# T8 graphics and buffer ownership

The [graphics module](../../../lib/media/graphics.tn) works with the
T7 `GuiSurface` and `GuiPixelBox` types. Dimensions range from 1 to 8192
pixels per side. Supply a four-byte aligned buffer with a byte pitch
divisible by four and enough space for every full row. The functions use
half-open rectangles. The caller keeps the descriptors and backing memory
alive and exclusively owns each writable range. A return of zero means the
software operation finished, including empty or fully clipped work.

| Operation | Input | Result and limits |
| --- | --- | --- |
| `blit` | In-bounds source rectangle and destination origin | Exact 32-bit copy, including safe scrolling within a view. Overlapping views with different layouts fail. |
| `cursor` | Separate straight-alpha ARGB32 sprite up to 256 × 256 | Integer source-over on XRGB32 with clipping and nearest rounding. Keep a clean backdrop to restore the old location. |
| `triangle` | Three screen-space vertices and separate 32-bit depth plane initially set to 65536 | Either winding, pixel centers, top-left edges, flat RGB. Coordinates span −8192 through 16384. Interpolated depth 0–65535, closest wins and ties keep the first sample. |
| `media.video.decode420_rows` | Entire progressive I420 image plus row range | Writes only the requested XRGB rows. A worker can yield between calls. See [video](../video/README.md). |

## Provider sequence

[The queue](../../../lib/media/fences.tn) has one owner. Initialize a
`MediaQueue{}` once and preserve it across close and reopen. Use a monotonic
microsecond clock and positive IDs representing entire, disjoint resources.

1. Open with separate available and qualified masks. Copy, cursor, 3D and
   video have independent bits. A missing bit selects software. Reserve one
   resource and one operation with a deadline 1–10,000,000 μs from now.
   Four reservations may be outstanding. A second lease on a busy resource
   fails. Use the returned serial to look up the selected path.
2. If the provider declines before accepting any work, call `declined`.
   This preserves the deadline and disables that operation for future
   requests. Execute the software operation with the same lease. After
   acceptance, wait for real completion and memory handback before calling
   `finish`. Return the resource to its owner only on a positive result.
   Report presentation separately via `gui.frames`.
3. Call `poll` even when no completion arrives. A deadline reached by any
   work item quarantines the entire queue. On timeout or explicit device
   loss, call `lose`, stop submissions and retain the returned serial.
   Quiesce the provider and recover every [DMA mapping](../system/README.md#using-coredma)
   before calling `reset_after_drain` with that serial. The queue checks the
   serial. Only the provider can establish that all writes have stopped.
   If quiescence fails, keep the resources quarantined.
4. Reset drops pending items, preserves serials and clock and selects
   software for subsequent work. Close an empty, healthy queue and reopen
   with fresh qualification before attempting hardware again.

[Surface tests](surface.tn) cover stride guards, clipping, shared edges,
aliases, short buffers and exhaustion of a one-plane arena. The latter
preserves the scene by falling back to a copy when depth storage is
unavailable. [Queue tests](queue.tn) cover saturation, out-of-order and
duplicate completion, clock regression, deadline overflow, loss and reset.

[Playback](playback.tn) combines T4 cooperative work, the T7 frame contract,
audio, video, fences and DMA. It simulates a device timeout, refused
quiescence and recovery. It then changes audio route, rejects the previous
epoch, cancels a partial conversion, processes input between worker turns
and presents a complete replacement frame. The clock and device are simulated.

## Readback evidence

The [host check](../graphics_host/check.py) builds a [TezzNative replay](../graphics_host/software.tn)
in two compiler modes. It compares the disabled and declined paths to each
other and to a Python integer and pixel-center reference. Tolerance is zero
across all 12,288 words per operation, including untouched pixels.

The independent [D3D11 fixture](../graphics_host/d3d.cpp) requires a Windows
hardware device at feature level 11 or higher. It uses a texture copy, a
compute cursor blend, depth-tested vertex and pixel shaders, and a compute
color conversion. Each path has a three-second event query limit and a
nonblocking staging read. The runner imposes a process timeout too.
A missing device reports unavailable unless `--require-gpu` makes it fatal.
Use `--software-only` to skip the hardware fixture entirely.

See the [phase measurements](../../../../docs/TEZX_T8_MEDIA.md#graphics-costs)
for timing boundaries. The device fixture establishes parity on one host.
It does not expose a TEZX device API, hardware cursor plane, compressed video
codec or physical presentation timestamp.
