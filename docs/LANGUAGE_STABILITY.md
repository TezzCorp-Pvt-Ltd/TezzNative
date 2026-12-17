# TezzNative v1.0.0 stability checklist

The [implementation plan](LANGUAGE_STABILITY_IMPLEMENTATION_PLAN.md) groups
the remaining work into six phases across 15 areas.

A passing test is evidence for its input, backend and target. Keep the feature
ratings in the [README](../README.md#language-and-library-status) until the
corresponding compatibility and recovery checks pass. A skip is never a pass.

## Stable in v1.0.0

The [stable API list](STABILITY.md#stable-library-operations) defines the exact
contracts for module identity, signed casts, numeric formatting and parsing,
Unicode 17 grapheme boundaries, local mailbox ordering, HTTP status parsing,
offline library installation and repair, arena alignment, vector growth,
exact reads, buffered file writes, UTC formatting, formatter settings, editor
diagnostics, generated C record adapters, bounded CPython calls and
bootstrap token spans and the bounded GGUF checks below.

The compiler now recognizes the same normalized file through a named import
and a relative path in either order. This fixes a duplicate `vector` error
when checking `TEZZ/tests/regression/sdk_ai/nn_model_inference.tn` from the
repository root. Two different libraries with the same module name still
produce an ambiguity error.

## Collection and editor changes

- **Arena alignment.** A borrowed buffer may start at an odd address. Allocation
  now pads the actual cursor. Tests cover all 32 starting offsets, exact fits,
  invalid alignment, oversized requests, rollback and reset.
- **Vector growth.** Appending, inserting or filling from a live element preserves
  its original value through reallocation and shifting. Bulk fill reserves once
  and copies initialized runs. Typed vectors preserve both scalars and records.
  Callers that passed negative capacity to `vec_reserve` should pass zero for
  a no-op. Rebuild 32-bit code that depends on the old eight-byte string slot.
- **Editor checks.** The formatter suite covers mixed indentation, CRLF, escaped
  literals, control flow and idempotence. Lint and the compiler language server
  agree on the message and position of an unknown name and a missing expression.
  Both edits are corrected in the same session before closing an invalid buffer.
  The file on disk stays unchanged.
- **Bootstrap.** The developer tooling suite runs the same token stream in
  bytecode and native modes, including comment lines and final dedents without
  a trailing newline. Parsing and code generation remain open.

## Behavior and compatibility

- **Execution.** The Win32 emitter now loads and stores all 64 bits of a
  signed integer when converting to and from floating point. Conversion to
  an integer truncates toward zero and restores the caller's rounding mode.
  The previous emitter converted a single 32-bit register. This caused an
  18-place fixed-point conversion of `0.125` to print zero.
- **Numbers.** `str.int_to_str`, `str.str_pad_int` and `runtime.itoa` handle
  the lowest signed integer. `str.str_to_int` and `runtime.atoi` read decimal
  prefixes and saturate at the signed limits. `str.str_to_float` and
  `runtime.atof` accept decimal prefixes with exponents and return zero on
  invalid input or range failure. They keep up to 18 significant decimal
  digits. For strict input validation and round trips on hosted targets, use
  `parse_int`, `parse_float` and `to_str`.
- **Formatting.** `str.float_to_fixed(value, places)` rounds the actual
  binary64 value, with ties away from zero. Negative precision selects six
  places and precision above 18 selects 18. `str.float_to_str` uses six.
  These functions return owned strings. The caller frees the result.
  Fixed-point formatting can produce hundreds of digits for large values.
  The legacy `runtime.sprintf_*` APIs require a sufficiently large output buffer.
- **Actors.** Local actor IDs map directly to stable slots. A bounded ring
  makes FIFO enqueue and removal constant time. Selective receive searches
  in order and moves the shorter side of the queue. A restart empties the
  mailbox. Cyclic supervisor links and overflowing allocations are rejected.
  Local strings remain borrowed. Release owned text from peer messages
  with `actor.message_release` after a manual receive. Rebuild code relying
  on the layout of `Actor` or `ActorMessage`.
- **[Actor delivery and handler changes](ACTOR_RUNTIME.md).** Windows
  ARM64, Intel Windows x86 and x64, and Linux ARM64 and x64 under WSL
  passed the mailbox, reconnect and replacement cases in bytecode, IR
  and native modes. The [independent TCP peer](../benchmarks/references/check_actor_peers.py)
  checks 14 incoming frames and four acknowledgement cases per mode.
  The cases include a 65,536-byte body, a truncated frame, mismatched
  sessions, sequence gaps, altered retries and an invalid status. They
  use loopback. No cross-machine network or durable journal is implied.
- **HTTP.** The response helpers read a three-digit status in the range
  100–599 from the first line. A valid response without a reason returns an
  owned empty string. A malformed line returns status zero and a null reason.
  An HTTP/1 response reader discards a response with an invalid status line.
- **Installation.** The local library helper resolves imports relative to
  each component, carries first-party package versions into projects and
  checks the complete source closure. SDK staging rejects stale component
  inventories, lockfiles and registries. Run
  `python tools/resolve_hashes.py --metadata-only` after editing a library.
  Review the generated metadata with the source change.
- **Reproducibility.** The general runner supplies the Unicode 17 grapheme
  fixture with its license and stages the example theme in the isolated
  working directory. It exercises all 766 grapheme cases offline.

## Compiler and library changes

- **Compiler version.** `tezzc --version`, `tezzc version` and `tezzc -V`
  print `tezzc 1.0.0` and exit with status zero. The SDK check compares
  all three results with `version.json` before creating an external project.
- **Copy and move.** A failed chunk read, short write, flush error or close
  error fails the copy. A move that falls back to copying removes the source
  only after a successful copy. Removal errors propagate. These operations
  can leave partial destination data. Use distinct files. Normalized paths
  catch common aliases, but hard links and concurrent replacements can defeat
  a path comparison. No atomic replacement guarantee is made.
- **Exact reads.** A request larger than the measured remaining bytes now
  returns null and leaves the cursor in place. Use `bigfile_read_chunk` for
  a shorter final block. Check `bigfile_last_read` for actual consumption.
- **Time.** `time.format_utc` accepts Unix seconds in calendar years 0001
  through 9999, including negative timestamps. The caller frees the result.
  `time.sleep` rejects more than 2,147,483 seconds before conversion to
  milliseconds. Negative delays remain a no-op.
- **Processes.** `proc_run` exposes the system status. A normal exit of 7
  returns 7 on Windows and 1792 on Linux. A TezzNative program returning 17
  exits with 17 in all three tested execution modes.
- **Native output.** Rebuild Windows binaries for the updated output helpers.
  x64 keeps the digit buffer and its size across `GetStdHandle`. x86 uses
  unsigned division when printing the magnitude of the most negative integer.
  The x86 hosted ABI now includes process calls, directory creation and
  removal, path separators and the monotonic clock.

## Phase 2 verification

- **Scoped dispatch.** A derived class overrides a method on an integer-constrained
  base. A generic trait call, a virtual call through the base and a borrowed
  `TraitRef` return the same value. Across 64 lifetimes, early returns and
  moved owners release exactly once. Separate fixtures reject an escaping
  trait view, a move during a live borrow and an unsatisfied constraint.
- **Cleanup.** The fixture constructs 64 pairs, with half failing after both
  resources have been acquired. It then cancels a suspended task holding
  two resources. All 130 acquisitions have matching releases, in reverse
  order per pair. Repeated shutdown leaves the total unchanged. The x86
  hosted runtime now includes the task frame and cancellation call signatures.
- **CPython.** The [extension test](../benchmarks/interop/pyext.py) compiled
  the generated native implementation, built wheels offline and installed
  them in empty directories. Windows x64 CPython 3.11.2, 3.12.10, 3.13.17
  and 3.14.6 ran on an ARM64 host. Windows x86 and native ARM64 both ran
  CPython 3.14.11. CPython 3.14.4 ran on Linux x64 and ARM64 under WSL.
  Three isolated processes per interpreter ran 1,000 buffer lifetime checks
  each. Tests include signed and unsigned boundaries, f32 rounding, negative
  zero, NaN, infinity, incorrect lengths, reference counts and immediate
  bytearray resizing after failed argument conversion. The eight wheel
  builds exercised 24,000 buffer lifetime iterations. A separate direct
  Clang build passed on MSYS2 ARM64 CPython 3.13.11.
- **External dependencies.** On the same eight interpreter and platform
  combinations, the [external wheel test](../benchmarks/interop/external_wheel.py)
  built a separate DLL or versioned Linux shared object. It verified the
  packaged bytes, deleted the provider build directory, installed offline
  and checked that hiding the installed provider caused an import error.
  Restoring it allowed three isolated processes per build to run 24,000
  buffer checks in total. Duplicate and missing build inputs were rejected.
- **Limited API.** The external wheel test also passed in `cp311-abi3` mode
  on all five targets. The Windows x64 wheel built with CPython 3.11.2 on
  the ARM64 host ran unchanged on 3.12.10, 3.13.17 and 3.14.6 there, and
  on 3.15.2 on the Intel PC. Its imports included `python3.dll`. A
  self-contained limited-API wheel passed the 3.11.2 scalar and buffer
  tests.
- **Linux distribution wheels.** Ubuntu under WSL with CPython 3.14.4 built
  standalone and bundled `cp311-abi3` wheels for each architecture. The
  [offline tests](PYTHON_BRIDGE.md#linux-distribution-wheels) installed the
  same audited pair on both Debian releases per CPU. Each target rejected
  the missing provider and passed 6,000 buffer iterations after restoration.
  These are isolated userlands sharing the WSL kernel.

  | Target | CPython | glibc | ARM64 | x64 |
  | --- | --- | --- | --- | --- |
  | Debian 12 | 3.11.2 | 2.36 | Pass | Pass |
  | Debian 13 | 3.13.5 | 2.41 | Pass | Pass |

- **C interop.** Clang on Windows ARM64 and GCC on Linux ARM64 compiled
  the hosted C program and C helper with optimization. C called a TezzNative
  function pointer and typed exports. TezzNative consumed and returned
  ownership of a three-byte allocation with an embedded zero to its C
  allocator. This checks the hosted C path.
- **Direct shared libraries.** The [two-provider test](../benchmarks/interop/direct_link.py)
  built separate DLLs with Clang and LLD for Windows x86, x64 and ARM64,
  and shared objects with the system C compiler for Linux x64 and ARM64
  under WSL. TezzNative wrote the PE or ELF executable directly. Both Intel
  Windows targets also ran the tests using the extracted SDKs. The test
  covers native run, standalone execution, relinking and exact provider
  copies. It checks 18 mixed scalar arguments, a borrowed output pointer,
  narrow signed returns, unsigned high bits and 1, 2, 8, 12, 16, 32 and
  256-byte integer records. Nested arrays, register exhaustion and copy
  isolation have explicit expected values. The extended matrix also covers
  pointer arrays, integer and floating-point fields in either order, nested
  four-float records, three doubles and floating-point register exhaustion.
  Invalid images, data exports, missing or conflicting bindings, an
  unsupported pointer-to-pointer record and bytecode mode must fail. An
  immediate rebuild on Windows x64 under ARM64 emulation exposed a
  locked runtime DLL. A deterministic sharing test reproduced the failure
  on ARM64. The corrected compiler accepts identical locked bytes, rejects
  a locked one-byte mismatch and repairs the file after unlock. See
  [calling and deployment rules](C_ABI.md#calling-and-deployment-rules).
- **Records by value.** The [C caller](../TEZZ/tests/conformance/abi/support/by_value.c)
  passed on Windows x86, x64 and ARM64 with MSVC and on Linux x64 and ARM64
  with GCC, with optimization off and on. The Intel PC executed both Windows
  x86 and x64 programs and checked the generated header and source byte for
  byte. The C packet occupied 56 bytes on x86 and 64 bytes on the 64-bit
  targets. Tests checked original and returned values, null pointers,
  pointer identity and dereference, nested arrays, floating-point data and
  boolean fields. Pointer-to-record parameters and reserved C identifiers
  were rejected before output.
- **Calls back into C.** The [linked library](../TEZZ/tests/conformance/abi/support/external.tn)
  and [provider](../TEZZ/tests/conformance/abi/support/external.c) passed with
  and without optimization on the same five targets. The provider modified
  two record copies, wrote through a borrowed pointer and called a saved
  TezzNative function after the original call returned. Checks covered a
  null pointer, f32 and f64, unsigned high bits and a void return. Windows
  The updated fixture registered and invoked a retained callback that
  accepts and returns a record containing a pointer, an array and a double.
  It passed at two optimization levels on all five targets. This tests the
  generated library with a host C linker.
- **Native precision.** The Windows x86 native backend used double-precision
  arithmetic for single-precision registers and omitted width conversions.
  The first addition in `f32_arithmetic.tn` failed. After the fix, x86 and
  x64 on Intel passed this fixture and `integer_conversion_boundaries.tn`
  in bytecode, IR and native modes. The expanded test checks positive and
  negative halfway values around 2 to the power of 24.

## Async HTTP stress checks

The original Windows ARM64 loopback fixture failed during the general
suite and twice in 100 repeat launches with exit 40. The server performed
a blocking request read on a coroutine worker. The
[revised fixture](../TEZZ/tests/conformance/native/async_http_request.tn)
uses `offload` for the synchronous server, awaits the async client and the
typed server result, checks the request path and closes both sockets.

The first Windows run after the change recorded one server failure (exit
42) in 300 launches, with two coroutine workers. The next 600 Windows
launches and 300 Linux ARM64 launches passed across one worker, two workers
and the default pool.
An instrumented baseline ran another 1,200 times without reproducing it.
The server now uses an OS-assigned port and reports separate errors for
accept, request read, response write and path validation. All 750 revised
HTTP launches passed as part of [3,000 native stress launches](NETWORK_RUNTIME_CHECKS.md).
A controlled Windows ARM64 reproduction held the chosen endpoint open
with a first HTTP listener. The previous runtime allowed a second listener,
then failed its accept (server result 1, program exit 42). With the updated
runtime the same program rejects the second bind (exit 8). The original log
recorded only 42, which also covered other errors. The [regression test](../TEZZ/tests/regression/net/listener_ownership.tn)
requires the original listener to keep receiving traffic after a rejected
bind. It passed in all three execution modes on all five targets.

## Verification record for 14 December 2026

| Scope | Result |
| --- | --- |
| Windows ARM64 | 964 passed, 8 skipped, 0 failed in the general runner with the rebuilt compiler. 18 additional IR iteration checks passed. |
| Linux ARM64 under WSL | 966 passed, 6 skipped, 0 failed in the general runner. This used a rebuilt Linux compiler and the updated library sources. |
| Direct C imports | [Two providers](C_ABI.md#direct-shared-libraries) passed on the three extracted Windows SDKs and both Linux targets. Each Windows SDK rejected DLLs for the other two architectures, preserving the old executable in all six cases. |
| Desktop and speech | [Repeated GUI contracts and speech](DESKTOP_SPEECH_CHECKS.md) include rendering timings, external accessibility, audio device simulation and a failed human clarity check. |
| Bootstrap C emission | The [bootstrap](../TEZZ/compiler/README.md#reproducibility-and-comparison) rebuilt itself twice on all five hosted targets with matching C across targets and identical executable bytes per target. Each passed 21 program comparisons, 36 diagnostics and two runtime checks. |
| Network peers | [1,533 reports across five targets](NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging) include 90 HTTP/2 and HTTP/3 session recovery checks. The x86 MSI passed all 309 Windows reports on Intel. |
| Native networking and async | [Five targets](NETWORK_RUNTIME_CHECKS.md) passed the import inventory, the original 3,000 stress launches and a further 2,250 after the listener change. All three Windows installers passed extraction and external-project checks. |
| Windows ARM64 conformance, cumulative | 39 core checks, 3 ABI fixtures, 8 Python bridge checks, 48 developer tooling checks and 12 package trust checks passed. The developer tooling suite includes an LSP source check. |
| Library installation | 124 public imports passed. Three legacy imports produced the expected unsupported diagnostics. Eight offline package cases passed. Windows ARM64 passed 26 package checks. Linux ARM64 passed the same 26 and a write-failure test using `/dev/full`. Both passed the 1,000-line audit. |
| Windows x86 and x64 | The Intel PC passed arena, vector growth, checked slice, generic vector, JSON limits, file errors, time/process, scoped dispatch and cancellation cleanup tests in native and bytecode modes on both architectures. |
| Formatter and editor | 12 checks passed on Windows ARM64, x64 and x86 and Linux ARM64. Both ARM64 platforms also passed 48 developer tooling checks. |
| Bootstrap lexer comparison | Windows and Linux ARM64 each matched 43 token streams and rejected nine bad inputs in both modes. Intel x86 and x64 each matched 43 token streams and nine rejections in native mode. |
| Windows SDKs | Each of the ARM64, x64 and x86 installers contained all 312 matching library sources and built both desktop examples. Each extracted SDK created two external projects and passed import overrides, cache invalidation, runtime repair, standalone execution and package checksum tests. |
| Same-version MSI transactions | Private test installations passed replacement, missing-file repair and removal on all three architectures. Machine-wide forced rollback passed on Intel x86 and x64 and on ARM64. The elevated ARM64 test used the two preceding SDK packages and verified all 444 files after a missing-cabinet failure. The current ARM64 package passed per-user replacement and repair. |
| Desktop and freestanding GUI | Windows passed 60 checks across native and bytecode. Linux passed the X11 and freestanding surface, managed GUI and editor checks. [X11 reset testing](RUNTIME_DEVICE_CHECKS.md#x11-window-lifetime) reproduced failed connections on rapid reopen. After the fix, 1,200 direct opens and 800 TezzNative window lifecycles passed on Linux ARM64. |
| ELF imports and deployment | Both Linux targets passed [18 export cases each](RUNTIME_DEVICE_CHECKS.md#native-imports). The inventory found 525 fixed mappings, 154 dynamically named runtime externs and 91 CPU externs on each of five targets. |
| Snapdragon HTP | [Three QDQ graphs](RUNTIME_DEVICE_CHECKS.md#snapdragon-htp-inference) matched 3,864 prepared values and 3,671 raw values per run. The maximum difference was 0.25. DirectML on Adreno matched all 3,864 raw values. |
| Windows ARM64 QNN recovery | The [isolated provider](RUNTIME_DEVICE_CHECKS.md#windows-qnn-recovery) rejected stale handles and preserved output after injected error 1003, worker exit, blocked inference and blocked shutdown. Each explicit reload completed 32 new inferences on HTP. |
| Freestanding targets | [Four reference images](TEZZOS_GUI.md#verified-virtual-boards) passed before and after firmware handoff. The [x64 kernel](#tezzos-boot-and-recovery) passed BIOS, UEFI, Secure Boot and TEZZFS cold boots. |
| Tensor placement and training | [Independent reference and hardware checks](RUNTIME_DEVICE_CHECKS.md#tensor-placement-and-recovery) passed on CPU and RTX 3060 CUDA. Native and bytecode runs from each Windows ARM64 and x64 SDK exercised Direct3D 12 and DirectML. |
| Local decoder | [Pinned Q8 runs](LOCAL_AI_VERIFICATION.md#pinned-decoder-checks) reproduced the Qwen archive byte for byte. Four ARM64 CPU sequences matched llama.cpp. Each original CUDA profile matched three of four sequences. The [mixed profile](LOCAL_AI_VERIFICATION.md#mixed-q8-verification) matched all four. The MSI tests covered the earlier build. |
| CUDA on RTX 3060, previous compiler verification | 86 device checks passed with a freshly compiled SM 8.6 library. The test scanned included headers and called 185 exports. Ten had validation-only coverage, including decoder graph entry points. Numerical checks include packed weights, sparse gradients, graph replay, sampling and paged attention. The CUDA API remains experimental. |

## Local model checks

The GGUF reader rejects duplicate metadata keys, mistyped supported fields,
explicit zero attention dimensions and inconsistent expert counts.
Omitting optional dimensions still selects model defaults. Unrelated
extension keys remain readable. The [20-case metadata fixture](../TEZZ/tests/regression/sdk_ai/nn_gguf_metadata.tn)
runs without downloads. It passed alongside model inference, model budget,
MoE and graph tests on native, bytecode and IR on both Windows ARM64
and Linux ARM64 under WSL (30 passes).

The [pinned comparison](LOCAL_AI_VERIFICATION.md#pinned-decoder-checks)
covers Qwen2.5-0.5B-Instruct and TinyMoE-100M with 1,024-token contexts.
Every measured dense CUDA decode replayed 31 graph steps without recovery.
An exact-fit nine-token CUDA request replayed three graph steps and used
196,608 KV bytes. An eight-token limit stopped both devices before allocation. A tight host
budget returned a memory error before emitting output. An automatic run
with a one-byte CUDA budget retried on CPU without duplicating tokens.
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

## TEZZOS boot and recovery

[TEZZOS 0.1.22](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/commit/f51746eec5f5788156439caf1edbe8992f0d1e3d)
uses the TEZZOS UEFI and BIOS loaders with a shared x64 kernel handoff.
The [verification record](https://tezznative.org/download/tezzos/0.1.22/release.json)
covers BIOS and UEFI CD boot, UEFI USB boot, DHCP reconnect, emulated
RNDIS tethering and a successful TLS 1.2 request to example.com in QEMU.
The combined HTTPS suite timed out on the hostname check and then
on the expiration check during a retry. Separate boots rejected
wrong-host, expired and self-signed certificates as expected.
Both images are unsigned.
See the [boot requirements](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/blob/main/docs/tezzos_vfs_and_baremetal_boot.md).

On the Latitude 5480, the POCO F7 obtained a USB RNDIS link and TEZZOS
received an IPv4 lease on 0.1.16. Run `net tether` before enabling USB
tethering on the phone, then check `net`. Press F5 to try HTTPS with
a UTC hardware clock and RDRAND. The browser has no JavaScript engine.

The Latitude 5480 now lists networks but reported a channel-time denial
on join. TEZZOS 0.1.22 waits for the Intel 8265 firmware to grant the
matching reservation and retries a missing or denied start. A simulated
access point passed open, WPA2 Personal and WPA3 Personal association.
Both protected modes passed encrypted DHCP tests with the TEZZOS stack.
The physical radio still needs association and DHCP verification.

WPA3 Personal is experimental and supports SAE group 19 with CCMP-128
and protected management frames. Enterprise networks, roaming, key
rotation and saved profiles are unsupported.

In normal mode press **F6** and select **Wi-Fi**. Select the network,
enter the password if prompted and click **Connect**. Look for
**Connected** and an IPv4 address. Choose **Disconnect** to stop.
A **Scan only** entry explains the restriction when selected.

Run `battery` to check BAT0 charge, remaining and full capacity, and voltage.

### Earlier physical and QEMU results

A user booted the 0.1.0 x64 image via UEFI on an Intel i5-6300U laptop.
The photos show a 1366 by 768 framebuffer, PS/2 detection, shell input
and a saved session note. The user reported jerky scrolling, duplicate
prompts after clear and a failed reboot. The home directory was in RAM.

[TEZZOS 0.1.1](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/commit/47d93c6416460a463265739882a685d7d007a605)
starts the GUI directly. The [release tests](https://tezznative.org/download/tezzos/0.1.1/release.json)
cover x64 Q35 BIOS and UEFI, xHCI USB boot and input hotplug, repeated
clear in Terminal, PS/2 wheel return, keyboard scroll, DHCP reconnect
with an emulated 82540EM, reporting the unsupported 82574L PCI ID,
two-click menu restart, shell reboot, and a second desktop after reset.
The recovery suite read the saved note on a separate cold boot and
tested interrupted writes. This image is unsigned. Physical restart,
wheel feel, driver compatibility and persistent storage need a retest.
Wi-Fi connections are unavailable.

### Previous 0.1.0 results

[TEZZOS 12eaf66](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/commit/12eaf6695266034fc8d955dac0f801e4250f1d8b)
ran on x64 QEMU Q35 with 512 MiB RAM. The standard ISO passed legacy
BIOS and UEFI boot. The release-signed ISO passed owner-enrolled Secure
Boot as a CD with xHCI input and as a disk with i8042. Desktop checks
included resize cancellation, preserved text, task switching and return
to the shell. The guest rejected the unsigned and modified images.
A separate test certificate signed the external-kernel rejection fixture.

The [USB mass-storage test](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/blob/728c7a3020e6e5b0f6a87a0d099ee890f48588d7/README.md#usb-boot-and-physical-test-report)
booted the standard 0.1.0 release from a virtual xHCI stick on Q35 under
both UEFI and legacy BIOS. Keyboard and mouse hotplug, desktop save and
reload, and shell return passed. Secure Boot rejected the unsigned stick.
These checks do not establish physical firmware or persistent storage support.

TEZZFS now verifies the inactive payload after flushing it and checks
the committed header before advancing the active slot. The storage suite
used disposable 512-byte-sector SATA/AHCI volumes. Eleven guest boots
covered a large file, cold reload, damaged and unrecognized volumes, and
a desktop note saved under Secure Boot. Three reconstructed interruption
points covered a partial payload, a full payload without header publication
and a torn header. The last case recovered the previous files and accepted
a new commit, which survived the next boot. This leaves physical power loss
and machine boot unverified. [Download the image digests and results](https://tezznative.org/download/tezzos/0.1.0/release.json).

## Native runtime checks

These rows cover the listed fixtures on the 14 December build. The three
Windows columns use compilers from the extracted installers on the ARM64 PC.
The Intel PC also ran both Windows targets for the last two rows. Linux
x64 ran under WSL on the Intel PC and Linux ARM64 under WSL on the ARM64 PC.
Each target passed 33 checks with no skips. The first nine fixtures each
run in bytecode, IR and native mode. The six remaining fixtures run natively.

| Native fixture | Windows x86 | Windows x64 | Windows ARM64 | Linux ARM64 | Linux x64 |
| --- | --- | --- | --- | --- | --- |
| Record alignment, offsets and array stride (`record_layout`) | Pass | Pass | Pass | Pass | Pass |
| Arithmetic, comparisons and rounding (`f32_arithmetic`) | Pass | Pass | Pass | Pass | Pass |
| Numeric conversion limits (`integer_conversion_boundaries`) | Pass | Pass | Pass | Pass | Pass |
| Packed f32 and binary64 kernels (`native_kernel_widths`) | Pass | Pass | Pass | Pass | Pass |
| Signed GGUF failure codes (`native_signed_status`) | Pass | Pass | Pass | Pass | Pass |
| Mapped files and failure outputs (`mmap_imports`) | Pass | Pass | Pass | Pass | Pass |
| TCP and UDP listener ownership (`listener_ownership`) | Pass | Pass | Pass | Pass | Pass |
| Checked array access (`bounds_read` and `bounds_write`) | Pass | Pass | Pass | Pass | Pass |
| Directory lifecycle and file rename (`io_dir_api`) | Pass | Pass | Pass | Pass | Pass |
| Path helpers (`path_portable`) | Pass | Pass | Pass | Pass | Pass |
| Process output (`windows_proc_out` or `linux_proc_out`) | Pass | Pass | Pass | Pass | Pass |
| Stream writes (`io_stream_api`) | Pass | Pass | Pass | Pass | Pass |
| Copy failure and exact reads (`copy_errors`) | Pass | Pass | Pass | Pass | Pass |
| UTC boundaries and nonzero subprocess status (`time_exit`) | Pass | Pass | Pass | Pass | Pass |

The record fixture checks eight-byte TezzNative pointer slots on every
target. C callers use their platform's pointer width. The trap fixtures
require matching interpreter diagnostics or the expected native trap code.
Use `--sdk-root` for an extracted SDK. An initial Windows x86 and x64 run
picked the checkout's ARM64 DLL and correctly failed architecture checks.
The Intel PC also ran the kernel, status, mapping and listener fixtures
in all three modes on x86 and x64.

### Async file offsets

Windows x86 previously rejected native `tn_aio_read_start` and
`tn_aio_write_start`. Both now pass the path and buffer as pointers and
the length and offset as 64-bit integers. The native task fixture writes
and reads byte 65 at offset 2,147,483,648. One earlier Windows ARM64 run
timed out with a 2,147,483,649-byte file on disk. A rerun passed. The
Windows runner now uses a separate sparse file when supported and checks
the exact byte and size independently. It retains the ordinary file path
on filesystems without sparse support. The 45-second timeout is unchanged.

### Runtime declaration and data-width checks

The previous compiler verified an executable that declared the local-port
query as `f64 -> f64`. The C runtime takes and returns a 64-bit integer.
The [declaration test](../benchmarks/interop/check_runtime_abi.py) now
rejects 14 incorrect signatures in both `check` and `buildexe`, preserves
existing output and accepts both C convention spellings. All five targets
passed. The [inventory generator](../benchmarks/interop/native_signatures.py)
checks 962 C declarations shared by semantic analysis and the x86 emitter.
The [PE32 record and result checks](NETWORK_RUNTIME_CHECKS.md#windows-x86-imports-and-network-records)
cover WebSocket subprotocols and repeated double returns on the x87 stack.
These counts include internal functions. Export availability is checked
separately.

The numerical fixture checks six packed f32 operations and two binary64
`tznum` operations, including a sentinel after each destination buffer.
The signed status fixture checks the negative result directly and after
widening to `int`. The mapping fixture checks missing-file outputs, invalid
close markers, mapped bytes and successful release. See the
[migration notes](C_ABI.md#hosted-runtime-declarations) before rebuilding.

## Verification order

| Area | What to exercise | Remaining work before broader promotion |
| --- | --- | --- |
| Core language | Parser, diagnostics, casts, arrays, integer edges, Unicode and unsafe checks | Keep boundary cases in every target matrix and compare optimized output with bytecode. |
| Type system | Generic constraints, inheritance, dispatch, lifetimes and expected rejections | Expand combinations of generic methods, ownership and async cleanup across targets. |
| Execution | Bytecode, IR and native output with identical results | Verify remaining third-party providers and reduced-precision operations separately. |
| Concurrency | Futures, await, cancellation, contended shutdown, restart limits, acknowledged actor frames and compiled handler migration | Check network partitions between machines, authenticated transports, durable recovery and dynamic module loading. |
| Standard library | Import every module, check error paths and isolated installs | Expand error cases to concurrent file changes and hard-link aliases. Legacy `arduino`, `kernel` and `raspi` entry points report unsupported diagnostics. |
| Networking | HTTP status parsing, loopback, timeouts, framing and connection reuse | Long-duration soak testing and alternative provider builds remain outside the verified peer matrix. |
| C and Python interop | Direct mixed-record calls, two-way record adapters, retained scalar and record callbacks and CPython wheels with bundled providers | Verify direct callbacks, packed record layouts and additional Linux targets beyond the tested Debian userlands. |
| Packages and tooling | Lock parity, package repair, offline installation, CLI, formatter and LSP | Keep versioned artifacts separate from older package pins. |
| Tensors and neural networks | CPU shape checks, gradients, optimizers, layer fixtures and isolated imports | Compare device results and memory use on representative training runs. A passing fallback path does not verify a GPU kernel. |
| Local inference | Tokenization, quantization, cache limits and decoder fixtures | The [pinned runs](LOCAL_AI_VERIFICATION.md#pinned-decoder-checks) cover two Q8 models. Track the two CUDA differences with the strict parity check and extend coverage to more models. |
| Desktop GUI | Retained controls, layouts, input, virtualization and X11 | Repeat long-running resize, editor and accessibility sessions on each supported display backend. |
| TEZZOS GUI | Freestanding surfaces, managed widgets and text editing | Validate physical display and input drivers when hardware access is available. |
| Self-hosting | Bootstrap token streams and [bounded C emission](../TEZZ/compiler/README.md) | The bootstrap rebuilds itself through C11. Full language parity, production conformance and clean SDK rebuilds remain open. |
| TEZZOS | QEMU boot, storage persistence and restart recovery | Physical UEFI boot reached the 0.1.0 desktop. Verify restart, scrolling, storage and network devices on the 0.1.1 image. |
| NPU and speech | Speech fixtures and dedicated HTP inference | Check additional hardware and models, including raw HTP rounding near midpoints. Improve the [failed listening test and recognition results](DESKTOP_SPEECH_CHECKS.md#speech). |

## Package structure and fault tests

The `nn.model` entry point now has 840 lines. All 249 original function
signatures remain. Ten files separate state, descriptors, layers, execution
and numeric kernels. The largest has 936 lines. Installed clients are checked
for rejection of direct reads of `Module.kind`, `Parameter.references` and
`InferencePlan.rank`. The model suite passed 24 bytecode and native checks.

`check_libraries.py` edits only the disposable installation for the final
fault tests. A one-shot allocator fails growth, insertion, fill, reserve and
shrink on a full or expanded vector. Tests check the backing pointer, size,
capacity and values and verify recovery. A second injection forces the move
fallback and a real four-byte write of a five-byte buffer. The test checks
the source size, failure on close and absence of a second write. Linux
also checks short buffered writes, append, flush, close and copy against
`/dev/full` when that device is available.

`check_sdk_install.py` compares seven output lines and exit code 17 from
`tests/conformance/dx/backend_values.tn` in bytecode, IR and native modes.
Windows x86, x64 and ARM64 and Linux ARM64 passed. The fixture combines an
array, a returned struct, a pointer-width sanity check, a floating-point cast
and both signed 64-bit limits. It does not establish every target ABI.

## Deferred hardware checks

Deferred by request are macOS tests, physical touchscreen and mixed-DPI
monitor moves, same-host multi-CUDA verification and NPU training.

## Reproduce the checks

Run from the repository root with the matching compiler and runtime present.
Use separate output directories for each platform and backend. For extracted
installers, pass both `--compiler <sdk>/bin/tezzc.exe` and `--sdk-root <sdk>`
to the runner. Use `--backend all` to include IR for selected regression
programs. The runtime matrix already includes IR for its five comparison cases.

```powershell
$compiler = "TEZZC/tezzc.exe"
python TEZZ/tests/run.py --compiler $compiler --suite all --out build/verification/all
python TEZZ/tests/run.py --compiler $compiler --backend ir --filter conversions --out build/verification/conversions-ir
python TEZZ/tests/run.py --compiler $compiler --backend ir --filter iteration --out build/verification/iteration-ir
python TEZZ/tests/regression/formatter/check_formatter.py --compiler $compiler
python TEZZ/tests/run.py --compiler $compiler --suite runtime-matrix --out build/verification/matrix
python benchmarks/interop/records.py --compiler $compiler --out build/verification/records --cc clang
python benchmarks/interop/native_signatures.py
python benchmarks/interop/check_runtime_abi.py --compiler $compiler
python benchmarks/interop/direct_link.py --compiler $compiler --sdk TEZZ --arch arm64
python benchmarks/interop/pyext.py --compiler $compiler --out build/verification/pyext --cc clang --wheel
python benchmarks/interop/external_wheel.py --compiler $compiler --out build/verification/external
python benchmarks/interop/external_wheel.py --compiler $compiler --out build/verification/limited --abi3 --keep-wheel
./TEZZ/tests/conformance/run-dx.ps1 -Tezzc $compiler
python TEZZ/tests/regression/package/check_sources.py --compiler $compiler
python TEZZ/tests/regression/package/check_install.py --compiler $compiler
python TEZZ/tests/regression/package/check_libraries.py --compiler $compiler
./TEZZ/tests/conformance/run-package-trust.ps1 -Tezzc $compiler
```

The JSON reports include the per-case outcomes. The general runner records
compiler identity and subprocess results. Preserve failures and skips with
the report when comparing builds.
