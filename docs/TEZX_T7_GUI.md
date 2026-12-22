# T7 Portable GUI and rendering

The [pre-T8 extension](TEZX_T7_GLASS.md) adds liquid glass and a native HD
font provider. Its expanded totals supersede the initial suite counts below.

**Verified offline on 21 December 2026** for the bounded profile in the
[language plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t7-portable-gui-and-rendering).
The six modules below are opt-in TezzNative library additions. The compiler,
guest image, kernel, installed apps and Build 100 release decision are unchanged.
The [reproduction guide](../TEZZ/tests/gui_t7/README.md) includes all three
T7 runners and the standard library inventory check.

## What applications can use

| Module | Behavior and owner |
| --- | --- |
| [gui.session](../TEZZ/lib/gui/session.tn) | One UI owner manages up to four windows and 24 controls in total. Stable window IDs protect against reuse. Resize, focus traversal, hit testing, pointer capture, modal dialogs, one-level menus and drag tokens share one event model. |
| [gui.controls](../TEZZ/lib/gui/controls.tn) | Lists, tables and trees expose visible rows, named cells, selection and keyboard actions. A virtual source supplies a million rows in the test. Tables support 64 columns and trees support 64 nodes. |
| [gui.typography](../TEZZ/lib/gui/typography.tn) | A single-line editor owns up to 512 bytes of UTF-8 and four prior edits. It supports composition, clipboard callbacks, undo, redo, grapheme selections, bidirectional spans and shaped hit testing. |
| [gui.viewport](../TEZZ/lib/gui/viewport.tn) | Convert shared logical edges to snapped pixel bounds at 96–384 DPI. Partition columns in either direction and calculate sRGB contrast in thousandths. |
| [gui.frames](../TEZZ/lib/gui/frames.tn) | Each surface owns a versioned display list, staging storage, decoded text cache, dirty regions, bounded transitions and presentation statistics. |
| [gui.offscreen](../TEZZ/lib/gui/offscreen.tn) | Hosted reference painter for a caller-owned, aligned 32-bit surface. It checks dimensions, pitch and byte capacity, clips to damage and item bounds, and restores the previous clip. |

[Session semantics](../TEZZ/tests/gui_t7/session/README.md) expose roles, names,
bounds, states, focus and invocation. A drag delivers an application-owned
token once. The application handles the data. A host still needs to connect
platform input methods, the clipboard, assistive technology and window events.
The [editor contract](../TEZZ/tests/gui_t7/typography/README.md) explains
the lifetime of borrowed strings and the shaping callback.

## Older providers and larger frames

Query the common version, supported kinds and item limit before staging a view.
The [frame contract](../TEZZ/tests/gui_t7/frames/README.md) distinguishes
these two profiles.

| Version | Items | Controls | Text |
| --- | ---: | --- | --- |
| V1 | 1–32 | Label, button | Printable ASCII |
| V2 | 1–128 | V1 plus field, progress, checkbox and list | Single-line UTF-8 |

Each caption and accessible name has 63 bytes plus a terminator. Applications
must choose a display range for a longer editor value without splitting a
grapheme. Frame capacity is independent of the number of interactive controls
in a session. V2 records stay inside the process. The existing
[TEZZOS provider](../TEZZ-OS/kernel/tezx_gui.h) accepts its own V1 encoding
and rejects unknown kinds with −1 and oversized frames with −5. The portable
API distinguishes unsupported features from capacity errors. Keep the previous
complete frame on failure. Offer a smaller view preserving all actions or an
explicit unsupported message. Never truncate controls or expose half a frame.

1. Give each surface its own zeroed storage outside the guest stack. Use
   increasing serials even after reopen. Stage the exact count with `begin`
   and `item`. Cancel incomplete work or submit the whole transaction.
2. Respect the pacing interval and single pending presentation. Retry a paced
   submission after the interval. Match feedback to the serial with `present`
   or `discard`. A stale callback cannot acknowledge a newer view.
3. Use a full repaint for a new or lost backing buffer. With an intact buffer,
   repaint intersecting items in order for each dirty rectangle. Damage falls
   back to full coverage when the eight-region budget is exceeded. Invalidate
   the cache on resize, density or theme changes.
4. Limit transitions to eight IDs per surface. Reduced motion finishes
   transitions on the next tick. Stop waking the renderer when none remain.

## Verification

