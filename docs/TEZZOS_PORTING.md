# TezzNative to TEZZOS integration checklist

30 December 2026 · r14 L14 private developer preview · OS integration pending

Use this checklist when work moves from the language to the operating system. Keep the SDK and the OS on separate release tracks. A native Windows result proves a host implementation. A successful test in the SDK guest proves that test on the disposable TEZX target. Neither establishes that the desktop, compositing service or driver on the Dell implements the feature.

The source tree contains the full evidence in docs/L0_L14_READINESS.md, docs/L14_R14.md and the earlier revision reports. In the extracted kit look under lib/gui and examples. In the language checkout those sources live in TEZZ/lib/gui, TEZZ/examples/dx and TEZZ/tests/regression/libraries. The independent OS handoff is in TEZZ-OS/docs/TEZZNATIVE_HANDOFF.md.

## r14 integration notes

- Audit indirect calls, raw pointers and native imports even when the compiler accepts the program. Direct and nested borrowed returns and direct task transfers have additional checks. Keep positive and negative cross-package cases.
- Service 3 must provide a monotonic nanosecond count. Service 9 sleeps in milliseconds. Check early wakes, timeouts near tick boundaries, collection and reuse of typed frames. The sleep-only link profile needs no task pool. Full tasks still reserve fixed stacks.
- Follow the example of background device initialization in gallery_window.tn using a TEZZOS graphics broker. A Windows worker is a reference for lifetime and teardown only. Measure both first usable pixels and the first subsequent accelerated frame. For large windows, schedule initialization during earlier idle time and compare full CPU cost with synchronous startup before choosing a policy.
- Port dialog scope, edit privacy and focus changes into a native accessibility tree. Test with spoken output. Bengali and Devanagari glyph recipes have bounded coverage. Supply a font service for unhandled clusters and validate caret movement across scripts.

## Bring-up order

| Phase | Reuse in TEZZOS | Still required before accepting the OS integration |
|---|---|---|
| L0 | Verified compiler modes and matched workload fixtures | Pin both repositories and exact SDK inventory. Capture OS build, CPU, refresh rate, scale, power state, memory and cold versus warm samples. |
| L1 | Generic constraints, defaults and diagnostics | Compile cross-package services and callbacks. Retest ambiguous and inferred receivers in every supported compiler mode. |
| L2 | Scoped borrow checks and cleanup diagnostics | Audit foreign calls, raw pointers, deferred callbacks and allocator ownership. Fail each allocation in turn and measure the return to idle memory. |
| L3 | UI ownership and task_snapshot.tn | Map tasks to the scheduler. Verify cancellation, late completions, owner exit and parallel workers on real cores. A cooperative guest cannot establish CPU concurrency. |
| L4 | TEZX x86-64 lowering and vector fallback | Check emitted code size and scalar equivalence. Profile application startup, copies, callbacks and frame cost on the actual CPU. |
| L5 | file_session.tn, editor_session.tn and media_session.tn | Replace sample providers with permission-checked file, streaming, clipboard and media services. Test short writes, denial, unplug, disk full, sync, cold boot and two writers. |
| L6 | gui.tiles, gui.vectorpath, gui.frames | Supply a bounded per-window surface and a compositor acknowledgement. Invalidate old and new bounds, clip, test partial tiles and recover from dropped frames. |
| L7 | gui.typography, gui.multiscript, gui.glyphs | Provide native font lookup, shaping, fallback and IME events. Test bidi selection, Indic conjuncts, CJK, emoji and scale changes with installed fonts. DirectWrite stays on Windows. |
| L8 | gui.kit, gui.choices and gui.exchange | Bind focus, pointer capture, shortcuts and clipboard access to one window generation. Revoke capture on blur, close or recycle. |
| L9 | Observable state and copied captions | Test multiple stores, rollback, dynamic teardown and long localized strings against actual limits. Keep mutable state on its owner thread. |
| L10 | Declarative layout, keyed rows and navigation | Build visible rows only. Keep stable model identities through reorder and scroll. Benchmark real submissions and test focus, cancellation and accessibility on recycled rows. |
| L11 | gui.kitmotion, gui.effects and glass preparation | Supply damage from the live background. Honor reduced motion, contrast, power and transparency settings. Compare moving edges against full redraws. |
| L12 | gui.gallery, gui.kitaccess, actions and modal scope | Publish the presented semantic tree through a native accessibility service. Verify actual speech, keyboard traversal, text privacy and denied actions. |
| L13 | gui.kitpaint.damage, gui.kitbatch, gui.acceleration | Implement a TEZZOS provider or use portable CPU tiles. Qualify device loss, simultaneous surfaces, memory peaks and physical presentation latency. |
| L14 | Offline compiler, examples, draft packages and SDK guest | Repeat clean installation, independent TEZX execution, trace/debug and rollback on the candidate build. Keep signing and publishing separate from the preview. |

