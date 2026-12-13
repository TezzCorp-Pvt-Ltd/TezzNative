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
formatter settings, editor diagnostics and bootstrap token spans.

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
  literals, control flow and idempotence. It compares an unknown-name diagnostic
  with the compiler language server and verifies that corrections and document
  close clear the diagnostic without changing the file.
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
  Payload strings remain borrowed. Keep them alive until the receiver finishes.
  Rebuild any code that depends on the binary layout of `Actor`, which now
  includes the mailbox head.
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

## Verification record for 13 December 2026

| Scope | Result |
| --- | --- |
| Windows ARM64 | 931 passed, 8 skipped, 0 failed in the general runner with the rebuilt compiler. 18 additional IR iteration checks passed. |
| Linux ARM64 under WSL | 933 passed, 6 skipped, 0 failed in the general runner. This used a rebuilt Linux compiler and the updated library sources. |
| Windows ARM64 conformance | 39 core checks, 3 ABI fixtures, 8 Python bridge checks, 48 developer tooling checks and 12 package trust checks passed. The developer tooling suite includes an LSP source check. |
| Library installation | 124 public imports passed. Three legacy imports produced the expected unsupported diagnostics. Eight offline package cases and 18 archive, install and integrity checks passed. The separate source-size rule still fails. |
| Windows x86 and x64 | The Intel PC passed arena, vector growth, checked slice and generic vector tests in native and bytecode modes on both architectures. |
| Formatter and editor | 12 checks passed on Windows ARM64, x64 and x86 and Linux ARM64. Both ARM64 platforms also passed 48 developer tooling checks. |
| Bootstrap lexer comparison | Windows and Linux ARM64 each matched 41 token streams and rejected nine bad inputs in both modes. Intel x86 and x64 each matched the earlier 40-stream corpus and nine rejections in native mode. |
| Windows SDKs | Each of the ARM64, x64 and x86 installers contained all 298 matching library sources, built both desktop examples, and ran the new regressions after extraction. |
| Same-version MSI transactions | Private test installations passed replacement, missing-file repair and removal on all three architectures. Intel x86 and x64 also passed forced rollback. ARM64 ran per-user. Machine-wide ARM64 rollback remains unverified. |
| Desktop and freestanding GUI | Windows passed 60 checks across native and bytecode. Linux passed the X11 and freestanding surface, managed GUI and editor checks. Default Xvfb failed once at overlay creation (exit 32) on the twentieth repetition. With the repository X11 launcher and its persistent display, 30 native and 30 bytecode runs passed. Neither this result nor the earlier menu retries establish the cause. |
| CUDA on RTX 3060, previous compiler verification | 86 device checks passed with a freshly compiled SM 8.6 library. The test scanned included headers and called 185 exports. Ten had validation-only coverage, including decoder graph entry points. Numerical checks include packed weights, sparse gradients, graph replay, sampling and paged attention. The CUDA API remains experimental. |

## Verification order

| Area | What to exercise | Remaining work before broader promotion |
| --- | --- | --- |
| Core language | Parser, diagnostics, casts, arrays, integer edges, Unicode and unsafe checks | Keep boundary cases in every target matrix and compare optimized output with bytecode. |
| Type system | Generic constraints, inheritance, dispatch, lifetimes and expected rejections | Expand combinations of generic methods, ownership and async cleanup across targets. |
| Execution | Bytecode, IR and native output with identical results | Expand x86 beyond selected imports and casts. Check reduced-precision arithmetic and native ABI combinations separately. |
| Concurrency | Futures, await, cancellation, restart limits and ordered mailbox delivery | Exercise shutdown under contention. Remote actors and live code replacement remain open. |
| Standard library | Import every module, check error paths and isolated installs | Complete the model source split below. Legacy `arduino`, `kernel` and `raspi` entry points report unsupported diagnostics. |
| Networking | HTTP status parsing, loopback, timeouts, framing and connection reuse | Repeat provider-specific TLS, HTTP/2, HTTP/3 and WebSocket interoperability and soak tests for each shipped platform. |
| C and Python interop | ABI manifests and generated wrapper fixtures | Test extension builds against supported interpreter versions, ownership and error propagation. |
| Packages and tooling | Lock parity, package repair, offline installation, CLI, formatter and LSP | Check clean installs and same-version repair per architecture. Keep versioned artifacts separate from older package pins. |
| Tensors and neural networks | CPU shape checks, gradients, optimizers, layer fixtures and isolated imports | Compare device results and memory use on representative training runs. A passing fallback path does not verify a GPU kernel. |
| Local inference | Tokenization, quantization, cache limits and decoder fixtures | Verify real model and tokenizer combinations against a pinned llama.cpp build with matching prompts and output IDs. |
| Desktop GUI | Retained controls, layouts, input, virtualization and X11 | Repeat long-running resize, editor and accessibility sessions on each supported display backend. |
| TEZZOS GUI | Freestanding surfaces, managed widgets and text editing | Run the desktop after firmware handoff with the actual display and input drivers. |
| Self-hosting | Bootstrap token streams, errors and source spans | Add a parser, semantic checks, code generation and a reproducible compiler rebuild. |
| TEZZOS | QEMU boot, storage persistence and restart recovery | Physical boot is pending access. The hosted regression suite does not establish firmware or disk compatibility. |
| NPU and speech | Speech fixtures and on-device inference fixtures | Verify device-specific inference, speech latency, intelligibility and recognition quality on representative samples. |

## Remaining source-size failure

Eight of the nine oversized files now meet the 1,000-line limit. GUI clipping,
WebSocket connections, tensor operations, decoder replay, TCSS declarations,
data views, input history and CUDA entry points have dedicated source files.
`TEZZ/lib/nn/model.tn` remains at 3,187 lines. Its parameter, module and
inference-plan fields are private to that module. Extract computations behind
narrow interfaces while retaining those access checks. The package report
records installation and source size separately. The combined command still
exits unsuccessfully until the last file meets the limit.

## Deferred hardware checks

Deferred by request are macOS tests, physical touchscreen and mixed-DPI
monitor moves, same-host multi-CUDA verification and NPU training.

## Reproduce the checks

Run from the repository root with the matching compiler and runtime present.
Use separate output directories for each platform and backend.

```powershell
$compiler = "TEZZC/tezzc.exe"
python TEZZ/tests/run.py --compiler $compiler --suite all --out build/verification/all
python TEZZ/tests/run.py --compiler $compiler --backend ir --filter conversions --out build/verification/conversions-ir
python TEZZ/tests/run.py --compiler $compiler --backend ir --filter iteration --out build/verification/iteration-ir
python TEZZ/tests/regression/formatter/check_formatter.py --compiler $compiler
./TEZZ/tests/conformance/run-dx.ps1 -Tezzc $compiler
python TEZZ/tests/regression/package/check_sources.py --compiler $compiler
python TEZZ/tests/regression/package/check_install.py --compiler $compiler
python TEZZ/tests/regression/package/check_libraries.py --compiler $compiler
./TEZZ/tests/conformance/run-package-trust.ps1 -Tezzc $compiler
```

The JSON reports include the per-case outcomes. The general runner records
compiler identity and subprocess results. Preserve failures and skips with
the report when comparing builds.
