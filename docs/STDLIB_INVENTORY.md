# TezzNative Standard Library Inventory

This inventory gives each public module an explicit maturity label. The goal is
to keep the standard library useful without letting experimental APIs weaken
trust in the stable core.

## Importing a library

`tezz init` records the selected SDK in `tezz.mod` as `sdk_version`.
Import a bundled module by name, such as `str` or `str.utf8`. The compiler
reads it and its transitive imports from the installed SDK's `lib` directory.
Only third-party packages need individual dependency entries in new projects.
See [Package Trust](PACKAGE_TRUST.md) for lockfile and migration details.

```tezz
import "str"

fn main() -> int:
  say str.str_count("one two one", "one")
  ret 0
```

An earlier hosted audit checked 244 sources on Windows ARM64 and Linux ARM64.
The [T3 inventory](../TEZZ/tests/core_t3/inventory.py) checks the current SDK
separately. Of 360 sources, 354 build as isolated imports for TEZX. The compiler
rejects the freestanding modules `hardware`, `arduino.uno` and `raspi.pi3` and
the retired entry points `kernel`, `arduino` and `raspi`. Unused functions can
be omitted. Use the following table to select executable APIs.

## TEZX x64 and portable core

These private SDK modules are experimental. Import only the component you need.
The [T3 report](TEZX_T3_MEMORY.md) separates execution, successful compilation
and expected diagnostics. Hosted maturity labels below still apply to hosted APIs.

| Area | Executed portable subset | Provider or follow-up |
| --- | --- | --- |
| Strings and Unicode | `len`, `strcmp`, `str.str_eq`, `str.str_cmp`, [core.text](../TEZZ/lib/core/text.tn) over `str.utf8` and `str.grapheme` | `str.str_dup` needs a hosted allocator. Keep text storage alive for borrowed views. |
| Collections and memory | [core.memory](../TEZZ/lib/core/memory.tn) with checked sizes, a bounded vector, arena or injected allocator, handles and maps | Hosted `vec.vec_new` and `arena.arena_new` use malloc. OS handle adapters follow in T5. |
| Undo and redo | [core.history](../TEZZ/lib/core/history.tn) stores 32 small value snapshots inline | The caller chooses transaction boundaries and serializes edits. |
| Preferences | [core.preferences](../TEZZ/lib/core/preferences.tn) stores 32 signed integer values with presence and revision tracking | Experimental. Persistence and write ordering belong to the application's storage provider. |
| Async storage | [core.storage](../TEZZ/lib/core/storage.tn) runs one preference request per scoped service | Trusted provider, caller-issued capability and cooperative cancellation. |
| UI state | [core.ui_state](../TEZZ/lib/core/ui_state.tn) publishes transferable snapshots with revision checks | Experimental. Requires an owner entry point. |
| Reactive UI | [core.state](TEZZSTATE.md) stages edits and derived values, then routes coalesced changes to control IDs | Experimental. 32 fields and 32 subscriptions per UI owner store. |
| Math and localization | `math.gcd`, `math.clamp`, [core.numbers](../TEZZ/lib/core/numbers.tn) for integer parsing, formatting, digit grouping and integer square root | `math.atan2` has a compile probe. Full locale data and collation belong to a later SDK extension. |
| Time | [core.calendar](../TEZZ/lib/core/calendar.tn) converts POSIX seconds with an explicit offset | `time.now` needs a clock provider. T4 owns monotonic time and waits. Time zone rules need a later data provider. |
| JSON | [core.json](../TEZZ/lib/core/json.tn) validates spans and emits token events | Hosted DOM parsing reaches `tn_decimal_f64`. Decimal conversion and mutable documents need a target adapter. |
| Regex | Hosted `regex` only | Compilation needs malloc. Revisit with a bounded allocator and match limits after T4. |
| XML and compression | No general portable API qualified | Later extensions need parser limits and bounded streaming codecs. T6 accepts uncompressed WebSocket frames and identity HTTP content coding. |
| Database | Hosted `tezzdb` only | `db_open` reaches `free`. Require T5 file, locking and durability adapters before database qualification. |
| Networking and streaming | [T6](TEZX_T6_NETWORKING.md) portable endpoint policy, HTTP/1.1 framing, resumable downloads and WebSocket frames | Hosted providers implement DNS, TCP, UDP, HTTP(S) and WS(S). The TEZZOS preview retains its fixed HTTPS grant. |
| GUI | [T7](TEZX_T7_GUI.md) sessions, collections, editing, scaling, versioned frames, [glass and HD fonts](TEZX_T7_GLASS.md) | Portable software composition, hosted rendering and Windows fallback tests. TEZZOS still uses its V1 provider. |
| Media and graphics | [T8](TEZX_T8_MEDIA.md) PCM streams, RIFF PCM16, progressive Y4M, audio clock, cues, XRGB32 operations and fences | Portable software. Hosted C providers cover FLAC and MP3. Hardware readback is a separate Windows fixture. |
| DMA ownership | [T8 systems](../TEZZ/tests/media_t8/system/README.md) mapping generations, maintenance spans, ordering and quiescence | Single owner. Device access and cache maintenance require a provider. |
| Private SDK services | [core.providers](../TEZZ/lib/core/providers.tn) checks negotiated versions, operation arguments, permissions and optional providers | [T9 catalog](../TEZZ/tests/packages_t9/providers/README.md) covers 74 bindings. Only the host enforces grants and validates live handles and memory. |
| Media providers | [media.delivery](../TEZZ/lib/media/delivery.tn) negotiates media, surface completion and DMA handback independently | The host supplies verified and available operations. Missing support preserves the software or disconnected path. |
| Cryptographic services | Hosted TLS and OTP only | T6 exercised Schannel and OpenSSL. `tls.last_error` and `otp.random_u32` remain explicit TEZX provider rejections. |

