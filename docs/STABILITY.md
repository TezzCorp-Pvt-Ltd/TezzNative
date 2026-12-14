# TezzNative Stability Map

**Stable** is the only status used in the public language and library table.
It commits TezzNative to preserving the documented behavior within a major
version and providing a migration path for breaking changes. Other capabilities
remain in the [implementation plan](LANGUAGE_STABILITY_IMPLEMENTATION_PLAN.md).
The [verification checklist](LANGUAGE_STABILITY.md) records platforms,
regression coverage and outstanding work.

## Stable Core

These features are the first compatibility target:

- Source files using indentation-based blocks
- `fn`, `let`, `const let`, `struct`, `enum`, `typedef`
- `if`, `else`, `while`, C-style `for`, `switch`, `break`, `continue`, `ret`
- Primitive aliases such as `int`, `float`, `char`, `str`, and `void`, plus
  fixed-width integer types `i8`, `i16`, `i32`, `i64`, `u8`, `u16`, `u32`,
  and `u64`
- Arrays, pointers, casts, indexing, field access, `sizeof`, and `alignof`
- Module imports from the local project and standard library
- `tezzc check`, `tezzc run`, and bytecode-backed development workflows

The stable-core conformance gate now includes 39 Windows/Linux checked cases
across flat stable-core, parser, typecheck, diagnostics, and stdlib-import
suites. Coverage includes fixed arrays/indexing, fixed-width integer parsing
and type checking, `sizeof`/`alignof`, comments and literals, nested blocks,
function calls/returns, pointer-array roundtrip, struct value flow, named
unknown value/module/function diagnostics,
struct-field diagnostics, function-arity diagnostics, parser rejection cases,
unsafe pointer/address-of coverage, and the dtype-explicit `llm_core`
import/correctness fixtures for f64 primitives plus signed int8 quantized
matmul with per-output-column dequant scales.

## Stable library operations

The following v1.0.0 operations have a compatibility commitment. The scope
is limited to the operations listed. See the [test record](LANGUAGE_STABILITY.md)
for the platforms exercised.

