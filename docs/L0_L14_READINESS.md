# TezzNative readiness before L15

**Decision on 30 December 2026** · Keep L15 and L16 on hold for L13. The [r17 review](L14_R17.md) covers the current SDK. The [phase register](LANGUAGE_IMPLEMENTATION_PLAN.md) names the tested profile for each phase. The [r15 report](L14_R15.md) remains the hardware baseline. The Dell ran its existing Build 181. No r17 result below qualifies that installation.

## What we compared

The [Swift compiler architecture](https://www.swift.org/documentation/swift-compiler/) separates type checking, mandatory SIL passes, optimization and target lowering. [Swift 6.2](https://www.swift.org/blog/swift-6.2-released/) provides useful reference points for isolation defaults, explicit concurrency, strict memory safety diagnostics, Span and InlineArray. TezzNative's equivalents are explicit borrow contracts, isolated tasks, UI owners and verified direct code generation. They cover different sets of programs. Negative tests must succeed before code emission, including with optimization disabled.

For visual behavior, [Apple's SwiftUI design session](https://developer.apple.com/videos/play/wwdc2025/323/) demonstrates placing glass around controls and navigation, adapting it to underlying content and responding to interaction. The SDK uses an original software material and a caller-provided background. No comparison with an Apple GPU, screen or accessibility service was run.

## Evidence and next exit tests

| Phase | Evidence accepted for the language and private SDK | Boundary or next check |
|---|---|---|
| L0 | [Matched workloads](SWIFT_BENCHMARK.md) and [raw ARM64 data](../benchmarks/swift_parity/arm64_wsl_r15.json). Rechecked 432 timed answers. TEZX has a separate scalar and SIMD reference. | The Swift ranking is workload-specific. A matched native Intel Swift run would extend the comparison. |
| L1 | [Constraint and dispatch cases](../TEZZ/tests/regression/generics) cover associated types, overrides, ambiguity and inferred receivers. The new imported negative case checks the location of the failed call on all targets. | Recheck downstream source compatibility on compiler changes. |
| L2 | [Owner transaction](../TEZZ/tests/core_t3/portable/transaction.tn) forces all three allocation failures and 11 early returns. The portable tests cover reverse destruction, stale references, checked sizes and arena recovery. [Indirect callback contracts](CALLBACKS_R15.md) cover erased signatures. | The bounded safe API excludes forged pointers and retention by foreign code. Audit each unsafe adapter before exposing it. Address release alone cannot prove physical RAM reuse. |
| L3 | [Parallel barrier and cancellation](../TEZZ/tests/concurrency_t4/hosted/group_parallel.tn), UI isolation, admission limits, group cleanup and negative transfer tests passed. | Hosted workers can run in parallel. Guest language tasks are cooperative. [Task limits](TEZX_T4_CONCURRENCY.md) still apply. Arbitrary shared global effects remain outside the isolation proof. |
| L4 | [Pass matrix](../TEZZ/tests/abi_t2/run.py), [backend experiments](../TEZZ/tests/optimizer_t1/backend.py) and [callback checks](CALLBACKS_R15.md) cover scalar equivalence, register traffic, packed and fallback routes. | Keep image size, timing and working set separate. See the [porting checklist](TEZZOS_PORTING.md) for OS dependencies. |
| L5 | [Foundation modules](../TEZZ/lib/core), [portable message tests](../TEZZ/tests/regression/libraries/local_messages.tn), [asynchronous preferences](../TEZZ/tests/concurrency_t4/hosted/preference_service.tn), [stream tests](../TEZZ/tests/io_t5/streams) and editor and media sessions cover denied, canceled, short, failed and stale work. | Providers own storage durability, locale selection and permissions. Portable labels support three fallback layers. Hosted plural catalogs remain separate. |
| L6 | [Tiled rendering](TEZZGRAPHICS.md) and [large displays](../TEZZ/tests/gui_t7/tiles_host/full_frame.tn) cover pressure retries, clipped and duplicate damage, transforms, stale submissions and guards through 4K. | The large framebuffer belongs to the host. Measure actual device presentation separately. |
| L7 | [TezzText](TEZZTEXT.md), [Pango](../TEZZ/tests/gui_t7/text_host/pango.tn) and DirectWrite check mixed script, caret, selection, fallback and zoom. Unicode 17 grapheme tests and the portable glyph cache pass. | Bundled coverage is finite. The guest needs a native installed-font service for arbitrary scripts. Keep font notices with the distributed faces. |
| L8 | [Two-window controls](../TEZZ/tests/regression/libraries/kit_controls.tn), [exchange grants](../TEZZ/tests/regression/libraries/kit_exchange.tn) and provider accessibility tests cover focus, stale IDs, clipboard and drag routing. | OS clipboard, file grants and cross-process consent belong to the host. |
| L9 | [Reactive delivery](TEZZSTATE.md) includes two concurrent windows, identical tickets, retries, coalescing, cycle rejection and teardown. | One UI owner per process. Each store supports 32 keys and 63 caption bytes per key. Rebuild consumers of the changed record layout. |
| L10 | [Scenes](TEZZUI.md), [virtual lists](TEZZKIT_VIRTUAL_LISTS.md), navigation, caption updates and file sessions run with bounded visible work. | Restore real documents through a provider after checking current permission. |
| L11 | [Motion and glass](TEZZMOTION.md) cover interruption, reduced motion, contrast, opaque output and moving content. | Backdrop access and power policy remain host decisions. Full redraws can exceed 16.67 ms. |
| L12 | [Gallery](TEZZGALLERY.md) and all four reference sessions ran in the guest. MSAA, UI Automation and Orca checked exposed controls, modal scope and privacy. | Orca used a null audio sink. Physical speech, Braille and native input methods need device tests. |
| L13 | [Presentation](TEZZ_ACCESS_PRESENTATION.md), injected failure recovery and [r15 hardware](L14_R15.md) establish provider parity. r16 measures the host acknowledgement boundary. | [r17](L14_R17.md) checks desktop pixels after input and repeats x64 software frames on Intel. Optical timing and a modest CPU remain open. |
| L14 | [Private r17](SDK_L14.md) reproduced its archive, passed two relocated installations, guest tests, upgrade and diagnostics. | Public release requires a pinned compiler and parent rebuild. Live TEZX breakpoints, signing and installation require OS support. |

## Historical reports

The sections below keep earlier measurements for comparison. The current decision is above.

## r10 changes and qualification

The Windows compiler was built from the checked working sources. The comparison with Swift uses an ARM64 Linux build. Physical Intel and Dell measurements from earlier revisions do not qualify this kit.

| Area | Verification |
|---|---|
| Lifetime and isolation | Nine r9-accepted cases now fail. The [borrow contracts](../TEZZC/docs/LANGUAGE_ERRORS_AND_CLEANUP.md#addresses-passed-across-helper-calls) cover nested pointer forwarding, alias stores after a task has captured an address, array concatenation, and synchronous-only borrow and mutation annotations. Scalar snapshots continue to work. The ownership filter passed 119 checks including tensor cases. |
| Compiler and concurrency | 1,813 ABI checks passed. The cross-target concurrency suite passed 110 differential checks, 60 expected rejections and 154 guest launches. The hosted suite passed 204 executions and 60 expected rejections across the selected worker configurations. The Linux differential path uses an existing x64 runtime. Windows tests use the packaged x64 DLL. |
| Text and accessibility | [Arabic mark stacks](TEZZTEXT.md) cover six vowel or tanwin combinations with shadda, two mark orders, three sizes and two weights. All 690 previous glyphs retained their metrics and masks. The individually shaped stress case expired in one guest. A connected six-letter run per size, weight and ordering exercises all combinations within the unchanged guest limit. Individual controls and malformed cases remain in the ABI suite. Eight Windows text runs and the [external MSAA test](TEZZKIT.md#hosted-accessibility) passed. Editable fields publish their accessible names and focus. Speech output, full text editing through assistive technology and AT-SPI still need qualification. |
| Rendering | The [moving glass test](../benchmarks/gui/README.md#moving-light-behind-a-glass-tray) matched all prepared and composited pixels across 26 distinct frames. On Windows ARM64 with x64 execution, median time for a 352 × 192 frame was 5.318 ms for a full rebuild and 2.055 ms for the incremental path across 25 measured pairs. Five gallery hashes, four preview themes, eight inspector tests, six preview tests and 32 guest glass runs passed. |
| Hardware | The [Direct3D 11 comparison](TEZZACCELERATION.md) matched all 13 frames at 1366 × 768 on the physical Adreno X1-85. CPU render-to-submit median was 17.273 ms and GPU dispatch-to-readback median was 1.578 ms. This separate rectangle workload excludes glass, live compositor and display scanout. CPU tile and guard checks passed through 3840 × 2160 with IR optimization off and on. |

### r10 private Windows x64 kit

The release check staged 480 files including 398 library sources. Five templates, 13 Windows sample builds, 12 headless executions, ten guest launches, upgrade checks, debugging and package inspection passed. The interactive gallery was launched separately and responded to pointer messages, F2 through F6 and Escape.

| Artifact | SHA-256 |
|---|---|
| TezzNative-1.0.0-r10-l14-windows-x64.zip | `1e1bfe9cb42806c4fcd541d29d1123b4f8c09bb1106b8a706ca41281411dfde3` |
| Inventory for `tezz-dev doctor --pin` | `0d36bd7bd0db2df7cbbf7d74be2e7fdccde10d6cdb204fab7b0f94ed234a5cfb` |
| Windows x64 TEZZC | `890624a24ebb81a35d605bee328faac647b3662259869062022b10c1b53027ee` |

Copy the ZIP and [independent test](../TEZZ/tests/sdk_l14/independent.py) to a Windows host with Python, QEMU and the Microsoft x64 runtime. No checkout is needed. The runner checks the archive before extraction and the inventory before each build. It uses two separate temporary roots, a restricted PATH, separate user profiles, local test projects and no installed TEZZC. It verifies a guest Play action, compares image and package hashes across both locations, and runs the native background example. On the development workstation both installations passed. Use a new output filename for each additional host.

~~~powershell
python -I -B independent.py TezzNative-1.0.0-r10-l14-windows-x64.zip --sha256 1e1bfe9cb42806c4fcd541d29d1123b4f8c09bb1106b8a706ca41281411dfde3 --pin 0d36bd7bd0db2df7cbbf7d74be2e7fdccde10d6cdb204fab7b0f94ed234a5cfb --out host-result.json
~~~

## r9 changes and measurements

- **L2** · The compiler now follows borrowed payloads through pointer dereferences, indexed views, projections, nested helpers and asynchronous work. Six additional stale view programs fail before emission. All 91 ownership checks passed. Some safe sibling projections still require a snapshot because dependencies can be tracked for the whole aggregate.
- **L2 and L4** · The [Linux ARM64 standalone arena](ARM64_ARENA.md) reclaims adjacent blocks. Both the ordinary and test-only file stub configurations passed 24 checks each, including 256 full arena recoveries. The heap remains limited to 1 MiB per process and assumes a single thread. The five comparison kernels matched their expected checksums. New paired Swift timing remains open.
- **L4** · The [TEZX backend](../TEZZC/docs/IR_SEMANTICS.md) uses direct frame accesses, integer memory operands and branches on live comparison flags where safe. The ABI suite passed 1,703 checks. The [branch and alias test](../TEZZ/tests/abi_t2/slot_branch.tn) checks both signed and unsigned comparisons and indirect mutation.
- **L11 and L13** · The [gallery](TEZZGALLERY.md) follows pointer movement and reverses the highlight on press. Solid spans skip individual corner and lighting work. Five frames matched pinned hashes for each of the retained, uncached and opaque runs. On Windows x64 emulation on ARM64 the 312 × 272 conflict frame medians were 6.36, 12.37 and 7.62 ms respectively over 13 repeated frames per path. These exclude startup, initial retained tray preparation and scanout. Run-to-run variation and different compiler revisions limit comparisons with r8.
- **L4 and L13** · One of five combined default trials expired before the span optimization. In the final extracted kit, all eight repetitions of each [96 × 48 guest workload](../benchmarks/gui/guest_glass.py) passed, including combined default and optimized code and both separate passes. The 32 runs used the original guest deadline. Sustained full-display latency still needs measurement.

## Historical baseline before r9

- The [paired ARM64 report](SWIFT_BENCHMARK.md) shows median copy time falling from 12.592 to 7.817 ms and virtual list time from 13.915 to 5.962 ms. Swift measured 5.503 and 3.603 ms respectively. Swift led on four of five workloads. That allocation test used the prior 1 MiB bump heap without individual frees.
- The [gallery test](../benchmarks/gui/README.md) measured 13 repeated full conflict redraws at 312 × 272 under Windows x64 emulation on ARM64. Median time was 16.26 ms with the tray prepared on every frame and 9.67 ms with retained pixels. All five images matched. The legacy opaque path was faster at 7.89 ms. The glass benchmark accounts for 1,568,120 bytes of explicit storage. Startup, cache construction for the retained run, input and display scanout are outside these timings.
- The [96 × 48 glass benchmark](../benchmarks/gui/guest_glass.py) ran with the r8 compiler and VM. The optimized workload passed three of three combined runs. Default code passed three damage runs and three fallback runs independently. All three combined default runs expired under the same execution limit. The [72 × 18 case](../TEZZ/tests/regression/libraries/kit_glass_surface.tn) passed in both modes.

## Historical r9 SDK verification

The [release check](../TEZZ/tests/sdk_l14/check.py) stages 478 files, verifies the inventory, builds all twelve Windows examples, executes eleven headless examples, and runs the four sessions with default and optimized TEZX output in the bundled QEMU guest. The visible gallery is compiled separately. The guest tests exercise display lists and simulated services. The exported preview PNGs come from native Windows TezzKit execution.

| Artifact | SHA-256 |
|---|---|
| TezzNative-1.0.0-r9-l14-windows-x64.zip | `3010dc71da4e8e4f32e28413fed77064b1cae6032e098389073838a5680eac4f` |
| Inventory for `tezz-dev doctor --pin` | `d7bb1d07a6bc0c79d87d71f4d933caec02676ab9a2207d725a4ebc10586d0edf` |
| Windows x64 TEZZC | `d26e10ae3478e6d81b8fb31c02dfaf99db1fd86e205b11f8a3d8f1d0c5081a4a` |

Use a fresh output directory. Keep the private r5 VM archive for upgrade checks.

~~~powershell
python -B TEZZ/tests/sdk_l14/check.py --tezzc build/lang-l14-next/TEZZC/tezzc.exe --runtime-dir build/lang-l14-next/TEZZC/bin --previous build/TEZZOS-SDK-K7/TEZZOS-SDK-1.0.0-r5-win-x64-VM.zip --out build/lang-l14-next/repeat9
~~~