## Preferences

Import `core.preferences` and create one `Preferences{}` per owner. Keys range from 0 to 31. A successful `read` may return zero. Missing and invalid keys return distinct errors. Only effective changes to `put` and `remove` advance the revision. Overflow returns `PREF_OVERFLOW` without wrapping.

1. Call `snapshot()` to obtain a value copy. Send only its 264 bytes to storage. Keep the revision as local completion metadata. The bytes contain ASCII TP, version 1, a reserved zero, a 32-bit presence mask and 32 signed 64-bit slots, all numbers little-endian. An absent slot contains zero.
2. Serialize provider writes and call `acknowledge(packet.revision, status)` on completion. Only success for the current revision clears `dirty()`. For example, acknowledging revision 1 after editing revision 2 returns `PREF_STALE` and leaves revision 2 dirty. This check cannot undo reordered writes on disk.
3. Capture `revision()` before reading from storage. Call `restore(expected, packet, actualSize)` using that captured revision and the actual byte count. A stale read or invalid packet leaves the model untouched. A successful replacement advances the revision and marks it saved.

The module performs no I/O. See the [round-trip and failure cases](../TEZZ/tests/regression/libraries/preferences.tn) and [layout example](../TEZZ/examples/dx/isolated_tile.tn).

## Asynchronous preference storage

Create one `core.storage.open_service()` per model and storage capability. Submit a provider, positive capability, `STORAGE_READ` or `STORAGE_WRITE`, and the current `Preferences.snapshot()`. The service validates the packet and returns a positive local ticket or a negative error. Only a write sends the packet contents to the provider. Keep the association stable. Two owners with identical packets and revisions cannot be distinguished. Tickets expire when a service closes.

The provider receives a `StorageRequest` by value. It must enforce access policy, perform the actual read or write and return a `StorageReply` with zero status and exactly 264 bytes transferred on success. Use a negative terminal error on failure. The service treats positive statuses and the reserved `STORAGE_PENDING` as protocol errors. An integer alone supplies no access to the filesystem. Keep callbacks short on cooperative TEZX tasks. A blocking provider can delay the entire event loop.

