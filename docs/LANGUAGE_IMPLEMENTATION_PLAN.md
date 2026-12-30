# TezzNative and TEZZC — Option B language implementation plan

**Decision** · Build the application platform in TezzNative first. Use TEZZC for compile-time checks and native code generation. Keep OS integration, app migration and physical qualification as later stages. This plan records the requested L0–L16 sequence. It does not change the TEZZOS build or release policy.

## Scope and completion rules

The [r16 exit review](L14_R16.md) records what passed and what still needs a physical measurement. The [r15 qualification report](L14_R15.md) records full-window startup, task scheduling, indirect callbacks, text, accessibility and physical host results. Use the [TEZZOS porting checklist](TEZZOS_PORTING.md) to separate reusable components from native services still required. Keep L15 and L16 pending the remaining [readiness checks](L0_L14_READINESS.md).

Work in the TezzNative repository and the independently versioned TEZZC submodule. Keep experiments under ignored `build/` paths, away from installed SDKs, signing keys and application worktrees. Existing OS fixtures may act as read-only consumers. Do not migrate an OS app to compensate for a missing language feature.

Use Swift, AppKit and SwiftUI as design references for safety, desktop interactions and declarative state. Start with the [compiler architecture](https://www.swift.org/documentation/swift-compiler/), [Swift 6 isolation model](https://www.swift.org/blog/announcing-swift-6/), [AppKit](https://developer.apple.com/documentation/appkit) and [SwiftUI](https://developer.apple.com/documentation/swiftui). Keep TezzNative ownership semantics, direct TEZX output and a usable software renderer.

1. Establish the current positive case, rejection case and workload before changing behavior. Prefer executable evidence to old feature lists.
2. Implement the smallest reusable capability in its owning layer. Add stable diagnostics, examples, documentation and failure tests. Do not add app names or GUI policy to the compiler.
3. Compare bytecode, IR, native and TEZX results where applicable. Separate source checking, image emission, user-mode execution, OS guest and physical evidence. Retain expected rejections, unsupported cases, resource peaks and failed runs.
4. Update each row with its exact tested scope and remaining work. Reopen regressions. No phase passes solely from a screenshot or a successful build. A missing independent benchmark blocks the comparison claim, not unrelated correctness work.
5. Before distribution, pin the tested TEZZC commit in the parent, rebuild a fresh SDK from that pair, verify public compatibility and retain the last working kit. A local submodule edit is not a distributed compiler.

## Phase register

**Current review · 30 December 2026** · [r17 test results and limits](L14_R17.md) · [Evidence by phase](L0_L14_READINESS.md). Verified applies only to the profile named in each row. L13 now has desktop pixel timing. A modest CPU run and physical panel timing remain open. Keep L15 and L16 deferred. Public SDK release also requires the pinned rebuild in rule 5.

| Phase | State | Deliverable and exit test |
|---|---|---|
| L0 · Audit | Verified · matched baselines | Inventory actual language, ABI, toolkit and backend behavior. Compare matching kernels for arithmetic, copies, allocation, callbacks and list layout with independent expected answers. Establish reproducible native and TEZX baselines. Record comparison hosts separately. |
| L1 · Type system | Verified · tested language profile | Check associated type constraints, generic inference, trait dispatch, callback signatures and captures. Exercise concrete, generic, imported and invalid programs. Verify default methods, explicit overrides, ambiguity, source compatibility and diagnostic locations. |
| L2 · Memory safety | Verified · bounded safe APIs | Audit scoped owners, borrowed slices, closure environments, aggregate moves and cleanup on early exit. Test allocation failure at every acquisition, bounds, overflow, stale handles and exactly-once destruction. Separate safe app APIs and explicit unsafe system adapters. |
| L3 · Concurrency | Verified · hosted parallel and cooperative guest | Define UI ownership, transferable values, task groups, isolation, cancellation and joins. Reject unsafe cross-task captures. Check deterministic event order, nonblocking waits, child cleanup, pool exhaustion and real parallel execution independently of cooperative scheduling. |
| L4 · Code generation | Verified · measured x64 profile | Profile TEZZC IR validation, redundant copies, register spills, bounds checks, inlining and vectorization. Verify each optimization alone and combined against scalar outcomes. Compare code size, compile time, memory and execution. Track boot, worker and host dependencies separately. |
| L5 · TezzFoundation | Verified · portable providers | Consolidate text, collections, time, paths, streams, preferences, serialization, localization, logging, undo and async service abstractions. Build portable examples with injected denial, cancellation and I/O failure. No ambient access by importing a module. |
| L6 · TezzGraphics | Verified · offscreen through 4K | Provide a bounded, tiled surface contract with stable generations, clip, damage, vector paths, transforms, alpha and cached layers. Test 1366×768, 1920×1080 and high DPI offscreen. Reject invalid stride, size and stale submission. Recover from pressure. |
| L7 · TezzText | Verified · bounded portable and hosted text | Use the same glyph runs for measure, paint, selection and caret. Add font fallback, Unicode grapheme and bidirectional handling, complex shaping, composition and scalable font caches. Verify mixed Latin, Hindi, Arabic, CJK and emoji, missing glyphs, licenses and zoom. |
| L8 · TezzKit | Verified · two-window provider | Build the imperative desktop API on existing portable GUI primitives. Exercise scene lifetime, multiple windows, shared layout geometry, commands, menus, focus, clipboard, drag/drop and accessibility on a mock provider and portable sample. |
| L9 · TezzState | Verified · store isolation and retry | [Reactive UI model](TEZZSTATE.md) with integer and UTF-8 caption fields, bindings, transactions and dependency invalidation. Tests cover reentrancy, coalescing, cycles, teardown and timeline updates independent of artwork and lists. |
| L10 · TezzUI | Verified · portable scenes | [Declarative scenes](TEZZUI.md), reusable components, modifiers, environment, navigation, stable identity, stacks, adaptive grids and virtual collections. [Glass scene](../TEZZ/examples/dx/glass_scene.tn) combines declarative controls and custom tile drawing. |
| L11 · TezzMotion and glass | Verified · portable glass and motion | [Reversible timelines and cached materials](TEZZMOTION.md) support reduced motion, high contrast and opaque rendering. The provider supplies presentation times, backdrop permission and power policy. Physical desktop integration remains open. |
| L12 · Component library | Verified · portable and hosted gallery | [Keyboard gallery](TEZZGALLERY.md) covers editable fields, tables, scrolling trees, pickers, dialogs, progress, conflicts, notifications and media controls. Tests include busy, empty, disabled, narrow, failed, retry and canceled states. Trusted authorization remains a separate provider. |
| L13 · Acceleration | Implemented · qualification partial | [r17](L14_R17.md) covers prepared material damage, full CPU tile parity, Intel replay and ARM64 desktop marker latency. Modest CPU and optical panel timing remain open. |
| L14 · Developer SDK | Verified · private x64 preview only | The [offline kit](SDK_L14.md) builds, previews, tests, packages and upgrades projects outside the checkout. Hosted breakpoints, profiling, LSP and TEZX source resolution passed. Live TEZX debugging and public distribution remain open. |
| L15 · TEZZOS integration | Deferred | After the language readiness review, connect the verified SDK to TEZZOS. Migrate signed Files/Settings/Notes, Music/Video/Photos, Calculator/Terminal/Task Manager, then Browser/Updater and supporting views. Remove a hosted route only after parity, recovery and isolation checks. |
| L16 · Qualification | Deferred | Run paired VM regressions, then supervised Dell testing. Verify clean install, upgrade, rollback, cold boot, saved data, network recovery, media, mixed load, SDK apps and sustained use. Record unsupported hardware and unresolved site failures. |

## Implementation architecture

| Existing source | Evolution |
|---|---|
| [TEZZC](../TEZZC/docs/LANGUAGE_GENERICS.md) and [IR](../TEZZC/docs/IR_SEMANTICS.md) | Strengthen semantic checks before lowering. Keep invalid programs out of all backends. Keep formatting, diagnostics and source packages in sync. |
| [Portable core](TEZX_T3_MEMORY.md) and [tasks](TEZX_T4_CONCURRENCY.md) | Preserve explicit ownership and cleanup. Prove task isolation separately from having an actor mailbox. Measure before adding automatic reference management. |
| [Desktop toolkit](GUI_CORE.md) and [component catalog](GUI_COMPONENT_CATALOG.md) | Retain existing APIs and examples while extracting reusable behavior. Keep host-only services behind adapters with explicit capability checks. |
| [Portable GUI](TEZX_T7_GUI.md) and [glass](TEZX_T7_GLASS.md) | Share one scene, input, semantic and rendering model. A signed application must be able to use the controls through a bounded provider. Avoid a second full widget implementation. |
| [TEZX tools](TEZX_T10_DEVELOPER_TOOLS.md) | Verify the isolated developer experience, binary compatibility, source mapping and diagnostics on redistributable artifacts. |

### Reference applications before OS migration

Build small SDK examples against synthetic services. Use a virtual file list with stable row IDs, a multilingual editor with unsaved-change dialog, an asynchronous media timeline and a task table fed by snapshots. Test a million logical rows with bounded visible work, repeated open and close, resizing, failed saves, denied permissions and interrupted jobs. Run without special access to Desktop internals.

Use one-pixel outlines, no outer shadows, four matching restored corners, square maximized corners, leading app icon/title, trailing window controls and centered taskbar glyphs. Scale the same geometry for paint, accessibility and hit testing. Everything must remain usable with transparency and motion disabled.

### Measurement and handoff

- Keep release and debug artifacts distinct. Use identical workload inputs, output checks, target architecture, timing boundary and comparable optimization settings. Preserve cold/warm samples, compiler digests, code bytes and memory. Never compare emulated TEZX with native Swift as a speed ranking.
- Use at least three matched runs. Report samples, median, p95, p99 and maximum where appropriate. Measure render and interaction latency separately. Proposed OS targets are input p95 below 16 ms light and 33 ms mixed, presentation peaks below 50 ms, zero lost input and audio underruns.
- L0–L14 are the language and SDK track. End it with a reproducible clean-kit build, passing samples, negative tests, safety and compatibility review, performance data and a list of host services the OS must implement. Keep real kernel, compositor and device changes for L15–L16.
- An unavailable platform remains unverified. Close physical checks only on the recorded device, revision and build. Compare against previous evidence in the [language implementation history](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md).

## Engineering log

The entries below describe earlier revisions. Use the register above for current states and the r16 review for outstanding tests.

### L0 initial audit · 30 December 2026

Source baseline `f53523d` with TEZZC `fb0938a`. Windows on Arm64, Visual Studio 18 x64 Release compiler, WSL Arm64 and QEMU user-mode x86-64. The test compiler SHA-256 was `0bc9da6b7817abe8e9402fe869b42b6f4cec3aaefcfb40e9bec8daee41cc0073`. No shipping SDK replacement.

- [ABI runner](../TEZZ/tests/abi_t2/run.py) passed 473 mode/case checks across Windows x64, Linux x64 and TEZX. This exercises image execution in controlled harnesses. It does not qualify the OS.
- [Backend experiments](../TEZZ/tests/optimizer_t1/backend.py) ran one warmup and five measured trials with deterministic seed 1413831256. Median emulated execution in milliseconds by fixture follows. Keep separate workloads separate. No default optimization flags changed.

| scalar | registers | schedule | layout | unroll2 | copy | guarded | divide | pow2 |
|---|---|---|---|---|---|---|---|---|
| 11.25 | 7.53 | 11.16 | 11.53 | 11.47 | 41.68 | 10.29 | 12.27 | 5.39 |

- [Current language guide](DEVELOPER_EXPERIENCE.md) and regression fixtures show associated type projection, borrowed runtime trait dispatch and explicit closure environments already exist. The older generics guide was stale. The parser previously required a line ending after each associated type name. Constraining the inferred type is the first L1 change.
- [T7](TEZX_T7_GUI.md) and the existing hosted toolkit already supply important controls. Keep their limits separate from the signed SDK display-list and pixel budgets. Exercise feature parity with portable gallery examples before connecting a new provider.
- No `swiftc` was found on the Windows or WSL path. Swift comparison remains open. Run the matched workloads on one host with the same ISA and recorded tool versions. Do not infer a speed or security ranking from feature counts.

Reproduce using a fresh Release compiler, a new output directory per run and the [ABI prerequisites](../TEZZ/tests/abi_t2/README.md). The following runs create local reports.

```powershell
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --out build/l0-abi-repeat
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --out build/l0-perf-repeat --trials 5
```

The initial 473 checks used the original T2 case list. The expanded suite below requires the L1 compiler.

### L1 first delivery · Associated type constraints

The previous compiler rejected the colon in `type Key: Integer + Copy`. The parser now accepts the existing generic bound syntax on an associated type. Inferred witnesses, specialized types and explicit runtime trait references check those bounds. For the [list example](../TEZZ/tests/regression/generics/associated_bounds.tn), the model supplies a copyable integer key and a copyable row with an identity method. The compiler rejects incompatible models before generating an executable. This does not check uniqueness of row IDs at runtime.

The compiler defers layout-dependent checks for incomplete types and rejects cyclic obligations. Nested projections in trait signatures remain unsupported and produce a diagnostic. See the [generics guide](../TEZZC/docs/LANGUAGE_GENERICS.md) and [developer examples](DEVELOPER_EXPERIENCE.md#associated-types-in-traits).

| Local test | Result |
|---|---|
| New type constraints | 11 fixtures, including inherited methods in a source package, forward layout, scoped references, duplicate and unknown bounds, structural mismatch, invalid specialization and recursion |
| Cross-target ABI suite | 594 checks passed, including 121 for the new fixtures. All 396 previously emitted binary hashes matched the baseline across Windows, Linux and TEZX. |
| Focused regressions | 90 generics, 112 object and closure, 5 ownership, 11 result and 4 defer checks passed with the matching x64 SDK. No skips. |
| [Virtual list workload](../benchmarks/gui/README.md) | 20,000 positions × 32 visible rows. Checksum 234180257 matched the Python oracle on bytecode, IR, three Windows modes, three Linux modes and five TEZX modes. |
| Native list timing | Five Windows x64 process launches after warmup. Median 32.8311 ms including startup and output on the Arm64 workstation. No physical display measurement or Swift execution. |

The initial native generics run used an ARM64 runtime DLL with the x64 compiler and failed one build. Repeating with the matching isolated x64 runtime passed. CMake now prioritizes the detected x64 target over the ARM64 host when naming the compiler. Tested local compiler SHA-256 `965fcc249fbf5d589e9d06c156f3484da47f16fb301eccbe8558af892a35d272`. The installed SDK is unchanged.

Reproduce with the rebuilt compiler and matching SDK. The regression runner's SDK root is the directory containing `lib/std.tn`. Select a new output path for each comparison.

```powershell
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --out build/l1-abi-repeat
foreach ($area in 'generics','oop','ownership','results','defer') {
    python -B TEZZ/tests/run.py --compiler $env:TEZZC --sdk-root "$env:TEZZ_SDK_ROOT/TEZZ" --backend all --filter "/$area/" --out "build/l1-repeat-$area"
    if ($LASTEXITCODE) { throw "Regression failed in $area" }
}
python -B benchmarks/gui/row_layout/run.py --tezzc $env:TEZZC --out build/l1-list-repeat
```

### L1–L5 integrated development build · 30 December 2026

The [selection history example](../TEZZ/examples/dx/selection_history.tn) combines the changes. A row trait supplies a default layout method. Two tasks receive integer row numbers. The caller records a snapshot only after both calculations succeed. A failed operation leaves the previous selection intact. Undo and redo restore the expected coordinates. The example uses a blocking join outside the UI loop. An interactive application should keep the group alive and poll it between events.

| Phase | Implemented and exercised | Remaining scope |
|---|---|---|
| L1 | [Trait defaults](../TEZZC/docs/LANGUAGE_GENERICS.md) work through named bounded parameters of type `T` or `*T` and through `TraitRef`. Concrete and inherited implementations take precedence. Ambiguous defaults, mismatched overrides and missing associated type evidence receive diagnostics. | Default bodies are checked at specialization. No implicit methods on arbitrary local copies. Audit inferred receiver expressions and remaining callback signatures before widening lookup. |
| L2 | [Scoped access checks](../TEZZC/docs/LANGUAGE_ERRORS_AND_CLEANUP.md) reject a move during array comparison or concatenation and suspension during pending indexing, writes, comparison or offset calculation. Six formerly accepted negative fixtures and two positive examples cover independent snapshots, awaited indices and drop counts. | Extend lifetime proofs to borrowed slices and nested closure environments. Complete fault injection across allocation and cleanup paths. |
| L3 | [Scoped task groups](TEZX_T4_CONCURRENCY.md) own up to eight integer jobs. Polling seals admission and collects terminal results. Cancellation drains siblings on join or scope exit. Results retain separate application and scheduler errors. | Enforce UI ownership and general transfer rules at compile time. Further test non-cooperative children and shutdown. TEZX guest tasks use cooperative scheduling. Parallel execution was exercised on hosted Windows. |
| L4 | The optional TEZX `imm` backend replaces eligible constant products with identity, zero, addition, shifts or indexed address calculations. Signed wraparound, non-power fallback, high bits and operand side effects are covered by [stride_mul](../TEZZ/tests/abi_t2/stride_mul.tn). | Continue work on spill pressure, copies and bounds checks. Profile representative applications before changing defaults. |
| L5 | [Value history](STDLIB_INVENTORY.md#value-history) stores 32 inline snapshots including the current value, supports branching, eviction, undo, redo and clear. Both new modules are in the portable core manifest and SDK metadata. | Copies are shallow. Use self-contained values or stable IDs. This API does not implement durable edit history, deep copying or transactions across services. Other foundation services remain in the register above. |

#### Verification

The isolated x64 Release compiler has SHA-256 `61783ccb2a17293228c51ddf0f2dc8e63bce2a9f99006b6a7e7e59325b4c0f91`. An incremental staging run reused a stale parser object. A second run used the base revision because the scratch copy targeted the earlier folder. Both runs failed and were discarded. The clean build used a new source tree. The final compiler sources and staged standard library were compared byte for byte with the working tree.

| Gate | Observed result |
|---|---|
| [ABI](../TEZZ/tests/abi_t2/README.md) | 825 checks passed on Windows x64, Linux x64 and TEZX. Of the 429 images shared with the first L1 run, all 234 hosted hashes matched. The 17 changed TEZX hashes were confined to backend and combined optimization modes. The extended multiplier case passed 32 configurations. |
| Front end and execution | 317 checks passed with zero skips across generics (104), ownership (17), object and closure tests (112), results (11), defer (4), async (64) and history (5). |
| [Core](../TEZZ/tests/core_t3/README.md) | 484 differential checks passed across 44 cases. The T3 Linux runtime was a test-only subset. The inventory verified 370 module imports and 13 calls, including expected unsupported cases. |
| [Concurrency](TEZX_T4_CONCURRENCY.md) | 110 differential checks, 16 expected rejections and 60 TEZX launches in the SDK guest passed. The additional hosted run passed 14 executions and two capture rejections. The cross-target run reused the Linux x64 T4 test runtime. |
| Physical x86-64 Windows | Six programs passed, followed by eight task-group runs with workers disabled and with 1, 2 and 4 workers. The repeatable [prebuilt list benchmark](../benchmarks/gui/README.md) returned 234180257. Median 16.819 ms over nine launches after warmup including startup and stdout. The executable hash matched its build report. Swift was unavailable on this host too. |
| [TEZX backend](../TEZZ/tests/optimizer_t1/README.md) | All 11 workloads passed one warmup and five trials. A separate nine-pair comparison with identical flags reduced static multiplies from 8 to 1 and executable code from 882 to 872 bytes. Median emulated loop time was 9.468 ms before and 8.827 ms after. The figure describes this loop only. |

Use a fresh x64 stage with the [T3 build instructions](../TEZZ/tests/core_t3/README.md#cross-building-on-windows-arm64) and the [hosted T4 instructions](../TEZZ/tests/concurrency_t4/hosted/README.md). In the commands below, `TEZZC` points at the rebuilt executable, `T4_RUNTIME` contains both matching hosted libraries and `TEZZ_SDK_VM` points at the local SDK ISO. Keep the T3 subset out of the distribution SDK.

```powershell
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --out build/option-b-abi
python -B TEZZ/tests/core_t3/inventory.py --tezzc $env:TEZZC --out build/option-b-imports
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $env:TEZZC --guest $env:TEZZ_SDK_VM --runtime-dir $env:T4_RUNTIME --out build/option-b-tasks
python -B TEZZ/tests/concurrency_t4/hosted/check.py --tezzc $env:TEZZC --case group_parallel --case group_capture --case selection_history --pin-cpus --out build/option-b-hosted
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --trials 5 --out build/option-b-backend
```

## L2–L6 integration · 2026-12-30

These results supersede the earlier next steps. The local x64 Release build of TEZZC had SHA-256 `5cb85e85dcc182966bc234f9ace9404c04954d848b0e81ce2e4c587efc98d4ca`. The [isolated tile example](../TEZZ/examples/dx/isolated_tile.tn) reads a preference, computes two layouts on value snapshots and rejects the stale layout after resizing. The owner submits the current tile and borrows pixels to verify the result.

| Phase | Implemented and exercised | Remaining boundary |
|---|---|---|
| L2 | [Borrowed parameters](../TEZZC/docs/LANGUAGE_ERRORS_AND_CLEANUP.md) track pointer origins through local aliases, aggregate projections and slice fields. Ten rejection cases include closure capture, indirect stores, array decay and error propagation. | Intra-function checks on explicitly annotated contracts. Foreign retention, integer casts and invalidation after collection growth need further work. |
| L3 | [Isolated workers](../TEZZC/docs/LANGUAGE_CONCURRENCY.md) support synchronous and async computation. [Transferable](../TEZZC/docs/LANGUAGE_GENERICS.md) checks value structure. The rejection suite covers hidden mutable access, unsafe operations and unchecked calls. | Opt-in. UI owner enforcement and general closure transfer remain open. TEZX guest tasks still run cooperatively. |
| L4 | The TEZX x64 backend folds eligible left-hand integer literals on commutative operations. The ABI fixture checks evaluation order, operand order and signed boundaries. | Broader register allocation, bounds-check elimination and vectorization remain open. |
| L5 | [Preferences](STDLIB_INVENTORY.md#preferences) provide a typed result on reads, revision tracking, a fixed-size packet, validated restore and stale completion checks. | A backing provider must implement persistence and serialize writes. Continue localization, streaming and service work. |
| L6 | [TezzGraphics](TEZZGRAPHICS.md) supplies reusable 64×64 software tiles, generation checks, bounded damage, clipping, integer transforms, alpha fills, segment strokes and layer reuse. | Continue antialiasing, curves, general transforms, display integration and device qualification. |

### Verification

- T2 passed 979 cross-target checks and an additional 160 checks using all configurations on five focused examples. The 339 focused regression checks completed with zero skips.
- T3 passed 484 checks across 44 cases. The inventory checked 372 SDK imports and 13 calls with zero failures. The Linux runtime subset remains test-only.
- T4 passed 110 differential checks, 28 expected rejections and 68 TEZX guest launches. Hosted x64 passed 14 executions and 14 expected rejections. The new integrated example then passed two additional guest launches and six hosted runs with 1, 2 and 4 workers.
- All 13 backend workloads passed. The [nine-pair comparison](../TEZZ/tests/optimizer_t1/README.md#left-hand-integer-literals) reduced executable code from 832 to 753 bytes, static multiplies from 2 to 0, stores from 15 to 10 and reloads from 26 to 21. The median emulated loop took 3.7701 ms before and 3.1317 ms after. This measurement applies only to the literal workload.
- Full offscreen frames passed pixel and guard checks at 1366×768, 1920×1080 and 3840×2160 on Windows x64 emulation and Linux x64 under QEMU. The physical x86-64 workstation timed out twice. Earlier physical results apply to earlier binaries.

## Owner safety, graphics and controls · 2026-12-30

The requested L7 UI kit work spans L7 TezzText and L8 TezzKit in the original register. Both advanced together. The [panel example](../TEZZ/examples/dx/kit_panel.tn) uses an imported font callback, paints real glyphs, enables a button from a checkbox, handles keyboard activation and publishes a worker result only at the expected revision.

| Phase | Working in this build | Remaining scope |
|---|---|---|
| L2 | [Collection effects](../TEZZC/docs/LANGUAGE_COLLECTIONS.md) tie a returned view to storage and invalidate stale aliases on direct mutating calls. The vector library declares these effects. Tests include pending operands, conditional mutation, iteration, assignment, deferred use and return escape. | Conservative across growth and failed mutations. Arbitrary pointer aliases, integer conversions, indirect effects, raw writes and unannotated helpers remain outside the proof. |
| L3 | [UI owner declarations](../TEZZC/docs/LANGUAGE_CONCURRENCY.md) check calls and state access. [UIState](../TEZZ/lib/core/ui_state.tn) transfers snapshots to workers and detects stale publication. Imported callbacks resolve to their declaring module and preserve UI, isolation and unsafe restrictions. | The host establishes the owner. Unmarked application globals remain outside the contract. |
| L4 | [Block-local register allocation and reverse SIMD copy](../TEZZ/tests/optimizer_t1/README.md#register-pressure-and-overlapping-moves) use six eligible volatile registers and a scalar fallback for overlapping moves. | Frame compaction, global allocation and automatic vectorization of general loops remain open. |
| L5 | [Scoped async storage](STDLIB_INVENTORY.md#asynchronous-preference-storage) supports polling, cancellation, cleanup, malformed replies, transfer size and snapshot validation. | A persistent platform provider and service authorization remain OS work. |
| L6 | [Vector paths](TEZZGRAPHICS.md) support fixed-point affine transforms, quadratic and cubic outlines, even-odd fills and 4×4 coverage. Packing subrow parity into 16 bits let the two-frame panel finish within the original guest execution limit. | Continue stroke styles, compositor integration, bounded cache reuse and hardware measurements. |
| L7 | [Shaped runs](TEZZTEXT.md) share text geometry, hit tests, selections and A8 ink. The offline atlas supplies real Latin text. Tests use a provider for combining marks, ligatures and mixed directions. | General shaping, bidirectional resolution, multiline text and color emoji remain open. |
| L8 | [TezzKit](TEZZKIT.md) shares frame geometry between drawing, hit testing and accessible names. It exercises two scenes, focus, stale input, failed presentation and real tile rendering of buttons, labels and toggles. | Continue field and list painting, menus, drag/drop, accessibility services and native presentation. |

The clean x64 compiler build has SHA-256 `56c57339f47e51402add9517375f72412eafbf9d148e68b274fa66cd03b55c7b`. Verification used the matching x64 test runtime. The first mixed-architecture regression run picked up the ARM64 DLL. Using a private x64 SDK directory resolved those build failures without modifying the installed SDK.

- 1,100 cross-target ABI checks, 256 additional full-matrix checks on eight fixtures and 426 focused regression checks passed. T3 passed 484 checks across 44 cases. The inventory verified 379 imports and 13 calls.
- T4 passed 110 differential checks, 54 expected rejections and 90 TEZX QEMU launches. The hosted run passed 26 executions and 44 expected rejections.
- Fifteen backend workloads passed five trials after warmup. Nine alternating pairs on the register pressure workload reduced code from 939 to 797 bytes, stores from 22 to 5 and reloads from 36 to 19. The median emulated loop took 3.1191 ms before and 1.6348 ms after. This is a synthetic register pressure measurement.
- All 34 checks in the standalone private Windows x64 smoke package passed under Windows on ARM64. The physical Intel host was unavailable. These hosted tests exercise the compiler's Windows output. QEMU independently exercises TEZX.

**Next work** · Prioritize lifetime propagation through call boundaries, an OS-backed service adapter, more complete text shaping and control parity. Keep OS application migration after the L14 review.

## L9 integration and physical x64 qualification

The integrated Release compiler has SHA-256 `2db1799f7b138dd605d9589ba735bc4cd67a836ef15decada16b496eb2d5a5cf`. The SDK manifests include the new modules and updated worker handoff. This round leaves installed toolchains and OS images unchanged.

| Area | Verified behavior | Boundary |
| --- | --- | --- |
| L2 | The [collection contract](../TEZZC/docs/LANGUAGE_COLLECTIONS.md) tracks returns, retained borrows and invalidations through reordered arguments, generic helpers, mutually recursive functions and deferred calls. NN workers keep stable storage through join. | Parameters from position 64 share a bit. Unknown call targets are conservative. Unsafe pointer tricks and incorrect foreign annotations remain outside the proof. |
| L4 | [Automatic TEZX vectorization](../TEZZ/tests/optimizer_t1/README.md) recognizes integer map kernels and checks CPU capability, length and overlap before packed operations. QEMU traces covered both SSE2 profiles. | Opt in on systems with SIMD context support. The scalar implementation handles unsupported shapes and tails. |
| L7 | [Mixed-script labels](TEZZTEXT.md) use whole-cluster font selection, contextual Arabic forms, bidirectional runs and caret affinities. The supplementary atlas adds 333 glyphs in two weights. | Complex mark placement, full bidi, Indic scripts, CJK and emoji still need a host provider. |
| L8 | [Native widgets](TEZZKIT.md) cover fields, menus, dialogs and virtual list and table controls with stable keys. The widget regression checks a crop. The panel examples draw whole frames. | Offscreen SDK coverage. Desktop integration, clipboard, drag and drop and assistive technology remain open. |
| L9 | [TezzState](TEZZSTATE.md) passed cycle rollback, stale revisions, reentrancy, retries, unsubscribe and a 32-deep dependency chain. [Reactive panel](../TEZZ/examples/dx/reactive_panel.tn) binds control state and acknowledges presentation. | One UI owner, 32 integer fields, 32 observers and four derived operations per store. |

### Test record

- T2 passed 1,271 cross-target checks and 262 focused checks with the full pass matrix on eight fixtures. T3 passed 484 differential checks across 44 cases. The SDK inventory covered 382 imports and 13 calls.
- The focused regression run passed 448 checks with no skips. Hosted T4 passed 32 executions and 46 expected rejections. The first parallel T4 guest run expired at the panel test. The unchanged suite ran separately with 110 differential checks, 56 expected rejections and 98 successful guest launches. Both panel examples passed 12 additional launches with unchanged limits. The execution margin under concurrent load still needs attention.
- All 20 backend workloads passed five measured trials after warmup. In the 1,023-element in-place integer workload, the vector path grew RX from 1,887 to 2,064 bytes. On a physical Intel Core i5-12400F, the Windows x64 package passed 46 executions. The native WSL2 timing harness ran five TEZX payloads with matching hashes, one warmup and 15 measured trials each. The median of 1,024 calls fell from 2,424,417 ns to 271,481 ns for the stream workload. The mixed correctness workload changed from 243,821 to 227,158 ns. These are CPU measurements in a Linux harness, with the TEZZOS kernel excluded.
- The independent [Gemini review and next assignment](GEMINI_NEXT_WEB85_91.md) records the host evidence and missing live-browser checks. OS integration remains separate.

**Next work** · L10 TezzUI can build on the tested imperative controls and bindings. Preserve keyboard focus and selection across keyed reorder, add broader script coverage and measure panel rendering under load before expanding the desktop integration.

## L10 and L11 integration

Tested compiler SHA-256 `45e78f8d3b74a2ae87195a1106777782021d42516bc361d37797cc4f0fbc0f1d`. These are language and SDK results. No installed application or OS was replaced.

- [TezzUI](TEZZUI.md) composes up to 128 visible controls, supports complete page replacement without inherited clicks, and retains keyed focus through layout changes. [Scene navigation](../TEZZ/lib/gui/scene.tn) tracks dynamic model dependencies and 16 pages of history. Failed presentations retry without losing intervening edits.
- The [software renderer](../TEZZ/lib/gui/render.tn) schedules dirty 64×64 tiles, skips controls outside the clip and estimates a cooperative work budget. The [glass example](../TEZZ/examples/dx/glass_scene.tn) repaints one of two tiles after Play and restores the underlying pixels when the animation reverses. The host supplies timing and display capabilities. Physical presentation, GPU acceleration and device power transitions still need OS qualification.
- [TezzText](TEZZTEXT.md) now has 690 supplemental glyphs, additional joining forms and mark positioning. Full bidi, arbitrary mark stacks, Indic, CJK and emoji still require a more capable provider.
- The compiler preserves view identity through reborrowing, fixed comprehensions, iteration and helper calls returning a dereferenced local address. Tile submission rejects overlapping surface memory and overflowing destination spans. Unsafe storage provenance and foreign contracts still require review.

### Verification

The full T2 gate passed 1,425 checks and a separate full-pass matrix passed 448 checks on 14 selected fixtures. T3 passed 484 differential checks. The inventory verified 389 imports and 13 calls. Hosted T4 passed 38 executions and 46 expected rejections. Portable T4 passed 110 differential checks, 56 expected rejections and 118 launches in the QEMU SDK guest. The focused regression suites passed 458 checks without skips.

On the Intel Core i5-12400F, 72 Windows x64 executions passed, including 24 benchmark launches and full-frame pixel checks through 3840×2160. The [scene workload](../benchmarks/gui/scene_updates.tn) committed 10,000 changes to ten fields. Only one field affected the visible scene. Both policies displayed 1,000 changes. Eleven measured pairs after warmup gave median process times of 289.2032 ms with forced composition and 51.4642 ms with dependency tracking. These timings include process startup and exclude pixel rasterization and display presentation.

## L12 and L13 integration

The [host window](../TEZZ/examples/dx/gallery_window.tn) and [20-frame portable tour](../TEZZ/examples/dx/component_gallery.tn) share a single UI owner. The sample exercises an editable playlist, a keyed table, a scrollable outline, an output picker and a transfer with conflict handling. The [action controls](TEZZACTIONS.md) bind transfer commands to the displayed generation and phase. The sample simulates media and transfer jobs. Privileged decisions, system accessibility integration and device services remain outside the component package.

The [presentation adapter](../TEZZ/lib/gui/acceleration.tn) submits completed backing pixels. It counts a host's automatic software fallback once, retries a failed hardware call in software and preserves the UI model. Device provisioning and real cleanup belong to the platform adapter. The portable tests inject failures without disconnecting physical hardware.

### Verification

The same x64 compiler hash as L10–L11 passed 1,469 T2 checks plus 128 focused pass combinations. T3 passed 484 differential checks. The inventory checked 394 imports and 13 calls. Hosted T4 passed 44 executions and 46 expected rejections. Portable T4 passed 110 differential checks, 56 expected rejections and 128 QEMU guest launches. The four new regression fixtures passed on all three regression backends. The Windows gallery also exited successfully after scripted keyboard input.

The [gallery comparison](../benchmarks/gui/gallery.py) matched all five 312 × 272 XRGB references. The median full conflict redraw was 8.004 ms across 13 repeated frames with 1,212,112 bytes of explicit model and drawing storage. The separate [1366 × 768 comparison](TEZZACCELERATION.md) matched all pixels in 13 frames on an Adreno X1-85. Both tests ran x64 processes on Windows ARM64. These timings exclude display scanout. The Intel workstation timed out over SSH before a new comparison was possible. Physical loss recovery, low-end CPU measurements and TEZZOS graphics integration remain open.

## L14 · Offline developer preview

Two assemblies produced identical Windows x64 archives. The private kit contains 467 inventoried files, including 394 verified library sources. The release candidate in `build/lang-devkit/release/` is independent of the installed SDK. The checksum covers the archive. The inventory pin covers its internal SHA256SUMS file.

| Item | SHA-256 |
|---|---|
| TezzNative-1.0.0-r6-l14-windows-x64.zip | `8b63fad536b440044f84bc9eeb65d379b35b1aac0564086469857b8f4b557ec8` |
| Inventory pin | `8d2cf138fd52779bd81d7fa293796c87f30b865a0c437a72785079ae35637466` |

The [qualification runner](../TEZZ/tests/sdk_l14/check.py) extracts the previous private r5 VM archive after checking its digest. It builds twice, tests through the Windows launcher in a separate temporary directory with invalid inherited SDK paths, and publishes the archive, checksum and report only after the checks succeed. Supply a fresh output path for each run.

~~~powershell
python -B TEZZ/tests/sdk_l14/check.py --tezzc build/lang-gallery/TEZZC/tezzc.exe --runtime-dir build/lang-gallery/TEZZC/bin --previous build/TEZZOS-SDK-K7/TEZZOS-SDK-1.0.0-r5-win-x64-VM.zip --out build/lang-devkit/recheck
~~~

- All five templates passed in the included QEMU guest. Console and threads returned 42. Service readiness and shutdown passed. Window and panel consumed their activation events. The panel image was 102,462 bytes. All five edited control bounds and captions matched between [live preview](SDK_PREVIEW.md) and guest. Keyboard traversal and activation changed playback state.
- A developer edit and declared resource survived r5 window migration to app version 0.2.0. The original tree matched its initial hashes. An unlisted resource stayed behind. The runner rejected inventory, SDK lock and binding changes.
- [Inspection](SDK_INSPECT.md) resolved a TEZX address against its paired source map, observed 42 at a hosted breakpoint and timed three native launches. Eight inspection and five preview tests passed against the extracted compiler. LSP resolved a definition, reported an unsaved error and cleared it on correction. All five Windows examples compiled. The four headless examples exited successfully. Interactive gallery behavior was last exercised in L12–L13.

**Next review** · Before L15, exercise virtual lists, multilingual editing, async media and task snapshots against the SDK's bounded providers. Confirm ownership, access grants, text input, accessibility and fallback behavior. A hosted debugger, a simulated service and unsigned drafts do not qualify live process debugging or signed installation. Pin TEZZC and repeat the release checks before distributing a public SDK. Preserve the previous installation and r5 archive.
