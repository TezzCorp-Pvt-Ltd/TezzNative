# T3 · Memory safety and portable core libraries

**Verified on 21 December 2026 for the x86-64 safe profile.** The compiler and private SDK passed 1,408 cross-target checks. All 22 runnable programs also ran twice in the unchanged TEZZOS SDK guest. Native handle and mapping tests use local providers. TEZX async execution, real device adapters and physical Dell testing remain outside this result.

[Requirements](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t3-memory-safety-and-core-libraries) · [Test guide](../TEZZ/tests/core_t3/README.md) · [Results and digests](../TEZZ/tests/core_t3/results.json) · [SDK inventory](STDLIB_INVENTORY.md#tezx-x64-and-portable-core)

## Ownership and failure behavior

[Semantic checks](../TEZZC/src/sema.c) track borrows into scoped storage through fields, arrays, casts and calls. [Flow analysis](../TEZZC/src/scoped_flow.c) checks pending access after evaluating an index, an assignment or another argument that may move the owner. The checks reject escaping borrows, moving a borrowed owner, sending a borrow to another task and suspending with an earlier argument borrowed. An `unsafe fn` cannot be stored as an ordinary callback. Use a checked wrapper with an explicit unsafe call. This tightens source compatibility.

The [cleanup rules](../TEZZC/docs/LANGUAGE_ERRORS_AND_CLEANUP.md#borrowing-scoped-storage) carry through nested records, arrays and the active variant of an owning `Result`. Move a complete owner to transfer responsibility. The [transaction fixture](../TEZZ/tests/core_t3/portable/transaction.tn) acquires three handles and three vectors, builds an array of owners and moves it into an indirect call. It forces each allocation to fail in turn and returns early at each of 11 checkpoints, including after an earlier argument has moved. It checks the exact reverse close order, zero live payloads, successful arena rewind and zero publication on failure. The successful path publishes 42 once.

[Resource tests and contracts](../TEZZ/tests/core_t3/memory/README.md) cover a fixed arena, a callback allocator, checked signed 64-bit sizes, bounded vectors, peak and live allocation counters, injected failure, opaque handles and mapped buffers. Vector growth counts old and new payloads against the budget and preserves the original contents on failure. A vector retains allocator state after moving or dropping its owner. The provider allocates one control block outside the payload budget. In an arena the control block uses the caller's buffer. Mapping consumes the handle. Close unmaps first and attempts the handle close even if unmapping fails. Repeat close does no more work.

**Limits.** Callers must preserve the backing storage, readable span lengths and callback context. Providers must follow the alignment, exclusivity and synchronous release contracts. Scoped owners and borrowed views have no cross-task sharing guarantee. Compiler checks cover the stated profile, with no general lifetime proof for raw pointers, reentrant callbacks or process-aborting traps.

## Portable libraries

Import individual [core modules](../TEZZ/lib/core.tn) from the private SDK. The root legacy manifest and lock record the package. Projects using `sdk_version` can import the modules directly.

| Component | Behavior exercised |
| --- | --- |
| [TEZX strings](../TEZZC/src/ir_x64_tezx.c) | `len` counts bytes up to NUL and returns zero on null. `strcmp` compares unsigned bytes with null below a valid empty string. The [Linux x64 emitter](../TEZZC/src/ir_codegen_elf.c) also checks null before reading. Both original T0 library failures now execute. |
| [core.text](../TEZZ/lib/core/text.tn) | Borrowed UTF-8 spans, scalar counts, grapheme boundaries and slices. The generated test checks all 766 Unicode 17 fixtures, including each cluster's byte range. Invalid encodings and out-of-range slices fail. |
| [core.json](../TEZZ/lib/core/json.tn) | Bounded syntax validation and token events with byte offsets. A malformed suffix prevents any callbacks. Cancellation stops delivery. Prior callback side effects belong to the caller. See [text and JSON limits](../TEZZ/tests/core_t3/text/README.md). |
| [core.memory](../TEZZ/lib/core/memory.tn) | Checked arithmetic, single-task allocation and ownership contracts described above. |
| [core.numbers](../TEZZ/lib/core/numbers.tn) | Signed integers including both 64-bit limits in bases 2–36, overflow and malformed input, integer square root and explicit decimal grouping for US, Indian and German conventions. |
| [core.calendar](../TEZZ/lib/core/calendar.tn) | Gregorian years 1–9999 and POSIX seconds with explicit offsets up to ±14 hours, leap days and invalid ranges. No system clock or time zone database is required. |

[Inventory probes](../TEZZ/tests/core_t3/inventory.py) checked 321 isolated SDK imports. 315 built and six gave expected target or retirement diagnostics. The compiler can omit unused definitions. Of 13 reachable call probes, three built and ten hit the expected provider boundaries. The inventory identifies remaining work for general allocation, regex, files, XML, compression, databases, clocks, localization, JSON conversion and cryptographic services.

## Test record

The working trees started from TezzNative `6f114ea6497e`, TEZZC `bf2ac5ff8516` and TEZZ-OS `0c03d9f39f18` with local T0–T2 work. The results file identifies the actual compiler, runtimes and guest by digest. The Windows ARM64 host ran the x64 compiler and PE images with translation, Linux ELF via WSL and QEMU x86-64, and TEZX through the N2 harness and TEZZOS SDK VM. Linux used a test-only x64 runtime exposing three symbols from the repository sources. The full Linux SDK remains unqualified by this run.

| Test | Result |
| --- | --- |
| Windows PE x64 | 220 executions and 220 expected rejections in ten modes |
| Linux ELF x64 | 220 executions and 220 expected rejections in ten modes |
| TEZX x64 | 264 executions and 264 expected rejections in twelve modes |
| TEZZOS guest | 44 successful launches with default and combined optimizations |
| T0, T1 and T2 | 262 frozen matrix rows checked, 261 optimizer executions, 1,344 ABI checks and the hosted C ABI reference passed |
| Loader and provider checks | 100 expected rejections, ten portable builds, ten legacy cases and 26 guest launches passed |
| Compiler and language | Three CTest checks and 39 conformance checks passed |
| Wider hosted suite | 880 passed, five skipped and two failed. Both failures are `check_ptx_device.tn`. The bytecode VM could not resolve `cuInit` and the ARM64 native backend could not lower `cuMemFree_v2`. Hosted `scoped_async_cleanup` passed on both backends. |

Each of the 22 invalid programs produced a matching diagnostic and no executable. The [T1 unreachable host probe](../TEZZ/tests/optimizer_t1/unreachable_host.tn) now uses `time_now()` because `len()` became portable. The original T0 inputs are unchanged.

**Comparison.** The 35 runnable T2 programs still total 462,514 bytes in default TEZX mode. Across the 22 runnable T3 fixtures, default TEZX images total 1,052,033 bytes and combined images total 580,302 bytes. These measure file size. No timing or hardware speedup claim follows from these tests. The public TEZX 1.0 boundary and optimization defaults stay unchanged.

## Reproduction and rollback

Use the [T3 commands](../TEZZ/tests/core_t3/README.md) with a fresh output directory per run. The full reports under `build/t3/full/report.json` and `build/t3/inventory/report.json` contain per-mode results and provider observations. For compatibility rerun the [T1](TEZX_T1_OPTIMIZER.md#reproduction-and-rollback) and [T2](../TEZZ/tests/abi_t2/README.md) gates. The T1 rerun used `--trials 0`.

To isolate a failure, rerun the individual case with the default and scalar modes. To roll back, switch to the prior isolated T2 compiler, SDK sources and matching manifest and lock as a unit. Code importing `core.*` needs the new SDK. No installed OS, production SDK, signing key or release channel changed.

## T4 handoff

Keep the ownership diagnostics and transaction tests in the concurrency gate. Test owner transfer, outstanding borrows, cancellation and exactly-once cleanup at every resumable boundary. The hosted cooperative shutdown test supplies a reference. TEZX still rejects asynchronous entry points. T4 must exercise real suspension, worker exit and shutdown before enabling cross-task resource transfer. T5 supplies the native file and mapping adapters.