Call `poll(ticket)` on each event-loop turn. Pending means return to the loop. A stale ticket ends the request. Zero means call `apply(ticket, &owner)` to join and consume the reply once. A successful read replaces the model and a successful write acknowledges it only if both the revision and the original bytes still match. In an `@ui` handler, use a local copy of the current model for the address-taking step and publish only on success.

On cancellation, continue polling until collection or let scope exit cancel and join the child. Already committed provider writes can survive cancellation. The [service tests](../TEZZ/tests/concurrency_t4/hosted/preference_service.tn) include stale reads, wrong models, denied access, malformed packets, teardown and late cancellation. The provider in these tests uses synthetic data.

## UI components

[TezzUI](TEZZUI.md) adds keyed trees, [adaptive layouts](TEZZLAYOUT.md), reactive navigation and tiled rendering through `gui.ui`, `gui.scene` and `gui.render`. [TezzMotion](TEZZMOTION.md) supplies reversible timelines and glass materials with provider-controlled accessibility and performance settings.

The experimental [component gallery](TEZZGALLERY.md) combines `gui.choices`, `gui.actions`, `gui.gallery` and `gui.kitbatch`. [Presentation recovery](TEZZACCELERATION.md) lives in `gui.acceleration`. These APIs share TezzKit's single-owner model and require a platform provider for display and device access.

[TezzKit](TEZZKIT.md) provides frame-backed controls, input routing, a tile painter and a two-frame example. [TezzText](TEZZTEXT.md) shares glyph runs between drawing and editing geometry. [TezzGraphics](TEZZGRAPHICS.md) documents surface lifetimes and vector painting. The portable components can run offscreen.

## Value history

Import `core.history` for single-owner undo and redo. Record a snapshot after
each completed edit, grouping related changes such as a drag into one edit.

```tn
import "core.history"

fn main() -> int:
  let sizes = core.history.start(12)
  sizes.record(14)
  let previous = sizes.undo()
  if result_is_err(previous) || result_value(previous) != 12: ret 1
  sizes.record(18)
  if sizes.redo_count() != 0: ret 2
  ret 0
```

`ValueHistory<T:Sized + Copy>` keeps 32 states including the current one.
`record` discards the redo branch and evicts the oldest state at capacity.
Repeated values count as separate edits. Use `undo_count()` and `redo_count()`
to enable controls. `current()`, `undo()` and `redo()` return `Result<T,int>`.
A missing state returns error `-1` without moving the cursor. `clear()` resets
the history logically. The next record becomes its initial state.

The ring allocates no heap storage. Each edit copies one value, so keep
snapshots small, especially on the stack. `Copy` excludes scoped owners but
copies pointers and strings shallowly. Use self-contained values or stable
IDs with separately managed lifetimes. Clearing leaves old bytes in private
slots. Avoid sensitive data. See the [wraparound and branching tests](../TEZZ/tests/regression/libraries/value_history.tn).

## Labels

| Label | Meaning |
| --- | --- |
| Stable Candidate | Suitable for near-term hardening and compatibility tests. |
| Beta | Useful today, but needs more tests and platform notes. |
| Experimental | API or runtime backend may change. |
| Internal/Tooling | Used by tooling, packaging, or specialized workflows. |

## Stable Candidates