| Suite | Result |
| --- | --- |
| Portable | 13 programs and 416 differential checks passed across 130 Windows x64 runs, 130 Linux x64 runs and 156 TEZX probes. |
| Unchanged SDK guest | 26 executions passed under QEMU, one default and one combined build per program. |
| Hosted panel | Four configurations in two compiler modes passed eight comparisons of partial, full and reference pixels. All 16 initial and edited accessibility trees matched independent expectations. |
| Hosted text | Six runs passed across DirectWrite, retained bidirectional editing and retained input in both modes. |
| UI and background work | Two runs passed. Each covered cancellation and completion. Twelve existing hosted GUI regressions also passed across the two modes. |
| SDK inventory | 344 isolated imports, 338 successful builds and six expected diagnostics. All 13 reachable-call probes matched. |
| T6 regression | 15 portable programs, 456 differential checks and 26 guest executions passed. |

The [input sequence](../TEZZ/tests/gui_t7/scenario.tn) moves focus past labels,
edits a name with Devanagari composition, selects a grapheme, performs undo
and redo, clicks a checkbox and invokes Save. A separate Python calculation
checks traversal, bounds, roles, labels and state. The four linked PNGs below
are new, visually reviewed engineering baselines for the test panel. Product
design approval and a physical display check remain separate.

The bitmap painter keeps the RGB references deterministic. Windows text tests
use DirectWrite separately. GDI confirmed that Consolas lacks the selected
Devanagari glyphs. Fallback matched 161 Nirmala UI ink pixels at 18 px and
554 at 36 px. The conjunct measured 13 and 26 px respectively. Inserting a
zero-width non-joiner changed those advances to 27 and 53 px. Font availability
and shaping on TEZZOS still require native qualification.

The [worker regression](../TEZZ/tests/gui_t7/host/worker.tn) stalls an in-memory
T6 HTTP download at two of four bytes. The UI continues processing ten
checkbox toggles. Closing the window aborts the scoped write and suppresses
delivery. Resuming instead publishes the exact four bytes and delivers once.
Both paths release worker storage once.

## Measurements

One Windows x64 replay sample per compiler mode. Times below are elapsed
milliseconds for the default build. The desktop runs first. Input ends at
the call to submit. The second interval includes submission and painting
until the offscreen buffer is ready. Physical display latency, refresh rate
and GPU completion were outside this test.

| Reference and DPI | First input to submit | First submit to buffer | Edit input to submit | Edit submit to buffer | Edited pixels / total |
| --- | ---: | ---: | ---: | ---: | ---: |
| [1366 × 768 at 96](../TEZZ/tests/gui_t7/host/reference/desktop.png) | 1.6392 | 2.1764 | 0.8395 | 0.4518 | 48,736 / 1,049,088 |
| [480 × 360 at 96](../TEZZ/tests/gui_t7/host/reference/compact.png) | 0.0737 | 0.4645 | 0.0836 | 0.1536 | 42,072 / 172,800 |
| [1366 × 768 at 144](../TEZZ/tests/gui_t7/host/reference/scaled.png) | 0.0630 | 1.9756 | 0.1009 | 0.2720 | 109,656 / 1,049,088 |
| [801 × 601 at 120](../TEZZ/tests/gui_t7/host/reference/fractional.png) | 0.0713 | 1.0315 | 0.0904 | 0.2081 | 76,150 / 481,401 |

Five of six items reused decoded text on each edit. The x64 surface state,
session and editor occupied 91,176 bytes combined. A tightly packed
1366 × 768 pixel buffer adds 4,196,352 bytes.

| Whole replay process | CPU time | Peak working set |
| --- | ---: | ---: |
| Default | 140.625 ms | 24,043,520 bytes |
| `--ir-opt=all` | 109.375 ms | 24,088,576 bytes |

Windows process counters include startup, test work and image output. The
sample is too small for conclusions about optimizer speed. The hosted runner
records individual timings, capacities, snapshots and image digests in its
report. The portable runner records compiler, runtime, ISO and module hashes
alongside each build result.

## T8 handoff

Reuse the surface lifetime, dimensions, stride, capacity, damage and feedback
rules for media and graphics fixtures. Keep decoding on a worker, use bounded
queues and exercise cancellation, dropped frames, stale feedback and device
loss. Compare software output to independent references. Require separate
evidence for GPU blits, 3D and video acceleration.

Existing clients can keep their original imports and V1 path. To withdraw
these additions, restore the GUI package index, modules, clip helpers and
lock pin together. No SSD migration or reinstall is involved. Live TEZZOS
adapters remain under T11 and the desktop rollout stays under B4–B5 after
physical B3 qualification.
