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

Windows x86 executables support unsigned 64-bit division, remainder, and
logical shifts. The regression also covers wide multiplication, signed
comparisons, arithmetic shifts, and calls after parameter optimization. It
passes on the Intel x64 PC through WOW64. Native x86 programs that need shared
TezzNative runtime imports receive a build diagnostic. The x86 SDK supplies
those services through the bytecode and IR execution paths.

Generated C and the CUDA host lane pass conversion, aggregate, function
pointer, and UTF-8 checks under UBSan on x64 and ARM64 Linux. Invalid emitter
input fails before an artifact is written. An emitted CUDA kernel passed
542,400 conversion checks on the RTX 3060, including thread-indexed memory
access. The HLSL fixture compiles to DXIL with DXC. Unsupported HLSL syntax
produces a source-located diagnostic before emission.

The [platform support matrix](PLATFORM_SUPPORT.md#compiler-and-runtime) records
the completed installation and execution checks for the five Windows and
Linux packages. Apple Silicon and Intel macOS SDK archives now pass
cross-build, architecture, relocation and checksum checks. `buildexe` links
hosted programs against architecture-matched SDK dylibs for both macOS
targets. The cross-link gate covers globals, direct and indirect foreign
calls, async runtime imports, packaged runtime relocation and diagnostic
paths that preserve prior outputs.

Phase 5 implementation is complete. Execution and clean-install testing on
macOS are deferred because there is no macOS test host. The macOS packages
remain preview artifacts.

## Phase 6: Language server

- Reuse compiler symbol and type information for contextual completion, hover, diagnostics, and navigation across modules. Add end-to-end LSP checks through the installed VS Code extension.

VS Code extension 2.1.1 and the SDK's `tezzc lsp`, `tezz lsp`, and
`tezz_lsp` entry points use the same native stdio server. Completion uses
the compiler's active scope and receiver type. Hover and Go to Definition
use resolved declarations and signatures. Diagnostics use UTF-16 columns
and reflect open buffers for both the entry file and its imports. Each
compiler check stops at its first fatal diagnostic.

The stdio conformance test checks unsaved imports, completion recovery,
navigation, diagnostic ranges and clearing, and initialization and
shutdown. It runs from CTest when the workspace has the conformance suite
and as part of the SDK install check. On the Intel Core i5-12400F, Windows
x64 and x86 MSI payloads and the Linux x64 SDK archive passed these
checks. The installed VSIX passed end-to-end on Windows x64 and ARM64.
The extension can launch an explicitly configured stdio server or fall
back to `tezz_lsp` in an older SDK.

## Tensor and machine learning work before Phase 7

TEZZC's contiguous f64 matmul now uses a shared tiled C kernel in the native
runtime and the VM. The public tensor library uses exact causal masking,
checks indices per axis, and supports scalar and strided extrema
reductions. TEZZC also lowers field reads on returned aggregate values.

The [TEZZC tensor intrinsics](TEZZC_TENSOR_CORE.md) add compile-time
shape checking and mixed f16, bf16, f32, and f64 CPU execution over
fixed arrays. They cover matrix multiplication, dense layers,
activations, reductions, classification and regression loss,
explicit gradients, and SGD.

Elementwise arithmetic and matrix batch dimensions now broadcast using
compiler-computed strides. Explicit gradients can use `tensor_sum_to`
to reduce broadcast axes with compensated f64 accumulation.
RMSNorm and LayerNorm now have mixed-precision CPU forward kernels and
explicit gradients for inputs and affine parameters. Finite-difference
tests exercise the backward kernels.
Fixed arrays now support rotary position embeddings and their explicit
input gradients. The dynamic tensor library uses the same C rotation
kernel for rank 2–4 and strided views, including distinct query and
key head counts. The combined tensor smoke test also exposed an ARM64
native float-printing stack overwrite, fixed on Windows and Linux.
The dynamic `tensor_rotary` operation also supports rank 2–8 views and
accumulates its input gradient through the existing tape without saving
the forward tensor values.
Scaled dot-product attention now has CPU forward and explicit gradient
intrinsics for fixed arrays. The dynamic library records one attention
operation and uses the same kernels for strided inputs, causal masks,
and grouped query heads. Forward and backward use row-sized probability
scratch space.

| Area | Current contract | Remaining work |
| --- | --- | --- |
| Storage and ownership | Managed tensors use reference-counted storage and CUDA allocations record their owning ordinal. The f32 and f64 SDK bridges share values, offsets, strides, and gradient storage on CPU and CUDA. | Expand CUDA dispatch for legacy f64 SDK numerical operations. |
| Compiler-visible dynamic shapes | `Tensor<dtype, rank>` checks rank and dtype. Shape annotations constrain individual axes. TEZZC infers literal slice extents, checks known conflicts at compile time, and validates dynamic slice bounds on CPU and CUDA. | Extend typed dynamic tensors to more kernels and devices. |
| Autograd | Tracked casts propagate between f64 and the f32 family on both devices. f16 and bf16 training uses f32 adjoints. f64 convolution and pooling use f64 adjoints on CPU and CUDA. Typed slice backward maps gradients into the original tensor. Typed AdamW and momentum SGD update dense and strided parameters on CPU and CUDA. | Extend the typed optimizer suite. |
| Accelerator dispatch and backward | CUDA reads strided operands directly in elementwise arithmetic, transpose, activations, matrix multiplication, linear layers, convolution, and pooling for all four floating-point dtypes. Slice gradients scatter into the parent. Eligible f16 and bf16 forward GEMM uses Tensor Cores for strided inputs and partial tiles. | Extend direct strided dispatch to more kernels and integrate a training-capable NPU provider. |

## Phase 7: Self-hosting in TEZZ

- Build the TezzNative compiler front end, IR, and initial backend under `TEZZ/`. Use TEZZC to compile the first stage and have that stage compile the next stage.
- Run the same language conformance corpus against both stages and document the remaining C runtime and bootstrap dependencies. Require repeatable bootstrap builds before advertising self-hosting.

The first component is a TezzNative lexer under `TEZZ/compiler/`. Its
tokens carry the kind, byte offset, length, and one-based source location.
The bootstrap executable exposes `lex <source.tn>`, and the lexer
conformance test compares token kinds, locations, and lengths against
TEZZC. Literal value decoding, parsing, type checking, IR, code generation,
and a repeatable compiler-to-compiler bootstrap remain Phase 7 work.

Use the TEZZC host compiler to inspect the bootstrap's tokens. The bytecode
command also works on Windows x86.

```sh
tezzc run TEZZ/compiler/tezz.tn --bc -- lex benchmarks/tezz/startup.tn
```

Each phase closes with documented contracts, positive and negative tests, and passing gates for the backends and packages it advertises.