| Module | Purpose | Next Hardening Step |
| --- | --- | --- |
| `std` | Common prelude and helpers | Import smoke is gated; keep imports predictable and consider separating experimental imports later. |
| `io` | Files, paths, streams, basic OS IO | Raw file read/write, File wrapper open/write/read-line/write-line/flush/seek/tell/close, BigFile chunk reads, StreamWriter flush/close behavior, portable `file_size_bytes`, file exists/delete/rename, directory exists/make/remove, failed-open/null guards, EOF behavior, portable path helpers, direct `dir_list`, raw/public recursive listing and glob, and process run/output capture are native-smoke gated on Windows/Linux x64. VM/runtime gates cover sorted recursive listing and raw glob filters. |
| `str` | String helpers | Native search, prefix/suffix, trim, case, slice, replace, repeat, pad and parse are gated. Search and replacement reuse measured ranges, and count and replacement consume matches without overlap. |
| `json` | UTF-8 JSON parsing, serialization, document mutation, Pointer, Patch, and Merge Patch | See [JSON API](JSON.md) for ownership, errors, numeric rules, and limits. |
| `math` | Numeric helpers | Native integer, float, divmod, aggregate, dot-product, divide-by-zero/null-output, `smoothstep`, and quadrant `atan2` smoke is gated. |
| `time` | Time and sleep helpers | Import smoke plus native clock/sleep/UTC/local-date smoke are gated on Windows/Linux x64; ownership of `date_now` backend output remains backend-defined. |
| `vec` | Dynamic vector utilities | Native integer vector push/get/set/pop/free smoke is gated; reserve/fill null guards and reserve growth are edge-gated. |
| `arena` | Arena allocation helpers | Native allocation/alignment/strdup/mark/release/reset smoke is gated; wrapped buffers, invalid alignment, and future-mark release failures are edge-gated. |

## Beta Modules