## Window lifecycle and glass

1. Own each window, frame serial, display list, scratch, cache and output buffer on one UI thread. Keep large records off the guest stack. Use immutable messages for worker results and reject mismatched generations. Do not send raw app pointers to a privileged service.
2. Obtain a compositor-authorized immutable XRGB image for the background. Keep it disjoint from the prepared plane and the final window buffer. Each full-size plane costs width × height × 4 bytes. At 1920 × 1080 three such planes cost 24,883,200 bytes before scratch, staging or driver memory. Budget per process and machine-wide.
3. Begin with gui.kitbatch.refresh_glass on CPU. Use monotonically increasing positive serials. Damage includes both positions of moved background objects. Read glass_damage with that same serial. A gap forces reconstruction. Reset the backing record when replacing a buffer at the same address. Opaque and high-contrast modes bypass transparent preparation.
4. An optional trusted provider can call through refresh_glass_with. It receives source and destination counts in pixels and eight integers in order — width, height, tray x, y, width, height, dark 0/1, horizontal light 0–256. Return 1 only after every output pixel is available and the device fence has completed. Do not retain pointers. By default only full updates with at least 98,304 tray pixels, both tray sides at least 56 pixels, neither image dimension above 4096 and economy mode off are eligible. A trusted provider can override the pixel threshold with a positive minimum_pixels value. Smaller updates use tiles. These thresholds are implementation choices to remeasure on the Dell.
5. Failure repaints the full plane on CPU before publication. The surface stops dispatching until retry_glass. Retry only after recovery and keep the serial increasing. Inspect glass_stats for accelerated frames, CPU paints, failed attempts and reuse. Failure counts overlap CPU paints. Never present a failed CPU repaint. On Windows the adapter is gui.hostglass and the application releases the shared device with close at shutdown. TEZX apps must avoid Windows imports.
6. Compose controls. Before overwriting the last successful paint records, call gui.kitpaint.damage with the new view, its serial, the previous paint records, slot count, old and new item counts, window dimensions and background damage. Repaint every layer touching that region in draw order. Force full damage on resize, theme, light or font changes, replaced output buffers and failed presentation. Keep the previous item count only after success. This API assumes the same retained output and stable renderer. It returns one bounding rectangle, so widely separated edits can still trigger a large repaint.
7. Present the completed image and acknowledge it. Publish labels, edit roles, focus, selection and actions for the accepted serial only. Discard stale actions. On close, stop input, cancel jobs, revoke access, wait for outstanding device use and release buffers. Verify there is no retained frame or worker after repeated open and close.

## First application trials

| Trial | Required evidence |
|---|---|
| Files and Settings | Start, taskbar, keyboard and file activation resolve to one implementation. Test resize, back, permission denial, progress, cancellation, explicit confirmation and reopen. Check no duplicate window or hidden compatibility work. |
| Notes and text input | Edit and move the caret without changing text. Test long strings, selection, preedit, save failure and reopen after cold boot. Verify edit roles without exposing private values. |
| Music and Video | Keep audio continuous during drag, scrolling, export and background I/O. Measure underruns, drops and CPU. Check headset switching, service death and restart. |
| Task Manager and Browser | Inspect worker execution and ownership, heavy scrolling, web loads, input p95, memory recovery and shutdown. Test live sites separately. A working toolkit proves no web engine feature. |
| Accessibility and appearance | Test light, dark, opaque, high contrast and reduced motion. Compare full and retained pixels at both display sizes. Verify no cut corners, ghost controls or old selections after maximize, restore and modal close. |

## Evidence required to close an item

Record the exact source and archive identities, hardware, display mode, workload, sample count, median, p95, maximum, failures, fallbacks, memory high-water mark and artifact path. Separate preparation, transfer, presentation request, OS paint acknowledgement and physical display. A 60 Hz frame interval is about 16.67 ms. A fast material pass alone cannot certify it. Preserve failed trials and record whether they were repeated. Keep L15 and L16 pending until the open language and platform checks are reviewed.
