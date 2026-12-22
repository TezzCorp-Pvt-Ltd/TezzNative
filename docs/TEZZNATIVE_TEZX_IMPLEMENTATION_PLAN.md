# TezzNative and TEZX implementation plan

**22 December 2026 · T0–T10 verified for the private profile · T11 in private testing**

**Goal.** A developer should be able to write an application or service in TezzNative, test the same logic on a development machine, build a TEZX package, and know exactly which features the target supports. The first proof will be a Calculator, a background Reminder and a text search worker built from clean projects.

**Sequence.** Complete the language and private SDK work in T0–T10, then review the evidence before resuming TEZZOS development. T11–T12 cover OS integration and acceptance. The [T0 report](TEZX_FEATURE_MATRIX.md) and [feature matrix](TEZX_FEATURE_MATRIX.csv) establish the baseline for T1.

[Phase order](#phase-order) · [First work package](#t0-inventory-and-baselines) · [OS handoff](#decision-to-resume-os-work) · [Dell tests](#performance-and-recovery-checks) · [Progress record](#progress-record)

## Architecture to preserve

Keep **Option B**. The TEZZOS kernel stays ELF64. Native x86-64 applications and services use static, position-independent TEZX images inside signed TEZ2 `.tez` packages. Preserve TEZ1 compatibility, native TEZZFS, per-user permissions, publisher grants, signed Settings updates and A/B recovery. Keep the resident Calculator and Classic Notes available while replacements qualify.

The current [OS build](../TEZZ-OS/build.ps1) has distinct compilation paths for the kernel, desktop, drivers and native apps. A TEZX optimization can help a packaged application. Its effect on a desktop frame, a filesystem flush or an SSH reply depends on which code actually ran. Trace that path before attributing a slowdown to the language.

| Layer | Responsibility | Proof required |
| --- | --- | --- |
| Language and front end | Types, ownership, errors, modules, generic specialization and source diagnostics | Same portable program has the same defined meaning across supported targets |
| Intermediate representation (IR) and optimizer | Preserve that meaning while simplifying work | Verified IR and matching observable results before and after each pass |
| Machine code and image | Instruction selection, layout, calling convention, symbols and executable format | Independent output checks, target execution and useful rejections |
| Runtime and libraries | Memory, tasks, streams, text, collections and application APIs | Bounded resource use, correct failure handling and clean shutdown |
| SDK and operating system | Service versions, permissions, storage, networking, windows and devices | A permitted operation succeeds on the intended host and a denied operation has no side effects |

### One language with four usage profiles

Profiles describe library dependencies and available operations. They share syntax, types and diagnostics. A build profile never confers OS privileges.

| Profile | Intended use | Boundary |
| --- | --- | --- |
| Core | Portable algorithms, parsers, numeric work and data structures | Explicit allocation and failure contracts. No implicit OS dependency |
| System | Freestanding kernel, runtime and driver development | Reviewed unsafe access, target layout, interrupt and hardware rules |
| Application | Isolated tools, applications and services | Typed requests to permission-checked OS providers |
| GUI | Interactive desktop applications | Application profile plus windows, text, accessibility and presentation |

Use the language comparisons as design criteria. Take explicit resource costs and layout from the C and Zig discussion, deterministic cleanup from C++, ownership and thread-transfer checks from Rust, async ergonomics from C# and Swift, cancellation and networking from Go, and quick feedback from Python tooling. Each feature needs a TezzNative use case and a test. Keep deterministic cleanup usable without mandatory garbage collection.

## Baseline and gaps

Use the [language stability policy](STABILITY.md), [core language roadmap](CORE_LANGUAGE_IMPLEMENTATION_PLAN.md), [remaining work](CORE_LANGUAGE_REMAINING_PHASES.md), [platform matrix](PLATFORM_SUPPORT.md) and [native backend guide](NATIVE_BACKEND.md) together. The companion checkout at `TEZZ-OS/` contains the [TEZX roadmap](../TEZZ-OS/docs/TEZX_IMPLEMENTATION_PLAN.md), [private SDK guide](../TEZZ-OS/docs/tezx/N10-sdk.md), [Build 100 review](../TEZZ-OS/docs/tezx/N10.md) and [performance discussion](../TEZZ-OS/docs/discussion.md).

| Area | Starting evidence | Gap to close |
| --- | --- | --- |
| Language coverage | The shared language documents generics, trait bounds, associated types, borrowed dispatch, classes, closures, typed results and scoped ownership | Verify real TEZX execution, cleanup, layout and diagnostics for each combination. Resolve conflicting documentation with reproducible fixtures |
| TEZX declarations | The [front end](../TEZZC/src/main.c) checks imported and unused declarations too. It accepts up to 32 integer, Boolean or ordinary pointer arguments and scalar or void results | Float and by-value aggregate signatures, async declarations and broader module reuse need work. Continue rejecting arbitrary host imports, external globals and privileged GPU code in apps |
| Code generation | [Shared IR](../TEZZC/src/ir.c) already has optimization passes. TEZX takes a separate path to its [x64 emitter](../TEZZC/src/ir_x64_tezx.c). [N3](../TEZZ-OS/docs/tezx/N3.md) has opt-in optimizations and a scalar reference | Prove shared passes individually. Check floating-point operations, register pressure, indirect calls, source maps and CPU fallback |
| Runtime | Hosted tasks, actors and scoped cleanup exist. Raw pointer lifetimes and native handle aliases still require care. The [N6 guest](../TEZZ-OS/docs/tezx/N6.md) has a bounded child thread and async I/O surface | Specify what can cross a task boundary, how cancellation releases resources and which host features can run in an isolated app |
| SDK and GUI | Build 100 admits Calculator, Reminder and Text Find. The [private GUI binding](../TEZZ-OS/sdk/v1/os/gui.tn) has two item kinds and a 32-item frame limit | One native app window, two supervised services and one concurrent child thread per native process. Picking a path grants no file handle. Apps have a fixed HTTPS resource and lack native audio, video and 3D streams |
| Release | **N10 HOLD**. Signed OS recovery passed in the VM. Warm directory reads passed on the Dell | SSH tail latency, Notes frame time and packaged launch cost remain open. Matched ELF64 versus TEZX speed, sustained physical transfers and automatic app rollback remain unproven |

**Compatibility rule.** Build 100 expects TEZX image 1.0 and user ABI 1.0 exactly. Keep its launch record and service baseline, probe optional service operations individually and report unavailable features. The N10 SDK guide takes precedence over the draft service and signature settings in [the field tables](../TEZZ-OS/docs/tezx/contract-v1.json). Separate internal compiler calling conventions from published ABI changes. For an incompatible change, specify a new version, reader compatibility, rejection behavior, migration and rollback before emitting it by default.

## Phase order

| Phase | Deliverable | Depends on |
| --- | --- | --- |
| [T0](#t0-inventory-and-baselines) | Evidence matrix and reproducible baseline | Current compiler and private SDK |
| [T1](#t1-shared-compiler-and-optimizer) | Shared IR validation and controlled optimization | T0 |
| [T2](#t2-tezx-language-and-calling-conventions) | TEZX language, module and calling-convention parity | T1 |
| [T3](#t3-memory-safety-and-core-libraries) | Ownership, memory and core library guarantees | T1 and T2 layouts |
| [T4](#t4-concurrency-and-async-runtime) | Concurrency and async runtime | T2–T3 |
| [T5](#t5-files-processes-and-interprocess-communication) | Portable files, processes and IPC | T3–T4 |
| [T6](#t6-networking-and-streaming) | Network and streaming APIs | T4–T5 |
| [T7](#t7-portable-gui-and-rendering) | Portable GUI and rendering tests | T3–T5 |
| [T8](#t8-media-graphics-and-systems-programming) | Media, graphics and systems programming support | T2–T5 and T7 surface contracts |
| [T9](#t9-libraries-packages-and-services) | Libraries, packages, services and private SDK | T2–T8 |
| [T10](#t10-developer-tools-and-language-readiness-review) | Developer tools and language readiness review | T0–T9 |
| [T11](#t11-tezzos-integration-and-app-migration) | TEZZOS providers and staged app migration | T10 decision and applicable OS prerequisites |
| [T12](#t12-integrated-qualification-and-release-decision) | Integrated qualification and release decision | T11 and physical evidence |

Run T6 and T7 in parallel after the stream and event contracts settle. Start test tooling in T0 and extend it with every phase. During T0–T10, use hosted implementations, disposable test providers, offline fixtures and existing unchanged guests. Record any missing OS provider as an explicit integration dependency. Keep changes to the live desktop, kernel, storage drivers and installer for the OS work.

Build 100 accepts only its pinned examples. Recheck those packages on the existing preview. Use a disposable test guest built with the existing private-grant mechanism for newly signed examples. Never count a raw console run as proof of an installed desktop app.

## T0 Inventory and baselines

**Verified on 21 December 2026.** The [audit](TEZX_FEATURE_MATRIX.md) records 262 checks across 25 families. Both compiler builds reproduced all three priority gaps. See the [T1 handoff](TEZX_FEATURE_MATRIX.md#t1-handoff) for the first decisions. Hardware and release qualification remain open.

**First work package.** Establish what actually builds and runs before adding syntax or changing a default.

1. Record both repository revisions, local modifications, compiler and SDK identities, target, flags, CPU features, dependencies and fixture hashes. Retain a reproducible scalar build and the current signed examples.
2. Create `docs/TEZX_FEATURE_MATRIX.md` and a companion `docs/TEZX_FEATURE_MATRIX.csv`. Give each row a feature ID, profile, target, compiler stage, runtime requirement, test path, expected result, actual result, diagnostic, evidence location, priority and next phase.
3. Use Windows x64 PE and Linux x64 ELF as primary hosted references. Track macOS Mach-O x64 and arm64, Windows and Linux arm64, Windows x86, Linux RISC-V and freestanding targets in their own support tiers. Distinguish cross-build, emulation and real hardware. Grade the raw console guest and installed TEZX desktop separately.
4. Populate rows for types and conversions, memory layout, generics and traits, error propagation, classes, closures, async, imports, IR instructions, linker behavior, optimizations, libraries, devices, tools and packaging. Include a known-good case, a boundary and a forbidden case per family.
5. Reuse the [conformance suite](CONFORMANCE.md), [TEZX lowering tests](../TEZZC/tests/tezx_lowering.c), [N3 differential tests](../TEZZ-OS/scratch/test_tezx_n3.py) and [26 N10 reader fixtures](../TEZZ-OS/docs/tezx/n10-sdk-fixtures-v1.json). Establish compile time, binary size, runtime, peak memory and output baselines.
6. Reproduce the three highest-value gaps first. Trace one float calculation through load, call and return. Trace a typed result containing an owned aggregate through cleanup. Compile a shared module with an unused host-only declaration and record precisely where target selection fails.

**Exit.** Every inventoried row has a status and an evidence reference or an explicit reason it could not run. The first three cases have reproducible outcomes. A second clean run reproduces the classifications. Existing failures are distinguished from newly introduced regressions.

| Status | Meaning |
| --- | --- |
| Verified | Passed on the stated target and execution environment |
| Partial | A named subset passes, with the failing or unsupported boundary recorded |
| Missing | A required behavior fails a reproducible test or lacks an implementation |
| Restricted by design | Policy or target rules exclude it and a negative test confirms the rejection |
| Unverified | Documentation, a successful cross-build or a simulated provider is the only evidence for the claimed environment |

## T1 Shared compiler and optimizer

**Verified offline on 21 December 2026.** The [T1 report](TEZX_T1_OPTIMIZER.md) covers the seven shared passes, scalar reference, target checks, regressions and measured costs. TEZX keeps its scalar default. The [raw results](../TEZZ/tests/optimizer_t1/results.json) include the independent checks and timing samples.

- Define integer overflow and shift semantics, evaluation order, pointer aliasing, cleanup, service effects, volatile operations, atomic ordering and floating-point rules before optimizing them.
- Keep parsing, type checking and target-independent lowering shared. Describe data layout, calling conventions and CPU features per target. Keep PE, ELF, Mach-O and TEZX image writers separate.
- Validate IR before and after transformations. Preserve entry points, worker roots, module initialization order, service calls, side effects, error paths and debug ranges.
- Trial folding, promotion, copy propagation, redundant-expression removal, dead-code elimination, loop-invariant motion and small-function inlining one pass at a time. Measure register allocation, spills, scheduling, branch layout, loop unrolling and guarded SIMD separately.
- Keep a scalar reference and per-pass switches. Evaluate escape analysis, profile-guided and link-time optimization only after representative benchmarks exist. Record the benefit, compile cost and code growth of each experiment.

**Exit.** Compare each enabled mode with an independent expected result and the scalar path across seeded cases, boundary values, disabled CPU features and malformed IR. Require identical defined results, diagnostics where applicable, preserved debug locations and an explanation for every material regression. A failed optimization stays disabled.

## T2 TEZX language and calling conventions

**Verified for x86-64.** The [T2 report](TEZX_T2_ABI.md) specifies the internal calling convention and records the PE, ELF, TEZX and legacy loader checks. The public TEZX 1.0 contract stays unchanged.

- Implement missing `f32` and `f64` constants, loads, stores, arithmetic, conversions, comparisons, calls, returns and formatting. Cover NaN, infinity, signed zero, rounding and the defined out-of-range behavior.
- Specify structure, array, enum and tagged-result layout, alignment, padding, argument passing, nested values and returns. Exercise register exhaustion, stack arguments and nested calls against the [C ABI reference](C_ABI.md) where interoperability applies.
- Verify generic specialization, trait dispatch, classes, virtual methods, closures and captures, function pointers, typed errors and module initialization. Add missing lowering only where the T0 evidence requires it.
- Select portable modules and explicit target providers before ABI checking. Keep diagnostics for reachable unsupported calls, unsafe host declarations and invalid entry points. Give each error a source location and a supported alternative.

**Exit.** Portable fixtures agree across PE, ELF and TEZX for values, memory layout where promised, cleanup order and failure behavior. Test maximum arity and one beyond it, bad indirect signatures and disallowed imports. Old images still validate and run. A new ABI stays experimental until a compatible loader is tested.

## T3 Memory safety and core libraries

**Verified for the x86-64 safe profile.** The [T3 report](TEZX_T3_MEMORY.md) records ownership checks, failure injection, portable libraries and guest results. Hosted suspension tests cover cooperative cleanup. The T4 provider adds guest suspension coverage.

- Extend [scoped ownership](DEVELOPER_EXPERIENCE.md) and [error cleanup](../TEZZC/docs/LANGUAGE_ERRORS_AND_CLEANUP.md) through nested owners, active result variants, early exits, callbacks and suspension. Define transfer, borrowing, sharing and close-once rules for native handles and mapped buffers.
- Provide checked sizes and 64-bit lengths, bounded collections, allocator choice, arenas, explicit allocation failure and leak diagnostics. Keep unsafe pointers and system operations visible at review boundaries.
- Reconcile the [standard library inventory](STDLIB_INVENTORY.md) with TEZX. Prioritize strings, UTF-8, Unicode boundaries, math, collections, parsing, formatting, time, localization and JSON. Assign regex, XML, compression, database access and established cryptographic providers to a tested implementation, target adapter or documented later extension.

**Exit.** Compile-time tests reject use after move, invalid escapes and unsafe cross-task captures covered by the safe profile. Inject allocation failure and early return at every ownership transition. Require no double close, leaked handle, partially published result or unbounded allocation. Run Unicode and malformed-input fixtures.

## T4 Concurrency and async runtime

**Verified for the bounded x86-64 profile.** The [T4 report](TEZX_T4_CONCURRENCY.md) covers the eight-slot cooperative TEZX scheduler, portable pools, supervision, atomic operations and threaded host tests. The SDK guest still runs supplied applications on the boot CPU. Application multicore scaling remains unverified.

- Reconcile [task semantics](../TEZZC/docs/LANGUAGE_CONCURRENCY.md) and [actor supervision](ACTOR_RUNTIME.md) with the TEZX execution model. Lower async functions to resumable work with explicit lifetime, completion and cancellation rules.
- Define safe transfer and shared-read rules, atomics and fences. Provide bounded pools, queues, futures, locks, events, timeouts, cancellation, task groups and a GUI-thread dispatcher. Propagate errors and release resources after interruption.
- Exercise a single worker, simultaneous workers and a provider with no thread support. Expose scheduling gaps, queue depth, lock hold time, task identity and memory use. Keep input, network, audio and background work independently measurable.

**Exit.** Run deterministic concurrency fixtures and randomized interleavings on 1, 2 and 4 virtual CPUs where supported. Check ordering, worker death, blocked I/O, cancellation, queue saturation, shutdown and repeated create/join cycles. Report unsupported parallelism explicitly. The existing one-child guest cannot establish general multicore scalability.

## T5 Files, processes and interprocess communication

**Verified for the bounded x86-64 profile.** The [T5 report](TEZX_T5_IO.md) covers 704 differential checks, 44 guest launches and an independently verified dense Windows copy above 2 GiB. File grants, restart, process launch and IPC use disposable providers. Live TEZZFS, USB and kernel adapters remain T11 work.

- Define typed streams with 64-bit offsets, partial reads and writes, async completion, cancellation and durability. Add directory iteration, metadata, paths, temporary files, seek, sparse files and mappings where supported.
- Give the file picker a revocable handle with explicit rights. Define separate rules for read, create, replace and directory access. Bind grants to the requesting identity and detect stale or replaced media.
- Specify process launch, arguments, environment, standard streams, exit status, timers, pipes, messages and bounded shared memory. Model process and service failures with a disposable provider.
- Test safe same-volume rename, copy across volumes, Trash, restore and permanent deletion. Stage a cross-volume move, verify and commit the destination, then remove the source. Report both copies if source removal fails. Preserve open readers and provide progress and cancellation.

**Exit.** Test empty, single-byte, unaligned, fragmented, above-2-GiB and sparse above-4-GiB cases. Inject short I/O, media removal, cancellation, conflict, full disk, restart and revoked access. Require correct bytes, source preservation on failed copy, no partial final name and bounded buffers. Reserve physical TEZZFS and USB changes for T11.

## T6 Networking and streaming

**Verified for the bounded SDK profile.** The [T6 report](TEZX_T6_NETWORKING.md) covers 456 differential checks, 26 guest runs and 200 hosted loopback cases. TEZX runs the portable policy, framing and transfer logic. Live sockets and TLS were tested on hosts. The Build 100 preview endpoint remains fixed.

- Provide target-aware name resolution, IPv4 and IPv6 endpoint types, TCP, UDP, HTTP(S), redirects, WebSockets, streaming bodies, timeouts, cancellation and bounded queues. Distinguish required operations from optional protocol versions such as HTTP/2 and HTTP/3.
- Follow the [network checks](NETWORK_RUNTIME_CHECKS.md) and [TLS guide](TLS.md). Use established TLS implementations with trust roots, hostname verification, certificate validity checks and explicit error handling. Check endpoint grants again on redirects and connection changes.
- Exercise browser downloads, interrupted file transfers and an interactive request alongside a bulk stream using controlled local servers. Expose timings for name resolution, connect, handshake, queueing, first byte and completion. Keep private preview access within its fixed HTTPS grant.

**Exit.** Verify fragmented responses, slow peers, redirects outside policy, untrusted certificates, wrong names, expiry, disconnect, cancellation and resume. Show bounded memory and timely interactive progress during bulk transfer. Grade physical SSH and Wi-Fi separately under B2–B3.

## T7 Portable GUI and rendering

**Pre-T8 extension verified.** [Liquid glass and HD fonts](TEZX_T7_GLASS.md) adds a native software material, animated controls, opacity and motion preferences, a portable antialiased face and a hosted fallback bridge. The expanded run covers 17 programs and eight reference configurations across the two panels. The installed desktop is unchanged.

**Verified offline on 21 December 2026.** The [T7 report](TEZX_T7_GUI.md) covers the portable window, editing, collection and frame contracts, hosted rendering and measurements. The [replay suite](../TEZZ/tests/gui_t7/README.md) compares four display configurations against independent layouts, accessibility trees and new engineering reference images. Native TEZZOS presentation and screen-reader integration remain open.

- Extend the [GUI foundation](GUI_CORE.md) and [GUI roadmap](TEZZNATIVE_GUI_IMPLEMENTATION_PLAN.md) through hosted and offscreen tests. Reuse existing Flex, Grid, TCSS, virtualization and localization where verified.
- Cover window lifecycle, multiple surfaces, sizing, focus, keyboard navigation, hit testing, pointer capture, drag and drop, menus, dialogs, clipboard and accessibility. Include lists, trees, tables, text editing, selections, undo, input methods and screen-reader semantics.
- Test font fallback, shaping, bidirectional text, grapheme-aware selection, Latin and Devanagari, high DPI, contrast, pixel alignment and reduced motion. Define retained surfaces, partial redraw, text caching, frame pacing, presentation feedback and bounded animation queues.
- Design versioned GUI operations that can exceed the current frame limit safely. Specify what an older provider does with unsupported controls and oversize frames.

**Exit.** Replay keyboard, pointer and text sequences at 1366 × 768, smaller windows and scaled displays. Compare layout bounds, focus order, accessibility trees and approved reference images. Measure CPU time, memory, input-to-submission and presentation separately. Keep the TEZZOS GUI rollout under B4–B5 after physical B3.

## T8 Media, graphics and systems programming

**Verified for the bounded profile.** The [T8 report](TEZX_T8_MEDIA.md) covers portable playback and conversion, cooperative frame work, graphics readback, DMA ownership and two firmware boots. It separates tested formats from unsupported codecs and hosted measurements from physical TEZZOS work.

| Track | Portable work | Qualification |
| --- | --- | --- |
| Audio | PCM buffers, streaming, resampling, seeking, cancellation, equalizer state, waveform data and route changes | Verify WAV and FLAC with independent PCM references. Test MP3 playback, preset smoothing, dry export, device change and zero allocation on real-time refill |
| Video | Demux, decode, timestamps, subtitle tracks, audio sync, seek, encode and export interfaces | Maintain a per-container, codec, profile, resolution and direction matrix. Compare reference frames and audio, long files, corrupt input, reordered frames and variable frame rates |
| Graphics | Distinguish software rendering, cursor, blit, 3D and video acceleration. Define buffers, fences, limits, reset and fallback | Require equivalent output within declared tolerances, bounded queues, timeout recovery and separate evidence for each accelerated path |
| System | Audit freestanding layout, volatile MMIO, interrupt entry, atomic ordering, DMA ownership, cache barriers, SIMD, intrinsics and narrowly scoped assembly | Use [hardware contracts](../TEZZC/runtime/hardware/README.md), emulators and C reference fixtures. Track actual interrupt delivery separately from interrupt masking |

**Exit.** Publish the tested matrix including unsupported formats and fallback costs. Exercise feature-disabled hosts, software paths, low memory and device-loss simulation. Review dependencies and licenses before distribution. Replace a C driver or codec only after equivalent behavior, safety, timing and physical results are available. Native device integration belongs to T11.

## T9 Libraries, packages and services

**Verified for the private SDK.** The [T9 report](TEZX_T9_PACKAGES.md) covers reproducible static libraries, provider contracts, three signed examples and disposable lifecycle tests. All [nine suites](../TEZZ/tests/packages_t9/README.md) passed, including 100 image comparisons and 378 storage interruptions. Physical desktop execution remains open.

- Build reusable static libraries with explicit dependencies, stable exported types, versioned bindings and reproducible manifests. Keep host C and Python bridges in their supported profiles. Record whether shared libraries are justified by measured duplication, update cost or memory pressure.
- Define a provider contract for each OS operation. Include required service versions, permissions, input sizes, output ownership, cancellation, error mapping and behavior when unavailable. Verify target OS version, minimum build and publisher policy independently.
- Cross-build the three private examples using the SDK. Test install, upgrade, service start and stop, optional login, restart limits, explicit rollback and removal in compatible disposable environments. Design third-party grants for D7 and distribution for D8.
- Keep the [package trust policy](PACKAGE_TRUST.md) in view. Validate package structure, identity, code and resource digests before use. Keep private signing material outside fixtures and logs.

**Exit.** Compiler, SDK and loader readers agree on all 26 existing fixtures and new boundary cases. Verify the current 8 MiB file, 16 MiB mapped span, 64 KiB guarded user stack and 32 MiB package limits. Reject incompatible versions, tampering, unknown publishers, excess rights and malformed resources cleanly. Record the difference between owner-initiated and automatic rollback.

## T10 Developer tools and language readiness review

**Verified for the private SDK.** The [T10 report](TEZX_T10_DEVELOPER_TOOLS.md)
and [clean-host guide](../TEZZ/tests/developer_t10/sdk/README.md) cover six
templates, compiler diagnostics, developer tools and independent Windows and
Linux replays. All 26 cross-host digests matched. See the report for five
existing regression failures outside this profile and remaining OS work.

- Make compiler diagnostics, documentation, editor completion, hover and navigation aware of the selected target and API version. Add examples and fixes for unsupported declarations, missing providers and permissions. Improve recovery after the first error.
- Package app, service, worker and library templates. Verify formatting, testing, dependency locking, build, inspection, symbol generation, packaging and installation from a clean SDK. Record deterministic outputs separately from signatures and timestamps.
- Provide source-level stack traces, breakpoints where supported, profiling by function and task, allocation and leak reports, scheduler traces and a GUI layout and frame inspector. Preserve source mapping after optimization. Redact account details, credentials and personal paths from shared traces.
- Test incremental builds against clean builds. Invalidate caches on changes to sources, transitive dependencies, toolchain, ABI, target, CPU features and flags. Track cold and warm build time, memory and output size.
- Document the path to running the compiler, editor, debugger and package tools on TEZZOS itself. Identify filesystem, process, memory and library dependencies. Track compiler self-hosting separately from running a cross-built compiler on TEZZOS.

**Exit.** A developer using a clean host can create, test, cross-build, diagnose a deliberate fault, package and inspect an app and service using the guide alone. Reproduce the workflow on Windows and Linux. Record other targets at their actual support level. Apply the [developer experience](DEVELOPER_EXPERIENCE.md), [stability](LANGUAGE_STABILITY_IMPLEMENTATION_PLAN.md) and [release engineering](RELEASE_ENGINEERING.md) checks.

## Decision to resume OS work

**Ready for OS integration** for Calculator, Reminder and Text Find. The
[decision and evidence](TEZX_T10_DEVELOPER_TOOLS.md) apply to private
pilots. Keep Classic Notes and the resident Calculator selected. General
SDK distribution, a change of defaults and a public release require their
own reviews.

- [x] **Coverage.** The [three pilots](TEZX_T10_DEVELOPER_TOOLS.md#reproducibility-and-installation) cross-build on the selected hosts. Each has a private desktop or service test.
- [x] **Correctness.** Scalar and optimized runs preserve defined results and fault locations. [Regression evidence](../TEZZ/tests/developer_t10/results.json) records the T9 comparison and exclusions.
- [x] **SDK.** [Clean replays](../TEZZ/tests/developer_t10/check.py) exercise the console restrictions, simulated providers, package and install checks. Separate disposable desktop guests exercise private grants.
- [x] **Performance.** [Timing and memory](../TEZZ/tests/developer_t10/cache/README.md) include alternating compiler comparisons, cold costs and follow-up measurements. Physical performance remains open.
- [x] **Integration scope.** The [pilot boundaries](TEZX_T10_DEVELOPER_TOOLS.md#t11-boundaries-and-ownership) name each owner, missing operation, test and fallback.

If a required language feature fails on replay, return to **Hold for language work** and address it in its T phase. A correct portable contract that needs a kernel operation becomes a named T11 task. Neither decision clears N10, B3, B8 or D7.

## T11 TEZZOS integration and app migration

**Decision on 22 December 2026.** The [private integration report](TEZX_T11_INTEGRATION.md) covers the opt-in desktop, app migration decisions, Build 100 Dell measurements and combined guest checks. Keep the existing defaults. The physical B3 latency gate remains open.

Follow the [pre-D7 plan](../TEZZ-OS/docs/PRE_D7_UPGRADE_PLAN.md) and [daily-use roadmap](../TEZZ-OS/docs/DAILY_USE_ROADMAP.md). Keep the signed SSD installation and user data intact. Prefer a compatible private Settings update. Document any boot or storage migration separately before changing installed systems.

1. **Recheck B0–B2 and complete physical B3.** Reproduce the baseline, instrument scheduling, networking, storage and launch, then resolve measured blockers. Run the tests below before the desktop redesign.
2. **B4.** Connect the portable GUI to real TEZZOS window, text, input, clipboard, file-grant and presentation providers. Integrate task scheduling, IPC and bounded I/O. Verify process isolation, termination and cleanup.
3. **B5–B6.** Keep the existing taskbar groups and add the center pill for running third-party apps. Test responsiveness, animation, accessibility, user folders, built-in apps, shortcuts, file associations, default handlers and safe unknown-file behavior.
4. **B7.** Connect Video, Music EQ, audio routing and supported acceleration paths. Check Bluetooth discovery, pairing and sustained headset audio separately when hardware is available. Keep software and built-in speaker fallbacks.
5. **Private migration.** Move one app at a time behind a reversible selection. Require feature parity, correct permissions, crash containment, performance evidence, preservation of user data and a known working fallback before changing a default.

| Order | Candidate | Minimum user-visible proof |
| --- | --- | --- |
| 1 | Calculator, Reminder | Six times seven returns 42. Launch, resize, close, restart and optional service login behave correctly |
| 2 | Text Find and Notes | Unicode search, edit, undo, save, reopen and worker failure recovery preserve the document |
| 3 | Files | Direct USB open, large copy, move, Trash, restore, cancel and cold remount preserve data |
| 4 | Music and Video | Playback, EQ, seeking, subtitles, export and route changes remain responsive during concurrent I/O |
| 5 | Browser, Terminal and SSH client | Test scoped HTTPS, HTML, CSS and JavaScript with versioned fixtures, isolated workers, interactive sessions and verified file transfer |
| 6 | Task Manager, Settings and developer tools | Movable process views show real workers and resource use. Updates recover safely. Build and debug a sample locally once the toolchain runs on TEZZOS |

**Exit.** Each integrated provider has positive, denied, unavailable and interrupted-operation tests. Record each app as private preview, accepted default or deferred with its dependency. Repeat B1–B3 on the combined candidate before B8.

## T12 Integrated qualification and release decision

- Compare like-for-like workloads. For a TEZX versus ELF64 experiment, hold source, algorithms, optimization, runtime, security checks, isolation, input and hardware constant. If equivalent execution is unavailable, leave the format comparison unmeasured.
- Verify updates on disposable signed A/B images before supervised hardware testing. Exercise truncated writes, invalid packages, failed first boot, retry, manual rollback, preserved TEZZFS data and protected regions. Check automatic unhealthy-app recovery separately from OS rollback.
- Check the signed update and standalone EFI sizes against the existing 6,291,456-byte limits. Build 100 used 5,702,568 and 5,734,400 bytes respectively. Keep application resources out of the boot image where the existing installation contract permits.
- Publish a private engineering report with test identities, individual results, failed cases, known limitations, reproducible inputs, rollback instructions and a release or hold recommendation.

**Exit.** B8 reviews the integrated evidence. D7 also requires D3, D5 and D6.1–D6.5 acceptance. D7 owns the public app and service SDK, D8 owns package distribution and TezzStore, and D9 owns daily-use release checks. Keep the private publisher policy until the appropriate release review.

## Performance and recovery checks

Use the [N10 Dell trials](../TEZZ-OS/docs/tezx/n10-dell.csv), [launch study](../TEZZ-OS/docs/tezx/n10-runtime.md), [recovery record](../TEZZ-OS/docs/tezx/n10-recovery.md) and [B0–B2 work](../TEZZ-OS/docs/PRE_D7_PERFORMANCE.md) as historical evidence. Reproduce a matched baseline for each new candidate.

### First three investigations

| Workload | Build 100 evidence | What to measure next |
| --- | --- | --- |
| SSH latency on the Dell | Pooled reply p50 / p95 / p99 of 17.592 / 131.483 / 143.327 ms. Worst reply 1,520.291 ms. All 3,884 submitted probes returned, with 7,116 of 11,000 deadlines skipped | Correlate client round trips by request ID with server queue, scheduler wake-up, SSH processing, TCP and Wi-Fi retries. Compare PTY, pipe, lookup and export loads. Compare wired networking where available |
| Notes timing in QEMU | Classic p95 / p99 of 23.196 / 36.489 ms. Preview 23.126 / 36.096 ms. Both exceeded the 60 Hz budget | Separate input dispatch, search, worker IPC, layout, glyph work, paint, composition, submission and display. Compare cached text and partial redraw with identical documents |
| Calculator launch in QEMU | Warm median 164.034 ms resident and 550.147 ms packaged. Packaged peak increase 1,020 KiB. Text Find also took 548.301 ms warm | Measure package lookup, signature and policy checks, mapping, allocation, initialization, first paint and first usable input. Test any cache against replacement, key revocation, permissions and rollback. Retain signature verification |

The resident Calculator already has a window. These launch measurements include different work. Both Notes paths missed their budget, and the dominant SSH delay remains unexplained. Treat compiler speed, runtime costs and device latency as separate hypotheses.

### Proposed acceptance checks from B3 and B7

Run at least three matched trials per workload, with cold and warm results separated. Use the same fixture, build settings, power mode and measured refresh rate. Record client and server durations on their own monotonic clocks. Grade each trial individually and report p50, p95, p99, maximum, skipped samples, failures, memory, CPU, throughput and instrumentation cost.

| Check | Procedure and threshold |
| --- | --- |
| Directory reads | Warm Home ≤24 KiB and each tested child ≤56 KiB with no lookup writes or flushes. Historical reads were 20 / 24 / 24 KiB for Home / Documents / Downloads. Measure latency separately |
| SSH | At least 1,000 scheduled probes per scenario per trial. Idle p95 / p99 ≤25 / 50 ms and mixed ≤50 / 100 ms. Report missed deadlines and replies over 100 ms. Resolve recurring stalls, lost replies and session hangs |
| Local copies | Use disposable 8 MiB, 256 MiB and above-2-GiB files on SSD-to-SSD and USB-to-SSD paths. Include many small files, sync, cold remount and byte verification. Investigate any median regression above 5% |
| SFTP | Stage 8 MiB, then 256 MiB, then 2,049 MiB + 143 bytes each way. Interrupt both directions separately, resume at verified 2 MiB checkpoints, check conflicts, low space and hash equality after cold boot. Only the 8 MiB round trip was verified on the Dell in N10 |
| Input and Music | At least 256 input batches per trial. At 60 Hz, arrival to frame submission p95 ≤16.7 ms and p99 ≤33.3 ms. Cancel feedback ≤100 ms. Zero lost transitions or audio underruns through final flush. Verify dry PCM equality for WAV and FLAC |
| Mixed workload | Play audio, select and export WAV or FLAC, type in Notes, drag a window and run two interactive SSH sessions with SFTP download. Repeat with upload, copy and emptying disposable Trash. Check bounded queues, fair writer access, cancellation and stage cleanup |
| Launch and shutdown | Three cold starts and 30 warm launches per app per boot. Measure first usable input and close separately. Include forced termination and check that memory, handles, windows and tasks return to baseline |
| Sustained rendering | Three 30-minute runs alone and under load with a fixed 1280 × 720 sprite scene at 60 Hz. Target ≥99% on-time submissions, bounded memory and no starvation. Qualify 3D separately |
| Video | Three 30-minute 720p30 trials, then 1080p30 independently. Target ≤0.1% dropped frames, p95 absolute audio/video offset ≤40 ms, zero underruns and the input budget above |

### File transfer experiment and further goals

Keep the existing 4 KiB TEZZFS blocks. The current Files step is up to 64 KiB and the USB driver can issue at most 28 KiB per command on the documented path. A 64 KiB request can split into 28 + 28 + 8 KiB. File length, application buffer, filesystem block and device request are independent quantities.

Start with a 64 KiB control and a 256 KiB application buffer grouping existing requests. Compare 128 KiB, 512 KiB, 1 MiB and 4 MiB where useful. Test one, two and four buffers under the same RAM budget. Increase driver request sizes only with separate evidence. Measure end-to-end speed through durability, peak memory, longest input stall and audio continuity. Keep the smallest configuration that meets the measured goal.

The following are **additional engineering goals** from the discussion. Evaluate them separately from the existing B3 criteria.

- Cached local lookup under 1 ms, same-volume single-item move or Trash under 10 ms and progress updates every 100 ms. Consider copy-on-write clones only after crash recovery and reference accounting are proven.
- Verified sequential copies at least 80% of measured storage-path throughput. Compare NTFS, ext4 or APFS only with matched storage, durability, cache and workload conditions.
- Idle SSH median under 10 ms, Notes search to presentation p95 under 16.67 ms, warm app launch under 150 ms, cold launch under 300 ms, Calculator interaction under 16 ms and close under 50 ms.

Use synthetic files and a regular account for supervised physical tests. Keep private documents, media, credentials and signing material out of reports. Remove only verified test artifacts. Record any missing device, time limit or skipped test as unverified.

## Progress record

Use a separate report per phase. Link it here when work starts. Each report should state the scope, revisions, target and environment, changes, positive and negative fixtures, raw results, performance comparison, open risks, rollback method and next decision. A phase can be **Planned**, **In progress**, **Blocked**, **Verified** or **Deferred**. Record why anything is deferred and which deliverables depend on it.

| Review | Responsible area | State | Decision |
| --- | --- | --- | --- |
| [T0](TEZX_FEATURE_MATRIX.md) | Compiler and test infrastructure | Verified | Keep scalar and signed baselines. Start T1 with independent expected results and IR validation |
| [T1](TEZX_T1_OPTIMIZER.md) | Shared compiler and optimizer | Verified | Keep TEZX shared passes opt-in and retain the scalar oracle. Carry forward the documented platform limits |
| [T2](TEZX_T2_ABI.md) | TEZX target backend | Verified | Preserve the x64 differential tests and the public 1.0 boundary. Carry value and cleanup rules into T3 |
| [T3](TEZX_T3_MEMORY.md) | Memory safety and core libraries | Verified | Keep the scoped lifetime checks, bounded storage and portable library fixtures. Require explicit providers for native resources |
| [T4](TEZX_T4_CONCURRENCY.md) | Concurrency and async runtime | Verified | Keep ownership checks across suspension, cancellation and shutdown. Require provider support for blocking and parallel work |
| [T5](TEZX_T5_IO.md) | Files, processes and IPC | Verified | Carry forward revocable picks, short I/O and bounded queues. Keep physical storage and process integration in T11 |
| [T6](TEZX_T6_NETWORKING.md) | Networking and streaming | Verified | Use bounded queues on workers. Keep live OS providers and physical network measurements separate |
| [T7](TEZX_T7_GUI.md) | Portable GUI, [glass and HD fonts](TEZX_T7_GLASS.md) | Verified offline | 544 differential checks, 34 guest runs, eight hosted configurations and Windows text shaping |
| T8 | Media, graphics and systems | Verified | [320 differential checks and 20 guest runs](TEZX_T8_MEDIA.md), four host GPU readbacks and two firmware boots. Keep existing codecs and drivers for T11. |
| [T9](TEZX_T9_PACKAGES.md) | Libraries, packages and services | Verified offline | Keep static linking and independent publisher grants. Carry the private package workflow into T10 |
| [T10](TEZX_T10_DEVELOPER_TOOLS.md) | Developer tools | Private SDK verified | Ready for OS integration within the private pilot scope |
| [T11](TEZX_T11_INTEGRATION.md) | TEZZOS integration and migration | Private preview | Guest Notes timing passed. Repeat B3 on the combined build and resolve the physical SSH stalls before changing defaults |
| [T12](TEZX_T12_QUALIFICATION.md) | Integrated qualification | Evaluated · Hold | Private Build 102 passed signed guest upgrade and recovery. Dell SSH tail latency and mixed input timing missed targets. Keep current defaults and D7 closed |

**Next after T12 review.** Follow the [qualification report](TEZX_T12_QUALIFICATION.md) and [remaining hardware checks](TEZX_T11_INTEGRATION.md#remaining-hardware-checks). Repeat the matched measurements on the candidate, address the input stalls and finish the physical transfer, audio and launch trials. Retain the T0 reproductions and repeat the portable suites as providers change.