| Module | Purpose | Next Hardening Step |
| --- | --- | --- |
| `net` | TCP, UDP, HTTP helpers | URL parsing, DNS endpoint helpers, HTTP parser/routing/auth/cookie utilities, chunked response decoding, keep-alive `Content-Length`/chunked response reads, and Windows/Linux x64 native socket/HTTP smoke are gated. IPv4/IPv6 loopback, socket options, async TCP/UDP and caller-context async HTTP are also exercised on Linux ARM64; add DNS-backed socket and public-network HTTP tests next. |
| `tls` | TLS runtime wrappers | Certificate trust, DNS/IP identity, minimum versions, pins and timeouts have local-certificate regressions; see `TLS.md` for tested backends and limits. |
| `tezzserve` | HTTP/server helpers | Add route, JSON, static file, and websocket smoke tests. |
| `tezzapi` | REST API framework | Add request/response validation examples. |
| `tezzdb` | Embedded database | Regression coverage includes overflow pages, deep tree splits, corrupt pages, metadata capacity, transactions, rollback, write errors and sealed redo recovery. The format holds 102 tables. Logical transactions do not promise power-loss durability or concurrent-writer isolation. Secondary index column definitions are not persisted in v2; reopen disables those indexes and queries remain correct by scanning. |
| `tezzdbql` | Query layer for TezzDB | Parse the entire statement before mutation; reject malformed input and missing parameters. Regressions cover exact predicates, actual primary keys, JSON escaping, preserving untouched update fields and cursor failures. |
| `actor` | Local actors, mailboxes, supervision, node metadata, and OTP-like app helpers | Local in-process spawn/send/receive, mailbox matching, restart supervision, hot version tags, and fail-closed remote node sends are native-smoke gated; add real scheduler, network distribution, and hot module replacement before promotion. |
| `llm_core` | Dtype-explicit CPU transformer primitives, quantized matmul, KV/decode helpers, and fail-closed backend gates | f32 API shape, f16/bf16 storage lanes, int8/uint8/q4 matmul, tensor/KV descriptors, tokenizer byte fixtures, tiny decoder rules, and benchmark source are gated; add true packed/accelerated backends, mmap model format, real tokenizer compatibility, and published performance data before claiming production LLM support. |
| `mind`, `trainer` | TezzMind tiny on-device transformer and training prototype | Forward/generation/training/save-load, frozen checkpoint compatibility, and trained checkpoint evaluation are native gated on Windows/Linux x64. Add held-out quality metrics, tokenizer integration, and performance reports before promotion. |
| `gui`, `gui_win` | Host GUI APIs | Win32, Linux X11, and native Wayland provide window lifecycle, input, and framebuffer drawing. The selected window exposes backend and service capabilities. The macOS desktop backend remains open. [GUI contract](GUI_CORE.md#desktop-application-contract) |
| `tzgui`, `tzcss`, `tzgui.app`, `tzgui.work`, `tzgui_native` | TezzNative desktop UI | The retained stack provides keyed components, absolute, Flex and Grid layout, TCSS styles, focus, damage tracking, and accessibility. The app loop manages independent windows, timers, scoped worker completion, and custom painting. `tzgui_native` exposes native windows and optional platform controls. |
| `tzui`, `tnui`, `tezzui`, `wm` | UI compatibility modules | Existing APIs remain available. Start new retained desktop applications with `tzgui` and `tzcss`. |
| `task` | Worker-backed tasks and async functions | Lifecycle, cancellation, timeouts, shutdown, callback results, pointer borrowing, and VM/native behavior are specified in `TEZZC/docs/LANGUAGE_CONCURRENCY.md`; conformance covers Windows x86-64 and Linux ARM64. macOS and Windows x86 runtime imports are rejected. |
| `event` | Independent fixed-capacity FIFO queues | Initialize each queue with `tz_event_queue_init`. Storage is inline. Clear preserves the dropped count, and a full queue rejects new entries. Synchronize concurrent access externally. Rebuild precompiled code that embeds the previous `TzEventQueue` layout. |
| `mmap`, `sys`, `frame` | Systems/runtime helpers | Add per-module ownership, failure behavior, and platform matrices before promoting these APIs. |

## Experimental Modules

| Module | Purpose | Required Before Promotion |
| --- | --- | --- |
| `gpu` | GPU runtime hooks | Backend availability matrix and explicit unavailable-backend tests. |
| `npu` | Reserved dedicated NPU runtime interface | No provider is implemented. The typed x64 VM/native ABI reports unavailable and never substitutes CPU or GPU execution. |
| `tensor_bridge` | Explicit owning f64/f32 CPU copies | Preserves shapes and logical view order; rejects incompatible metadata/finite overflow and requires explicit gradient detachment. See `AI_COMPATIBILITY.md`. |
| `tztensor`, `tzautodiff`, `tzcpu`, `tzgpu` | Binary32 tensor storage, tape and kernel interfaces | CPU shape, gradient, conversion and vision-kernel regressions pass. CUDA execution needs separate complete-artifact validation; CPU CNN calls reject GPU handles. |
| `tensor` | Native tensor math, views and reverse-mode differentiation | Numerical and finite-difference regressions cover broadcasting, views, reductions, gradient accumulation, repeated backward and ownership. These checks do not establish every device backend or arbitrary model's correctness. |
| `nn`, `llm`, `tokenizer` | AI/LLM experiments | Byte-token known answers are gated; stable model/tokenizer formats, compatibility tests, and performance notes must build on the gated `llm_core` and TezzMind verification lanes instead of untested backend assumptions. |
| `tts`, `stt` | Native English speech prototypes | Native model training/checkpoint/inference paths use only LJSpeech for this prototype. No OS, remote or substitute-model fallback. STT accuracy is not suitable for general speech and TTS intelligibility is unverified; see `SPEECH_TRAINING.md` for data splits, commands and measured results. |
| `stt_temporal` | TezzNative-defined temporal convolution/CTC model | Model composition, backward pass, optimizer orchestration and checkpoints are `.tn`. CPU and explicit CUDA-encoder/CPU-CTC execution use native kernels; numerical checks do not establish recognition quality. See `SPEECH_TRAINING.md`. |
| `os` | Operating system helpers | Separate hosted and freestanding contracts and target matrix. |
| `hardware` | Shared freestanding UART, time/delay and IRQ-state services | Explicit native C-IR hardware profiles have emulator gates; hosted/default imports are rejected. Physical boards and broad peripheral coverage remain unverified. |
| `arduino.uno` | ATmega328P / UNO R3 profile | simavr checks GPIO, ADC, EEPROM, UART, timers and IRQ state. Integer-only; float storage/operations are rejected by this AVR toolchain. Respect flash/SRAM/stack budgets and Timer0 ownership; see `HARDWARE_UNO.md`. |
| `raspi.pi3` | Pi 3B AArch64 GPIO and UART setup | QEMU checks GPIO register state, UART TX/RX, counters and FP operations. No Pi 4/5, RP1, Pico, hosted Linux device-node API, or broad peripheral promise. |
| `kernel`, `arduino`, `raspi` | Unavailable legacy hardware facades | Their broader proposed interfaces still reject imports. New profile modules do not enable these old facades; see `PLATFORM_SUPPORT.md` for exact targets and gaps. |
| `cyber`, `intrin`, `simd` | Specialized acceleration/security helpers | Capability checks and fallback behavior. |

## Internal Or Tooling Modules

| Module | Purpose |
| --- | --- |
| `tnx` | Package/metadata style helpers. |
| `tezzinstall`, `tezzsetup` | Installer and setup flows. |
| `tnauto`, `tsm` | Automation and service management helpers. |
| `data`, `color`, `tzimage` | Supporting utility modules that need examples before stable promotion. |

## Compatibility and deployment notes

The hardware profiles cross-compile C IR into actual target firmware, then run
an explicitly selected simavr/QEMU test environment. This is a source-checkout
Linux/WSL workflow; no physical-board or all-architecture compatibility claim
is made. The non-AVR profiles test binary32/binary64 plus reduced-format
conversion/arithmetic boundaries through C lowering. All AVR runtime floats
are rejected by its integer-only profile. Profile
imports require the matching target plus `--freestanding`. See
`PLATFORM_SUPPORT.md` for commands, peripheral limits and memory budgets.

Large library implementations live in package subfolders with public facades.
Package-file manifests cover each component's checksum; distribution and both
installers preserve the complete dependency tree. The packaging gate rejects
missing or mismatched mirrors and library source files exceeding 1,000 lines.

The SDK `result` module uses concrete `ResultInt` and `ResultF64` types, with
`ok`/`err` factories and a typed mapping callback. Its former `Result(T)` syntax
was never supported by the parser. Error strings are borrowed; failed
`result_expect` calls terminate with a nonzero status.

The raw `fread` and `fwrite` interfaces return byte counts in the VM and hosted
native runtime. Their names resemble C functions, but C element-count return
values are not this language's contract.

TezzDB password records use salted PBKDF2-HMAC-SHA256, and sessions use random
tokens stored as hashes with a one-hour expiry. Old unsalted password records
and predictable session tokens are rejected. Applications must reset those
passwords through their own verified recovery flow and require a new login;
there is no automatic acceptance of the old credential formats.

The SDK `tezz_http_server` is a loopback static-file development server. It
checks local Host/Origin values, escapes generated HTML, rejects private paths,
and resolves existing symlinks inside the document root. Keep that root under
trusted control; it is not a sandbox for concurrent untrusted filesystem
writers. Its old unauthenticated database and OTP demonstration endpoints now
return explicit errors. Application authorization, OTP enrollment and replay
state must be designed before those endpoints can be enabled.

## Promotion Rules

A module can move toward Stable Candidate only when:

- public functions have signatures and examples.
- ownership and error behavior are documented.
- platform support is explicit.
- smoke tests exist.
- experimental backend dependencies are isolated or clearly optional.

## Immediate Improvements

1. Keep adding deeper edge smoke tests as APIs graduate; the current stable
   candidate slice has native `io`/`str`/`math`/`time`/`vec`/`arena` coverage,
   including chunked stream IO and focused math/string/vector/arena edge gates.
2. Document backend availability and explicit error behavior for `gpu`, `npu`,
   `tls`, and GUI modules.
3. Reduce default prelude risk by separating stable and experimental imports.
4. Keep the curated `examples/dx` programs aligned with stable-candidate module
   behavior and the developer-experience gate.
5. Keep this inventory synchronized with `tezz.mod` and `lib/`.
6. Grow `llm_core` from CPU correctness primitives into real model IO,
   tokenizer compatibility, packed/accelerated dtype backends, and published
   performance gates before any production LLM claim.
7. Grow `actor` from local deterministic actors into scheduler-backed actors,
   remote distribution, and benchmarked service-runtime gates before any
   Erlang/OTP-scale claim.