| Area | Stable behavior | Limits |
| --- | --- | --- |
| Imports | A named import and a relative import resolving to the same normalized file share one module, in either order. Distinct files with the same module name produce a diagnostic. | Path comparison preserves case. Filesystem aliases such as symlinks are outside this guarantee. |
| Casts | Signed 64-bit integers convert to binary64. Finite, in-range conversions back to integers truncate toward zero. | Binary64 can round large integers. Out-of-range inputs are outside this guarantee. |
| Direct C imports | [Explicit DLL and Linux shared-object bindings](C_ABI.md#direct-shared-libraries) support fixed signatures, borrowed pointers and by-value records with mixed scalar fields. Missing exports and conflicting files fail the build. | Match the C layout and allocator. Windows x86, x64 and ARM64 and Linux x64 and ARM64 only. See the size and argument limits in the guide. |
| Runtime calls | [Known hosted imports](C_ABI.md#hosted-runtime-declarations) check argument count and ABI types. The tested GGUF functions preserve negative `i32` status codes when widened. | Use the matching SDK. Checking a pointer argument generally establishes its ABI class only. Providers, buffer validity and external library versions need separate checks. |
| Model training | [Dense training fixture](RUNTIME_DEVICE_CHECKS.md#tensor-placement-and-recovery) checks rejected CUDA placement, nonfinite FP16 update rejection before commit, and loading the v1 AdamW checkpoint after a failed allocation. | Preserve the model layout and dtype. This covers the tested CPU and CUDA paths. The DirectML fixed-shape inference adapter has separate storage rules. |
| Local inference | The [tested Qwen2 and Llama GGUF readers](LOCAL_AI_VERIFICATION.md#context-and-failure-handling) reject duplicate and empty keys, conflicting decoder namespaces, invalid scalar booleans and out-of-range EOS IDs. The generation example bounds prompt plus output with `--context` and reports CPU fallback with `--stats 1`. | Metadata inspection does not validate tensor payloads. The context cannot exceed the model or draft limit. Token equivalence across devices, GPU availability and throughput are outside this commitment. |
| Read-only mapping | `io_mmap_open(path, &size, &handle)` sets size and a success marker on success. On failure it returns null and clears both outputs. `io_mmap_close(data, size, handle)` returns zero on success and rejects an invalid marker. | Supply distinct writable outputs. Pass the original view, size and marker once to close. Do not write through the view or access it after closing. |
| Numbers | `str.int_to_str`, `str.str_pad_int`, `str.str_to_int` and `str.float_to_fixed` follow the documented decimal rules. | Free owned strings. Prefix parsing accepts trailing characters. Fixed formatting supports 0 through 18 decimal places. |
| Text | `str.grapheme.next` returns the next extended grapheme boundary for valid UTF-8 under Unicode 17.0.0. | This covers segmentation only. |
| Arenas | `arena_alloc` uses 8-byte alignment. `arena_alloc_aligned` accepts a positive power of two. Padding counts against capacity. Failed allocations return null and preserve the mark. | The caller owns the buffer supplied to `arena_from_buf`. Release and reset invalidate reclaimed allocations. |
| Vectors | `vec_push`, `vec_insert`, `vec_fill` and `vector_push<T>` can copy a live element of their own vector. An unrepresentable request leaves the vector unchanged. | Obtain a fresh pointer after any structural change. `vec_reserve` now returns -1 for negative capacity. Use zero for a no-op. String slots use `sizeof(str)`. |
| Exact reads | `io.bigfile_read_exact` returns an owned buffer on a complete positive-length read. An overrun of the measured size returns null without consuming bytes. | Free successful reads. A short read after opening can advance the cursor. Check `bigfile_last_read` before retrying. |
| Buffered writes | `io.write_all`, `write_all_bytes` and `append_all` return a byte count or -1. A failed stream flush stays failed through close. | Always close the stream, including on error. Failed writes can leave partial output. |
| UTC formatting | `time.format_utc` maps Unix seconds from -62135596800 through 253402300799 to YYYY-MM-DD HH:MM:SS in UTC. | Free the returned string. Out-of-range input and allocation failure return null. |
| Scoped ownership | A live `TraitRef` prevents moving its scoped owner and cannot escape through a return. Scoped cleanup releases acquired resources once in reverse order on the tested early returns, failed aggregates and task cancellation. | Keep the owner alive through the final view use. Await cancelled tasks before reading their cleanup state. |
| C record calls | [Generated adapters](C_ABI.md#calling-c-from-a-generated-library) copy plain records field by field for both exports and root-module C imports. Named scalar and record callbacks remain callable while the library is loaded. | Pair the generated header with its implementation. Pointees remain borrowed. Release callbacks before unloading. Direct executable linking and pointer-to-record parameters are outside this contract. |
| CPython calls | [Generated wrappers](PYTHON_BRIDGE.md) enforce scalar ranges and paired contiguous byte counts. Mutable input is borrowed and immutable input is copied. Wheels can carry explicit DLLs or Linux shared objects. | Never retain buffer pointers. Optional `cp311-abi3` targets GIL-enabled CPython 3.11 or later. The [Linux distribution check](PYTHON_BRIDGE.md#linux-distribution-wheels) covers Debian 12 and 13 on ARM64 and x64. Build separately for each OS and architecture. |
| Formatter | Default indentation is four spaces. `--indent-size 2` and `--indent-size 4` select the width. `--check` leaves the file unchanged. | For the covered control-flow and declaration cases, formatting twice produces the same bytes. |
| Editor diagnostics | Lint and the language server agree on unknown names and an unfinished parenthesized expression. A corrected full-document change or close clears the diagnostic. | This covers full-document synchronization, including unsaved text. |
| TEZZOS reference desktop | [QEMU Q35 and virt](TEZZOS_GUI.md#verified-virtual-boards) support first paint, timer updates, keyboard editing, pointer activation and exit before and after firmware handoff. | This covers the reference desktop on the listed virtual boards. Physical boot and ARM64 kernel support remain open. |
| Bootstrap lexer | Token kinds, byte widths, line and column values, final dedents and malformed-literal rejection follow the conformance fixtures. | The caller owns the source bytes. The lexer is one step toward a self-hosted compiler. |
| Actors | Local bounded FIFO send, receive, first matching receive, overflow reporting and clearing on restart preserve message order. | Serialize access to a system and keep borrowed payloads alive. |
| [Actor handlers](ACTOR_RUNTIME.md#replacing-a-handler) | An owner can replace a compiled callback and migrate integer state between messages. A rejected migration preserves the previous version and state. | Keep callbacks and names alive. The incoming handler must understand queued messages. External effects are outside the state transaction. |
| [Actor TCP sessions](ACTOR_RUNTIME.md#acknowledged-tcp-peers) | One outstanding frame per directed session, ordered mailbox admission and replay of the last result across reconnects. | Trusted connections only. Preserve both endpoints. Release received payloads with `actor.message_release`. The acknowledgement covers admission only. |
| HTTP | `net.http_status_code` and `net.http_reason_phrase` read the first response line. | Invalid lines return zero and null respectively. Free owned reasons, including an empty reason. |
| Local ports | [`net.local_port(sock)`](NETWORK_RUNTIME_CHECKS.md) returns the local IPv4 or IPv6 TCP or UDP port in host order. Bind to port zero to let the OS choose. | The socket remains caller-owned. Check for a positive result after binding. Errors return -1. An unassigned port can be zero. |
| TLS client identity | [TLS clients](TLS.md) reject an untrusted certificate, host mismatch or wrong configured fingerprint. Windows supports a process restricted to one self-signed endpoint. | A failed connection returns null. Close successful handles with `tls.close`. The optional Windows digest applies to all Schannel client requests in the process. |
| Listener ownership | [TCP and HTTP listeners and UDP binds](NETWORK_RUNTIME_CHECKS.md#listener-ownership) reject duplicate live endpoints on the same explicit IPv4 or IPv6 loopback address. The original socket continues receiving traffic. | Close each successful socket. For deliberate sharing, request reuse on a raw socket before binding. OS rules govern wildcard binds and restart delays. |
| Local packages | First-party installation resolves component dependencies and restores missing files with matching checksums. It rejects modified components during normal sync. | This covers offline library operations. Registry publishing and SDK installer transactions have separate tests. |

## Further compatibility work

These surfaces are useful today but need more conformance tests:

- Native executable generation with Windows/Linux x64 native smoke and
  reproducible-output reliability gates for the current primary target surface
- C ABI interop, `extern fn`, C header generation, structured ABI dump/verify
  with starter layout coverage for field offsets, scalar mixes, arrays,
  pointers, by-value structs, nested structs, fixed-width integer C mappings,
  and extern signatures
- Additional Linux distributions, interpreters and architectures,
  direct executable callbacks and packed C records
- Borrow/mutability diagnostics
- `fmt`, `lint`, LSP source, VS Code snippets, and curated examples are
  checked by the public developer-experience suite. Broader formatting and
  diagnostics coverage remains open.
- `io`, `str`, `math`, `vec`, `arena`, `time`; imports plus selected native
  executable smoke for raw/wrapped/line/stream file IO, directory lifecycle,
  direct `dir_list`, raw/public recursive listing and glob, portable paths,
  many-argument calls, fixed-width integer truncation/load extension, math
  helpers, math edge behavior, string transforms,
  empty-replace string behavior, vector reserve/fill guards, arena
  alignment/release guards, process run/output capture, `time`
  clock/sleep/UTC/local-date helpers, deterministic
  `net` URL, DNS, HTTP parser, route, auth/cookie, chunked response helpers,
  keep-alive HTTP response reads, socket options, IPv4 literal socket bind
  hosts, localhost TCP/UDP connect wrappers, and local HTTP client/server route
  execution are gated across both primary x64 targets. Windows/Linux x64
  direct-native TCP loopback socket send/recv is gated separately while
  DNS-backed sockets and public-network HTTP coverage remain beta backend gaps.
  VM/runtime gates also
  cover sorted recursive directory listing and raw glob filters.
- `net`, `tls`, `tezzserve`, `tezzapi`
- `actor` operations beyond the scoped guarantees include supervisor policy
  management and OTP-style app helpers. Preemptive scheduling, durable
  replay after process loss and arbitrary live module loading remain open.
- `tezzdb` and `tezzdbql`
- `llm_core`; f64/f32 API-shape CPU transformer primitives, f16/bf16 storage
  lane matmul with f32-style accumulation, signed int8/uint8/q4 quantized
  matmul, calibration metadata, KV-cache/decode helpers, numerical accuracy
  helpers, and fail-closed GPU/NPU backend gates are covered by source-visible
  check, bytecode, benchmark, and native smoke fixtures on the current
  Windows/Linux x64 path. This is a kernel foundation, not a full production
  LLM training or serving contract.
- `mind` and `trainer`; TezzMind forward/training/checkpoint evaluation is
  currently Windows-native gated. Linux native `mind` lowering is skipped by the
  POSIX smoke runner until the backend issue is fixed, so TezzMind must not be
  claimed as primary-target native complete.
- GUI modules on supported host platforms

## Capabilities requiring additional evidence

These are intentionally not part of the stable compatibility contract yet:

- `gpu` and `npu`
- `tensor`, `nn`, `llm`, `tokenizer`, `tts`, `stt`
- `kernel`, `os`, `arduino`, `raspi`
- Cross-target GPU lowering
- Bare-metal build flows
- Any runtime path that depends on optional native backends

Experimental modules should be imported directly by projects that accept that
risk. They should not be treated as guaranteed production APIs.

## Compatibility Rules

- Stable APIs should preserve source compatibility within the same major API.
- Document changes to APIs still under verification. These APIs do not yet
  carry a migration guarantee.
- Runtime-backed modules must document whether they use a real backend, a CPU
  fallback, or a stub on each platform.
- Benchmark claims must include source-visible fixtures plus CSV/metadata output
  from the public harness; bytecode, native build, native run, and external
  language comparisons must remain separate.
- Broad replacement claims must stay inside the boundaries documented in
  `docs/TRUST_BASELINE.md`.

## Near-Term Hardening Checklist

- Add parser and type-checker snapshot tests.
- Continue expanding ABI layout tests beyond the starter structs, arrays,
  pointers, by-value structs, and function signatures.
- Add native executable stress tests for Windows and Linux x86_64 beyond the
  current hello, loop/math, math-module, string, struct, raw/wrapped/line/stream
  file IO, directory lifecycle, recursive listing, portable path, vector,
  arena, process, time smoke, and deterministic-output reliability fixtures.
- Add DNS-backed socket and public-network HTTP smoke tests before promoting
  networking.
- Add module-level stdlib checks for each public module.
- Add docs for every stable public function.
- Publish benchmark and platform support matrices.
