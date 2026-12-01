# TezzNative remaining implementation phases

This roadmap follows the core language audit. TEZZC remains the C bootstrap compiler and runtime. TEZZ contains the TezzNative standard library, tooling, and future self-hosted compiler.

## Before Phase 1: JSON

Status: implemented and covered by Windows and Linux bytecode, IR, and native
regressions. See the [JSON API and format limits](JSON.md).

- Provide a standard `import "json"` module with strict UTF-8 text parsing and serialization, a typed value tree, byte-offset errors, explicit ownership, and limits for untrusted input.
- Cover every JSON value kind, signed and unsigned 64-bit integers, finite binary64 values, escaped Unicode, embedded NUL bytes, duplicate-key policy, object and array mutation, iteration, cloning, and equality.
- Add JSON Pointer, JSON Patch, Merge Patch, diff, streaming and event-based I/O, and CBOR, MessagePack, BSON, UBJSON, and BJData codecs. Use `nlohmann/json` 3.12.0 as an API reference and keep the TezzNative API consistent with the standard library.
- Verify malformed input, numeric boundaries, compatibility with the existing SDK functions, and execution on the hosted bytecode VM, IR VM, and native backends.

Standards: [JSON](https://www.rfc-editor.org/rfc/rfc8259), [JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901), [JSON Patch](https://www.rfc-editor.org/rfc/rfc6902), and [JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7396).

## Phase 1: Local conformance and SDK distribution

Phase 1 is complete. The source and clean-install gates run locally on Windows
and Linux. The SDK build reads library sources from `TEZZ/lib` and native sources
from the pinned TEZZC submodule. See the
[local release checks](RELEASE_ENGINEERING.md#local-release-checks).

Verified on Windows ARM64 and Linux ARM64. Both packages passed the HTTP/2
and HTTP/3 listener checks. The Windows MSI was verified by administrative
extraction.

- Run stable-core, regression, ABI, and developer-experience checks on source-built Windows and Linux compilers.
- Package architecture-matched C HTTP/2 and HTTP/3 providers and dependencies in the Windows MSI and Linux SDK. Verify payload hashes, architecture, compiler revision, both CLI names, and HTTP listeners from a clean SDK directory.

## Phase 2: Networking and local web development

Phase 2 is complete. Standalone serving supports single byte ranges and
conditional caching over HTTP/1.1, HTTP/2, and HTTP/3. The
[local web development guide](DEVELOPER_EXPERIENCE.md#local-web-development)
describes application-owned routing and logging.

The Windows MSI and Linux archive can bundle the HTTP/2 and HTTP/3 client.
The clean-SDK interop gate was verified on Windows and Linux ARM64 for
bytecode, IR, and native execution. See the
[HTTP/3 client release instructions](RELEASE_ENGINEERING.md#bundle-the-http3-client).

The [HTTP/1.1 stream API](DEVELOPER_EXPERIENCE.md#stream-http11-request-and-response-bodies)
provides bounded request and response bodies over TCP and TLS with backpressure
and cancellation. The [HTTP/2 and HTTP/3 body API](DEVELOPER_EXPERIENCE.md#stream-http2-and-http3-bodies)
streams requests and responses through the native application listener.
Applications can also open and accept
[WebSockets over HTTP/2 and HTTP/3](DEVELOPER_EXPERIENCE.md#websockets-over-http2-and-http3).

The [versioned HTTP client](DEVELOPER_EXPERIENCE.md#stream-http2-and-http3-client-bodies)
streams fixed-length and unknown-length uploads and bounded downloads over
HTTP/2 and HTTP/3, with synchronous and asynchronous operations.

## Phase 3: Async, cleanup, and classes

Phase 3 is complete. [Task cancellation and shutdown](DEVELOPER_EXPERIENCE.md#task-cancellation-and-shutdown)
covers graceful draining and cooperative cancellation of queued and running
tasks. The regression runs a typed virtual async method through cancellation
and checks that its scoped cleanup executes in order.

[Blocking file and process operations](DEVELOPER_EXPERIENCE.md#blocking-file-and-process-operations)
use a dedicated pool for asynchronous file requests and process helpers called
from tasks. Regression coverage holds a file read or child process open while
the sole coroutine worker runs another task.

[Offloading synchronous calls](DEVELOPER_EXPERIENCE.md#offloading-synchronous-calls)
extends the same pool to typed TezzNative and foreign calls through `offload`.
Regression coverage includes caller-side argument snapshots, cancellation,
nested offloads, generic functions, and virtual methods.

[Checked class construction](DEVELOPER_EXPERIENCE.md#checked-class-construction)
requires complete literals for classes that opt in with `@checked_init`.
The compiler carries the requirement through embedded bases, arrays, and
generic specializations, and checks that factories return a value on every path.

[Scoped class ownership](DEVELOPER_EXPERIENCE.md#scoped-class-ownership) adds
deterministic cleanup for single-owner locals with `@scoped`. It uses the
same cleanup order as `defer`. Regressions cover scope exit, loop control,
error propagation, cross-module and generic classes, and async cancellation.

[Moving a scoped owner](DEVELOPER_EXPERIENCE.md#moving-a-scoped-owner) transfers
cleanup responsibility to a new local or a return value. The compiler checks
ownership at control-flow joins and keeps deferred borrows live through their
scope.

[Owning function parameters](DEVELOPER_EXPERIENCE.md#owning-function-parameters)
extend transfers to synchronous calls, including virtual methods and function
pointers. Regressions verify cleanup when later argument evaluation returns
early and when a deferred call captures an owner.

[Owning structs and fixed arrays](DEVELOPER_EXPERIENCE.md#owning-structs-and-fixed-arrays)
support nested ownership, whole-value moves, and cleanup of partially
constructed literals. Regressions also cover member borrows and async task
cancellation.

[Owning derived classes](DEVELOPER_EXPERIENCE.md#owning-derived-classes)
support an embedded owning base, virtual dispatch through a base borrow,
and ordered cleanup across generic and cross-module inheritance chains.
Regressions verify private-base access and partially initialized subclasses.

[Owning Result payloads](DEVELOPER_EXPERIENCE.md#owning-result-payloads) use
the active variant for cleanup and transfer ownership during extraction and
postfix `?`. Regressions cover nested results, partial construction, and
inactive-variant access.

[Captured closure lifetimes](DEVELOPER_EXPERIENCE.md#captured-closure-lifetimes)
cover by-value snapshots and transferred owning environments. Regressions
cover cross-module callbacks, moves, deferred invocation, early exits,
and copyable captures in async tasks. The C ABI conformance suite continues
to check concrete layout and exported function contracts.

## Phase 4: Generics, collections, and text

Phase 4 implementation is complete. [Associated types in traits](DEVELOPER_EXPERIENCE.md#associated-types-in-traits)
are inferred from concrete method signatures and resolved during generic
specialization. Regressions cover nested projections, inherited methods,
source-template packages, and conflicting or ambiguous associated types.

[Runtime trait dispatch](DEVELOPER_EXPERIENCE.md#runtime-trait-dispatch) uses
borrowed `TraitRef` values with explicit associated types. Regressions cover
unrelated receivers, inherited methods and overrides, nested trait
signatures, and borrow lifetimes across scopes and deferred calls.

[Borrowed vector views](DEVELOPER_EXPERIENCE.md#borrowed-vector-views) retain
their backing allocation and hold writes while any checked slice or cursor
is live. The documentation also specifies invalidation for the manual
`Vector<T>` and `Slice<T>` APIs.

[Hash maps](DEVELOPER_EXPERIENCE.md#hash-maps) provide scoped hash tables,
custom hash/equality functions, and owned text keys. Regressions cover
collisions, growth, deletion, replacement, and detached snapshots.

[UTF-8 text operations](DEVELOPER_EXPERIENCE.md#utf-8-text) cover byte access,
scalar validation, counting, slicing, encoding, and cursor iteration. JSON
shares the bounded UTF-8 validator. Regressions cover malformed sequences,
supplementary-plane characters, combining marks, and scalar boundaries.

## Phase 5: Backend and release parity

- Build and package macOS shared runtime imports. Complete Windows x86 unsigned 64-bit operations and decide its runtime import support. Verify advertised generated-C and GPU subsets with positive and rejection tests.
- Keep the support matrix tied to actual execution and fresh installation tests on each supported release target.

## Phase 6: Language server

- Reuse compiler symbol and type information for contextual completion, hover, diagnostics, and navigation across modules. Add end-to-end LSP checks through the installed VS Code extension.

## Phase 7: Self-hosting in TEZZ

- Build the TezzNative compiler front end, IR, and initial backend under `TEZZ/`. Use TEZZC to compile the first stage and have that stage compile the next stage.
- Run the same language conformance corpus against both stages and document the remaining C runtime and bootstrap dependencies. Require repeatable bootstrap builds before advertising self-hosting.

Each phase closes with documented contracts, positive and negative tests, and passing gates for the backends and packages it advertises.
