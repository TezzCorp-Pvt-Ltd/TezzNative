# TezzNative v1.0.0 stability implementation plan

This plan covers all 15 areas in the [README](../README.md#language-and-library-status).
Work from the smallest reproducible fixes to cross-platform and hardware work.
The [compatibility map](STABILITY.md#stable-library-operations) defines each
promise. The [verification record](LANGUAGE_STABILITY.md) holds the evidence.

## How to read this plan

**Stable** is the only release status. Each stable row in the README names exactly
what that label covers. A checked box records a completed task. An unchecked
box is work to do, including features that work on one target but still need
compatibility or recovery testing. An area earns a whole-area commitment only
when its applicable boxes are checked. A skip is never a pass.

For each change, reproduce the gap, add a regression with an expected result,
fix it, and run the relevant backends. Record tool versions, targets, failures
and skips. Verify a clean SDK or project when packaging or imports change.
Document ownership, errors, limits and migration before expanding the stable
API list. Preserve the old behavior or provide a migration for breaking changes.

## Current work

Phase 1 passed all listed checks. The elevated ARM64 rollback test verified
444 SDK files after a deliberately failed replacement. The Intel PC passed
the equivalent x86 and x64 transactions. See the [verification record](LANGUAGE_STABILITY.md).

Phase 2 covers scoped trait dispatch, invalid borrows and cleanup on return,
construction failure and cancellation. The 33 runtime checks passed on
five targets. Generated libraries exchanged plain records with C in both
directions on all five. Eight interpreter and platform combinations passed
both standalone and externally linked CPython wheel tests. One Windows x64
wheel ran unchanged on CPython 3.11 through 3.15.
The [runtime inventory](NETWORK_RUNTIME_CHECKS.md) checks 525 fixed mappings
and 245 standard-library externs that use prefix-based resolution.
[Direct shared-library imports](C_ABI.md#direct-shared-libraries) passed on
all five hosted targets with mixed scalar fields, borrowed pointers and
nested records. Generated libraries also passed retained record callbacks.
The Windows x86 network SDK passed the full peer suite on Intel.
Audited Linux wheels built on Ubuntu passed offline
installation and execution in clean Debian 12 and 13 userlands on ARM64
and x64.

Phase 3 covers contention, shutdown and bounded HTTP request reads.
[Actor sessions](ACTOR_RUNTIME.md) now acknowledge mailbox admission,
replay an identical request after reconnect and check handler versions.
A compiled handler can replace another between messages with explicit
state migration. All five hosted targets passed the focused checks.
The [five-target transport matrix](NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging)
passed, including Windows certificate identity and HTTP/2 and HTTP/3
connection recovery. All ten Phase 3 checks are complete.

A duplicate Windows listener reproduced the old server error. The runtime
now rejects the second bind. The [network test record](NETWORK_RUNTIME_CHECKS.md#listener-ownership)
covers 2,250 additional native launches. The earlier log cannot establish
whether the original failure had the same cause.

Phase 4 includes [X11 reconnect and Snapdragon HTP checks](RUNTIME_DEVICE_CHECKS.md).
ReLU, matrix multiplication and convolution gave repeatable results on the
model grid. Raw inputs near rounding boundaries still produce differences.
The [Windows QNN worker](RUNTIME_DEVICE_CHECKS.md#windows-qnn-recovery)
kept the caller alive through four injected failures. Adreno DirectML
matched all 3,864 raw values across the same three graphs.

Phase 5 completed all five checks. [Pinned decoder results](LOCAL_AI_VERIFICATION.md#pinned-decoder-checks)
record full token agreement on ARM64 and one differing Qwen prompt per
RTX 3060 configuration. Use the strict parity check to track those differences.

Phase 6 passed the [four GUI image checks](TEZZOS_GUI.md#verified-virtual-boards)
and [x64 boot and recovery tests](LANGUAGE_STABILITY.md#tezzos-boot-and-recovery).
The reference images reproduced byte for byte across two builds each.
The bootstrap now compiles its own sources through C11 on all five hosted
targets. A physical UEFI boot reached the 0.1.0 desktop. Restart, storage,
network hardware and a self-hosted production SDK still need verification.

## Phase 1 · Small library and tooling fixes

All listed checks passed, including elevated ARM64 rollback.

### 1. Core language

- [x] Check functions, data types, control flow, imports, diagnostics and scoped
  unsafe operations with the 39-case conformance suite.
- [x] Load a shared module once through relative and named imports, reject two
  different modules with the same name and test both import orders.
- [x] Compare parser and formatter handling of mixed indentation, comments,
  escapes and integer literals on the Windows and Linux targets in the test record.

### 2. Standard library

- [x] Cover signed decimal boundaries, fixed precision and the 766 Unicode 17
  grapheme cases.
- [x] Align arena allocations to their actual addresses, including borrowed
  buffers. Verify failure leaves the mark and existing data intact.
- [x] Preserve element values during vector growth and insertion from the same
  vector. Check size limits, rejected growth and target-sized string slots.
- [x] Simulate allocator exhaustion during each growth operation and verify
  recovery without relying on a real out-of-memory condition.
- [x] Exercise JSON nesting, invalid UTF-8, filesystem errors, partial file
  operations, process exits and time arithmetic in isolated projects.

### 3. Packages and tooling

- [x] Check offline dependency closure, checksum drift, repair, manifest
  rejection and the 124 supported public imports.
- [x] Build x86, x64 and ARM64 Windows SDKs and verify local replacement,
  missing-file repair and removal. Exercise forced rollback on x86 and x64.
- [x] Split the remaining oversized neural-network module while keeping its
  private fields private. Require the combined packaging check to pass.
- [x] Check formatting twice for idempotence. Compare unknown-name diagnostics
  from lint and the LSP and clear them on correction and close.
- [x] Check incomplete edits, project creation and builds outside the SDK.
- [x] Match all three compiler version commands to the installed SDK version.
- [x] Verify machine-wide ARM64 rollback with an elevated test installation.

## Phase 2 · Type system, execution and interop

All listed Phase 2 checks passed. The x86 MSI includes the client and listener
providers and passed 309 [peer reports](NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging).

### 4. Type system

- [x] Gate basic assignment, function calls, arity and unknown symbols.
- [x] Combine constrained generics, virtual overrides, trait dispatch and scoped
  lifetimes. Check valid calls and reject invalid borrows and escaping values.
- [x] Exercise cleanup on early return, cancellation and failed construction
  with counters for every acquired and released value.

### 5. Execution

- [x] Compare signed integer conversions in bytecode, IR and native fixtures.
- [x] Compare arrays, a struct return, pointer size, a wide floating-point cast,
  signed integer output and a nonzero process exit across bytecode, IR and
  native execution with `TEZZ/tests/conformance/dx/backend_values.tn`.
- [x] Check exact pointer slots, field offsets, nested array stride, NaN,
  infinity, rounding boundaries and checked array traps across three modes.
  Run separately compiled C callers with optimization disabled and enabled.
  The x86 PE emitter now uses single-precision operations for `f32`.
- [x] Record the [first native runtime checks](LANGUAGE_STABILITY.md#native-runtime-checks)
  for file, directory, path, clock and process functions.
- [x] Enable native Windows x86 async file reads and writes. Verify a byte
  beyond the signed 32-bit offset limit on all three Windows architectures.
- [x] Publish the [runtime fixture matrix](LANGUAGE_STABILITY.md#native-runtime-checks)
  for Windows x86, x64 and ARM64 and Linux x64 and ARM64.
- [x] Compare fixed imports, including generated NPU names, to runtime
  exports on all five targets. Check Windows x86 socket declarations
  and reject a missing HTTP ABI before emitting an executable.
- [x] Inventory prefix-mapped externs declared by the standard library on
  five targets. Reject missing, hidden, undefined and data-only ELF imports
  before writing an executable. Check both Linux targets with sectionless libraries.
- [x] Validate user declarations of known hosted imports against C signatures.
  Reject unknown conventions, incorrect scalar widths and incompatible task
  callbacks without replacing existing output.
- [x] Exercise packed f32 buffers, binary64 matrix multiplication and RMS
  normalization, signed i32 returns and three-argument file mappings in all
  three modes on five targets.
- [x] Bind user-supplied shared libraries outside the built-in signature
  inventory. Check named exports, conflicts and missing providers on all
  five hosted targets. Rebuild with an identical or changed locked Windows DLL.
- [x] Complete the five-target provider matrix. Exercise the Windows x86 TLS
  listener, WebSocket compression, HTTP/2 and HTTP/3 clients and listeners.
  Check native deployment and reject missing DLLs and notices.

### 6. C and Python interop

- [x] Run layout fixtures, ABI manifest checks and Python wrapper generation.
- [x] Compile and call a TezzNative callback from C, consume and release a
  C-owned buffer, and call typed TezzNative exports from C on Windows and
  Linux ARM64 using the hosted C backend.
- [x] Pass and return plain records through generated C adapters. Test x86
  pointer widening and narrowing, nested arrays, nulls and copy isolation.
- [x] Link a generated native library to a separate C translation unit.
  Exercise aggregate returns in both directions and call a retained scalar
  callback after the exporting function returns on all five targets.
- [x] Extend the direct PE and ELF writers to user-supplied shared libraries.
  Test by-value integer record arguments and results independently of the
  host C linker, including nested arrays and register and stack boundaries.
- [x] Extend direct calls to by-value records containing floating-point or
  pointer fields and test callbacks with aggregate signatures.
- [x] Generate native CPython implementations without an external object.
  Build and import on Windows x64 Python 3.11 and 3.14 and Linux ARM64
  Python 3.14. Check conversion errors, references, buffer release and teardown.
- [x] Build, install and import local wheels on Windows x64 CPython 3.11
  through 3.14, Windows x86 and ARM64 CPython 3.14 and Linux x64 and ARM64
  CPython 3.14. Check a direct MinGW ARM64 build on CPython 3.13.
- [x] Bundle external DLLs and Linux shared objects. Remove the build inputs,
  install offline and check relocation, missing dependencies and buffer bounds.
- [x] Build limited-API wheels on five targets. Install one Windows x64
  wheel unchanged across CPython 3.11 through 3.15 and two physical PCs.
- [x] Check the [Linux distribution wheels](PYTHON_BRIDGE.md#linux-distribution-wheels)
  on clean Debian 12 and 13 userlands outside the Ubuntu build distribution.
  Cover standalone and bundled libraries on ARM64 and x64.

## Phase 3 · Concurrency and networking

**Stable.** All ten listed checks passed. The five-target matrix passed
1,533 reports. The Windows x86 SDK repeated
all 309 reports under ARM64 emulation, outside that total.

### 7. Concurrency

- [x] Test bounded local FIFO ordering, selective removal, overflow and restart.
- [x] Verify typed futures, suspended async methods, cancellation and shutdown
  under contention. Count completions and ensure work drains exactly once.
- [x] Define ordering, reconnection, failure and version compatibility.
  Verify cross-process delivery over trusted TCP, bounded replay and live
  replacement of compiled handlers. Durable restart, peer authentication
  and arbitrary module loading are outside this contract.

### 8. Networking

- [x] Test valid and malformed status lines, including empty reasons.
- [x] Move the blocking loopback server to `offload`, validate the request
  path and check the typed result along with the asynchronous response.
- [x] Reproduce and fix a [Windows listener collision](LANGUAGE_STABILITY.md#async-http-stress-checks)
  that causes the old server failure code. Test duplicate binds and delivery
  to the original IPv4 and IPv6 sockets. The historical exit code was ambiguous.
- [x] Run loopback TCP and UDP tests with OS-assigned ports, including
  IPv6, empty datagrams, cancellation and socket shutdown.
- [x] Check complete, truncated and size-limited HTTP requests and a
  nonblocking request deadline. Exercise HTTP connection reuse and cancellation.
- [x] Test TLS, HTTP/1.1, HTTP/2, HTTP/3 and WebSocket clients and listeners
  against independent peers on Windows and Linux ARM64. Record provider limits.
- [x] Repeat the peer matrix on Windows x86, x64 and ARM64 and Linux x64
  and ARM64. Verify default trust rejection and process-local trust on
  Windows. Check 90 HTTP/2 and HTTP/3 session recovery cases after failed
  pins, response limits and timeouts across the five targets.

## Phase 4 · Desktop and device workflows

The [desktop checks](DESKTOP_SPEECH_CHECKS.md) passed. The listener could not understand the default voice.
The default recognizer matched 155 of 300 digits. An isolated-digit model
with a per-recording range limit matched 288 of 300 on the same split,
2,013 of 3,000 with each speaker held out in turn, and 78 of 100 on a
separate set of ten speakers. General speech remains open.

### 9. Desktop GUI

- [x] Run desktop layout, input and virtualization fixtures in both Windows
  backends. Repeat the X11 menu test and record which assertion fails.
- [x] Reproduce X11 connection resets on rapid reopen. Verify window, overlay
  and menu lifecycles on both resetting and persistent Xvfb displays.
- [x] Stress resize, focus, IME, accessibility, live preview, rendering fallback and print/PDF
  workflows on Win32, X11 and Wayland. Check frame times and memory growth.

### 10. NPU and speech

- [x] Repeat Snapdragon inference with known inputs and compare results to a
  CPU reference. Distinguish provider execution from CPU fallback.
- [x] Determine whether HTP can match the raw f32 CPU results near rounding
  boundaries without preparing inputs on the CPU. Check additional model families.
  The tested raw path differed on all three graphs.
- [x] Verify Windows ARM64 caller recovery after injected QNN system error
  1003, worker exit and stalled execution or shutdown. Check raw f32 agreement
  on a second provider. DirectML matched the CPU for all three test graphs.
- [x] Measure audio output, rate, pronunciation, recognition and missing devices
  with recorded samples and listening tests. [Report latency and accuracy](DESKTOP_SPEECH_CHECKS.md#speech).
- [x] Compare synthesis settings on 16 additional phrases and test the
  [digit profiles](DESKTOP_SPEECH_CHECKS.md#independent-recordings) on ten AudioMNIST speakers.
- [ ] Resolve the failed human intelligibility test. Repeat blind listening
  with a listener and record what was actually understood.

## Phase 5 · Numerical correctness and local inference

**Stable** for the CPU and device checks below. All five verification tasks are complete.

### 11. Tensors and neural networks

[Training and recovery checks](RUNTIME_DEVICE_CHECKS.md#tensor-placement-and-recovery)
cover the v1 checkpoint, two independently calculated AdamW steps, placement
and rejection before commit. Windows ARM64 and x64 SDKs passed Direct3D 12
and DirectML view tests. DirectML coverage is for bounded host staging and
provider execution. The provider does not expose a VRAM residency counter.

- [x] Exercise CPU fixtures and the RTX 3060 CUDA device suite. Keep
  validation-only exports separate from numerical coverage.
- [x] Split model construction, placement, kernels and serialization behind
  narrow interfaces. Verify old checkpoints and compare forward results,
  gradients and optimizer state with independent references.
- [x] Cover aliasing, shape rejection, non-contiguous views, memory pressure
  and recovery on CPU, CUDA, Direct3D 12 and DirectML. Check device residency.

### 12. Local model inference

The [Q8 prefill and continuation tests](LOCAL_AI_VERIFICATION.md#q8-prefill-and-continuations)
cover Snapdragon X Elite and RTX 3060. Across six checkpoints, 22 of the
original 26 cases matched all 32 output IDs and 19 decoded faster. Including
nine new ARM64 cases, 25 of 35 matched and 21 matched cases decoded faster.
The optional CPU FP32 RMS profile restored two Stories42M continuations.
Four original and six new ARM64 cases still diverge. Compact CUDA Qwen2.5
matched all four prompts. Mixed Qwen2.5 diverged at output 28 on the
longest input. The [grouped attention rerun](LOCAL_AI_VERIFICATION.md#grouped-cuda-attention)
preserved all 19 dense CUDA continuations across five profiles. First-token
time on the repeated 766-token prompts fell to 143.0 ms for Qwen2.5 and
226.0 ms for Qwen3. Across 38 cases, 27 matched all 32 IDs and 22 of those
decoded faster. Ten ARM64 cases and the new CUDA Qwen3 Observatory case
diverged. GPU first-token latency and TinyLlama throughput remain open.

The [ARM64 Q8 generation rerun](LOCAL_AI_VERIFICATION.md#arm64-q8-generation-and-wide-cuda-projections)
matched all 22 CPU continuations with one arithmetic profile. Combined
with 15 of 16 CUDA matches, 37 of 38 cases matched llama.cpp and 33 of
those decoded faster. Twelve additional ARM64 checks matched separately.
CUDA Qwen3 still diverges at output 2 on Observatory. Long GPU prompts
and all four TinyLlama decode cases still trail the reference.

The [December 16 CUDA rerun](LOCAL_AI_VERIFICATION.md#cuda-prompt-attention-and-q8-replay)
matched all 16 continuations, including Qwen3 Observatory. The unchanged
ARM64 decoder reproduced 22 original and 12 holdout sequences. Eight of
nine new CPU cases matched. The new Qwen2.5 counting case diverged at
output 3. CUDA decode led in 12 of 16 cases, but first-token time trailed
in all 16.

#### Native hardware interoperability before further GPU tuning

- [x] Emit bounded FP32 [PTX from TezzNative](NATIVE_PTX.md) through the
  bootstrap compiler and check equivalent output after rebuilding it.
- [x] Load a module, retain device buffers, launch repeatedly and verify
  results through the native NVIDIA driver on Windows and Linux x64 in WSL.
- [x] Exercise in-memory compilation, wrong arity, invalid input, a partial
  final block and the eight-buffer limit on an RTX 3060.
- [ ] Extend kernel typing and indexing for packed weights, thread blocks,
  shared memory, synchronization and reductions.
- [ ] Port a production inference operation, validate against the existing
  implementation and measure end-to-end token agreement and latency before
  changing the default backend.

#### Follow-up performance checks

- [x] Match the 766-token Qwen2.5 case on CUDA and preserve the three
  shorter continuations in the same compact configuration.
- [x] Beat the ARM64 Sky decode baseline with 32 matching IDs.
- [x] Add a fourth checkpoint and additional ARM64 prompts. Publish the
  full trial set including divergent cases.
- [x] Compare paired packages on long GPU prompts and add ARM64 Stories15M
  and Stories42M checks, including the divergent continuations.
- [x] Compare long prompt latency, peak generation tensors and TinyLlama
  decode against the previous package with identical output IDs.
- [x] Publish the CPU RMS rounding trade-off on nine additional cases.
- [x] Check grouped attention against single-row results on RTX 3060.
- [x] Replay all ten ARM64 mismatches and record the top eight reference
  candidates at the first difference.
- [ ] Bring GPU first-token latency below the matched reference for both
  long Qwen inputs. Measure the effect on peak workspace.
- [x] Match all ten remaining ARM64 continuations with a single arithmetic
  profile and check twelve additional cases.
- [x] Match the CUDA Qwen3 Observatory continuation while retaining the
  other four Qwen3 matches.
- [ ] Match the new ARM64 Qwen2.5 counting prompt without losing any
  previous continuation.
- [ ] Close the TinyLlama throughput gap across all four matched prompts.

The [pinned comparisons](LOCAL_AI_VERIFICATION.md#pinned-decoder-checks)
cover both GGUF tokenizers, the Qwen archive and the metadata for each model.
The nine-token Qwen context passed graph replay on CUDA. With eight slots
both CPU and CUDA rejected the same request before allocating a KV cache.
All four ARM64 CPU sequences and three of four primary RTX 3060 sequences
matched llama.cpp. Cross-device parity and throughput remain separate goals.

- [x] Validate tokenizers and model metadata with pinned GGUF files and
  expected IDs. Check decoder graph replay with real models and bounded caches.
- [x] Compare against a pinned llama.cpp build with identical prompts, models,
  output lengths and sampling. Publish token agreement, time to first token,
  decode rate, peak memory and fallback behavior.

## Phase 6 · Freestanding systems and self-hosting

The [bootstrap compiler](../TEZZ/compiler/README.md) rebuilt itself twice.
All five targets produced the same C. Each target reproduced its own
executable bytes. The production compiler and full SDK still need verification beyond
the bootstrap subset. The latest desktop needs a physical retest.

### 13. TEZZOS GUI reference

- [x] Rebuild x64 and ARM64 images. Run UEFI and post-handoff input, display,
  drawing and event-loop tests. Record the exact board and driver per run.

### 14. TEZZOS

- [x] Repeat x64 QEMU UEFI and legacy BIOS boot, owner-enrolled Secure Boot,
  TEZZFS persistence and interrupted-write recovery with disposable volumes.
- [ ] Verify hardware boot, input, display, storage and restart on a spare
  machine using the [physical test report](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/blob/47d93c6416460a463265739882a685d7d007a605/README.md#usb-boot-and-physical-test-report).
  USB mass-storage boot passed in QEMU under UEFI and BIOS. The physical
  i5-6300U laptop reached the 0.1.0 desktop and accepted input. Restart failed
  and the note was RAM-backed. The 0.1.1 QEMU rerun passed, including
  menu and shell restart. A physical 0.1.1 retest remains open.

### 15. Self-hosting

- [x] Compare bootstrap lexer tokens and diagnostics to the C compiler for
  normal sources, malformed literals, nested blocks and end-of-file cases.
- [x] Build and compare [C emission](../TEZZ/compiler/README.md) from the
  native seed, bytecode seed and two successive standalone compilers.
- [x] Implement the bootstrap parser, module and name resolution, type checks,
  lowering and C generation in TezzNative. All four compiler runs passed
  the [shared corpus](../benchmarks/interop/bootstrap.py) on Windows ARM64,
  x64 and x86 and Linux ARM64 and x64 under WSL. Each target passed 21
  program comparisons, 36 diagnostics and two runtime error cases.
- [ ] Expand the bootstrap subset to production language and library coverage,
  rebuild the production compiler with itself twice, compare reproducible
  artifacts and run the full suite and clean SDK builds with it.

## Deferred hardware work

Keep macOS testing, physical touchscreen input, mixed-DPI monitor moves,
same-host multi-CUDA verification and NPU training deferred by request.
Use a spare machine for physical retests. Do not infer those results
from the hosted or virtual-machine tests.
