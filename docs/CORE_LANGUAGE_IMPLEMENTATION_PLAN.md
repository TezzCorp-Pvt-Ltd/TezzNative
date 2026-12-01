# TezzNative core language implementation plan

This plan closes the language and compiler gaps identified in the core audit.
It treats Python and C++ as comparison points, not compatibility targets.
TezzNative remains a statically typed, native-compiled language with concise,
indentation-based source and explicit control over native resources.

## Completion rule

A phase is complete only when its semantics are documented, invalid programs
produce diagnostics, positive and negative regression tests cover the feature,
and every backend advertised as supporting that feature passes the same
conformance cases. A backend that cannot implement a feature must reject it
with a precise diagnostic; placeholder APIs and silent fallback behavior do
not count as implementation.

## Phases

### 1. Classes and object-oriented dispatch

Status: complete for TezzNative's explicit value-class model. Classes have
single-base layout, recursive inherited field/method lookup, per-object virtual
dispatch, cross-module overrides, signature and `final` checks, and safe class
initialization rules. Class factories use ordinary associated `new` functions;
there are no implicit constructors or destructors. Class assignment copies the
aggregate, including its dispatch slots. Resource cleanup belongs to phase 2.
All 24 focused OOP regression cases pass on bytecode and native backends.
Classes can opt in to [checked construction](DEVELOPER_EXPERIENCE.md#checked-class-construction)
with `@checked_init`.

- Give `class` declarations a distinct compiler model instead of treating them
  as structs with a conventionally named embedded field.
- Validate base types, inheritance cycles, field/method visibility, virtual
  initialization, and overrides at compile time.
- Implement single inheritance with correct base layout and pointer adjustment.
- Add explicit `virtual`, `override`, and `final` semantics and runtime dispatch
  through base references. Keep non-virtual calls statically dispatched.
- Define class construction through ordinary factories and aggregate literals;
  keep destruction and resource cleanup explicit and specify those in phase 2.
- Cover interpreter/bytecode and each supported native backend, including
  cross-module base and derived classes.

### 2. Errors and deterministic cleanup

- Status: complete for typed `Result<T, E>`, postfix `?`, and scoped `defer`.
  Result types specialize structurally at use sites and use inline tagged
  payload storage; this does not add general-purpose generics. Constructors,
  tag checks, payload accessors, error-type matching, and all-path return
  validation are implemented. `?` saves the propagated error before unwinding
  active defers. Bytecode/native regressions cover scalar, aggregate, nested,
  and cleanup paths; invalid uses produce diagnostics. Windows ARM64, Linux
  ARM64, and macOS ARM64 code generation/verification cover aggregate Result
  returns. GPU kernels reject Result operations explicitly.
- Scoped `defer` evaluates and captures arguments at registration, then runs
  once in LIFO order for normal block exit, return, `break`, and `continue`.
  Nested scopes unwind inside out. Focused regressions cover each behavior and
  typed error propagation.
- General-purpose generics, exceptions, cleanup during task cancellation, and
  cleanup during process-aborting traps remain outside this phase.

### 3. Generic, statically specialized collections and iteration

- Status: complete for Phase 3's source-template model. It implements
  source-graph and `.tng` package specialization, generic virtual dispatch,
  foundational collections, and iteration. Generic functions and types,
  including methods and generic class inheritance, accept explicit arguments
  and inference; structural traits and built-in bounds are checked on
  specialization. Imported templates specialize in their owning source module
  and concrete symbols/layouts are emitted. C ABI metadata and generated
  headers omit uninstantiated templates and can expose concrete specializations.
  `.tng` packages distribute source templates so consumers specialize them
  during their build; `.tnx` remains a concrete C ABI manifest.
- `Vector<T>` owns its dynamic allocation and `Slice<T>` is a borrowed view.
  `Map<K,V>` owns its arrays, uses linear lookup over `Comparable` keys, and
  copies sized values. `str` ownership and null-termination contracts are
  documented. `Map<K,V>` also supports removal and a borrowed iterator that
  yields key/value entries. Collections use the existing allocator and report allocation
  failure through null/return status; no destructor or automatic lifetime
  system is implied. See `TEZZC/docs/LANGUAGE_COLLECTIONS.md`.
- Fixed-array `for-in`, unsafe structural dynamic-sequence iteration over
  `data:*T` and `len:int`, half-open signed integer ranges, and a user-defined
  `next()->int` / `current()->T` iterator protocol are implemented. Unfiltered
  fixed-array comprehensions remain fixed arrays; filtered or dynamic-sequence
  comprehensions return an owning `*Vector<T>` and require the vector module.
  Iterable expressions run once; counted loops preserve cleanup-aware
  `break`/`continue`; ranges lower without iterator allocation or boxing.
- Core arrays support inferred literals, named fixed-length types, zero-length
  arrays, checked indexing, length queries, concatenation, and element-by-element
  equality. See `TEZZC/docs/LANGUAGE_COLLECTIONS.md`.
- Type parameters can require multiple bounds with `T:BoundA + BoundB`.
  Bounds apply to generic functions, methods, and types. `Sized` and `Copy`
  check the finalized storage layout of concrete type arguments.
  Explicit limits: generic templates require
  source to be available in the import graph or `.tng` package; extern generics
  and generic kernels remain unsupported. See
  `TEZZC/docs/LANGUAGE_GENERICS.md` and
  `TEZZC/docs/LANGUAGE_ITERATION.md`.

### 4. Concurrency and asynchronous I/O

- Status: complete for the documented worker-backed task API and current
  `async fn`/`await` subset on runtime targets (Windows x86-64/ARM64 and Linux
  x86-64/ARM64). Native tasks
  expose queued/running/completed/cancelled states, single-owner join/detach
  semantics, cooperative cancellation, and a
  draining, terminal worker-pool shutdown operation. `join_result` reports
  invalid handles and cancellation through `Result<int,int>` while preserving
  the callback's integer result in `Ok`. `spawn1` and `spawn2` support one or
  two copied integer arguments, while `spawn_ptr` passes a borrowed pointer;
  `wait_timeout` blocks until completion or a bounded timeout without consuming
  the task handle, and native `task.yield()` yields the calling OS thread.
  Concrete `Result<int,int>` callbacks preserve their application result inside
  a separate task-error result. Native runtime `aio_*` file requests run on the
  worker pool and retain borrowed-buffer semantics through
  wait/free; `aio_wait_timeout` provides bounded completion waits. The
  standalone Windows ARM64 backend imports these APIs from `tnrt.dll`; the
  async task conformance executable builds and runs on the ARM64 host. Runtime
  smoke coverage checks concurrent pool startup, queued cancellation, metric
  accounting, detached-task shutdown draining, and async file operations; it
  passed 20 repeated runs.
  The bytecode/IR VM uses the native worker pool for task callbacks and async
  file requests. Each VM task has separate interpreter state and shares program
  globals and explicitly passed pointers; concurrent mutation requires
  application-level synchronization. VM shutdown drains detached callbacks
  before freeing globals. `tezzc run --ir` and both VM regression backends
  exercise the real task runtime, including timeouts and async file operations.
  Native and VM file positioning uses 64-bit offsets; regression and native
  conformance tests cover async reads and writes beyond 2 GiB.
  Linux ARM64 runtime-linked executables resolve imported calls through ELF
  dynamic relocations and use the shared runtime allocator; the full native
  conformance suite passes on the ARM64 host.
  Standalone Windows ARM64 and Linux ARM64 executables import task and async
  file operations from the matching shared runtime; async task and networking executables pass
  on the Linux ARM64 host. macOS and 32-bit Windows executable imports remain
  unsupported.
- The task lifecycle, result/error propagation, cancellation, joining,
  shutdown, and scheduler guarantees are documented in
  `TEZZC/docs/LANGUAGE_CONCURRENCY.md`.
- The VM and native runtime implement the same handle lifecycle and task result
  contract. VM callbacks run on native workers with isolated interpreter state
  and shared globals/pointer memory; callers synchronize shared mutations.
- `async fn` calls with up to two `int` or raw pointer parameters and an
  `int` return type keep their raw handle and integer `await` behavior.
  Other signatures produce compiler-generated `Task<T>` handles, including
  for floating-point, aggregate, pointer, and `void` results. The compiler
  copies by-value arguments into a task frame. Typed `await` returns
  `Result<T,int>`, or `Result<bool,int>` for `void`. Typed handles expose
  status, bounded waits, and cooperative cancellation. The same rules apply
  to generic specializations and associated, instance, and virtual async
  methods. Virtual overrides preserve the async modifier. The synchronous
  `--async=zero` VM option applies to the raw-handle form.
- `task.spawn_future<T>` and `task.join_future<T>` support typed scalar and
  aggregate output through producer callbacks, including wait timeouts and
  cancellation.
- The Windows and Linux runtime suspends coroutine stacks on child await,
  timed task waits, timers, and socket readiness. Tasks resume on their
  original worker. The one-worker regression checks progress during these
  waits in both interpreters and direct executables. Ordinary blocking calls
  still occupy workers, and captured closures remain open.
- Direct runtime imports are validated on Windows ARM64 and Linux ARM64; shared
  runtimes for Windows x86-64 and Linux x86-64 are supported when matching
  libraries are available. macOS and 32-bit Windows direct executable imports
  remain unsupported.

### 5. Networking completeness

- Status: complete for the documented low-level socket API and supported
  runtime targets (Windows x86-64/ARM64 and Linux x86-64/ARM64). Address
  resolution and convenience TCP APIs now select IPv4 or IPv6 sockets;
  connect timeouts cover the connection attempt, listeners support dual-stack
  IPv6 where available, and UDP send/receive preserve address-family behavior.
  Portable single- and multi-socket readiness polling, timed accept, half-close,
  and common socket options are exposed by the `net` module. The contract,
  result codes, timeout limits, address ownership, and platform boundaries are documented in
  `TEZZC/docs/LANGUAGE_NETWORKING.md`.
- IPv4/IPv6 TCP and UDP loopback, invalid arguments, timeout, readiness, socket
  options, and shutdown paths pass in the bytecode VM, IR VM, and native
  executables on Windows x86-64 and Linux ARM64. Existing networking native
  conformance cases cover the established HTTP/TCP behavior. HTTP, TLS, and
  WebSocket support remain separate protocol layers and are not claimed to be
  fully standards-compliant by completion of this low-level phase.
- HTTP response framing checks chunk lengths, extensions, delimiters, trailers,
  and truncated declared bodies. Plain TCP requests handle `HEAD`, and the
  reader handles informational responses and bodyless final status codes.
- Hosted single- and multi-socket polling and connected nonblocking reads and
  writes use a shared reactor. Hostname lookup suspends with a bounded resolver
  thread pool. Timed TCP connects and accepts, TLS handshakes, TLS transport,
  and HTTP/HTTPS request I/O suspend during network waits. HTTPS preserves the
  configured trust and pin policy when applying the request timeout. The
  one-worker tests exercise multiple sockets, hostname lookup, TLS handshake
  timeout and cancellation, and delayed encrypted reads.
- WebSocket client and TCP server connections validate upgrade keys and enforce
  role-specific masking, fragmentation, bounded binary and text messages,
  ping/pong, close frames, and optional origin and subprotocol checks. Clients
  and servers can use TLS. Opt-in per-message DEFLATE uses bounded
  decompression and resets compression state between messages.
- HTTP/2 and HTTP/3 clients use libcurl with strict version checks, binary
  request/response buffers, coroutine readiness, and request deadlines.
  Shared sessions retain connections and multiplex compatible requests.
- HTTP/2 and HTTP/3 server listeners share the TezzNative request API.
  The C provider uses nghttp2, nghttp3, and OpenSSL. HTTP/2 supports TLS and
  cleartext prior knowledge. HTTP/3 uses QUIC and TLS 1.3. The interop tests exercise concurrent streams, binary data,
  request trailers, body limits, and coroutine cancellation.
- `tezz serve` and `tezzc serve` run the embedded local HTTP/1.1 server
  from any directory, with static assets, SPA routing, and automatic
  discovery of a TezzNative `server.tn`. Static projects can also select
  the HTTP/2 and HTTP/3 listeners. Static serving includes directory
  listings, document links, and request logs.

### 6. Backend and toolchain conformance

- Value numbering and loop-invariant motion account for registers with several
  definitions, including tasks created and awaited inside a loop.
- ARM64 Linux runtime imports use the declared parameter and return types to
  assign integer and floating-point registers at the native call boundary.
  Tensor kernel regressions exercise imports that mix both register classes.
  Cross-builds use the target compiler's baseline ISA.
- The IR interpreter uses the shared native call bridge and scalar value
  conversions. It reuses stack slots across loop iterations, allowing the
  exhaustive float conversion regression to run without accumulating
  per-iteration allocations. Source verification runs the IR regression
  suite separately on Windows and Linux.
- Status: complete for the published backend support matrix. The matrix in
  `TEZZC/docs/NATIVE_BACKEND.md` covers the hosted VMs, supported direct
  executable targets, restricted emitters, generated-C paths, and GPU source
  targets. CTest gates verify unsupported runtime imports and unsupported x86
  unsigned 64-bit operations are rejected before executable emission; on
  Windows, they also build and verify an ARM64 async executable.
- A combined regression now exercises imported generic function calls, a
  generic instance method, and an associated generic method from one `main`.
  The previously documented native crash does not reproduce in this checkout;
  the fixture passes bytecode, IR, and native execution on Windows x86-64 and
  Linux ARM64. Keep the regression to prevent the combined case from regressing.
- Fixed the Linux ABI conformance script so it applies the starter C-layout
  assertions only to `starter_abi.tn` and separately validates concrete generic
  type/function metadata. Both Windows PowerShell and Linux shell ABI suites
  now pass for the generic and scalar/aggregate fixtures.
- Added `class_layout.tn` ABI checks for a virtual base slot, inherited base
  layout, an `f64` field, and an associated factory returning the class by
  value. The Windows and Linux ABI scripts both verify field offsets, sizes,
  alignments, function signatures, and generated C declarations.
- The ABI suites validate scalar widths, floating-point fields, nested
  aggregates, generic specializations, class inheritance/vslots, function
  signatures, generated headers, and ABI manifests. Windows x86-64 and Linux
  ARM64 host runs pass; existing CI runs the ABI suite on Windows and Linux.
- Supported direct runtime import paths are covered by the documented Windows
  x86-64/ARM64 and Linux x86-64/ARM64 runtime matrix. Unsupported Mach-O and
  Windows x86 runtime-import combinations fail before writing an executable.
  The restricted x86 emitter reports unsupported unsigned 64-bit division,
  remainder, and right shift before writing output.
- MSVC builds opt into C11 atomics and place multi-configuration executables
  and runtime DLLs in the SDK paths used by the loader and tests. The Visual
  Studio and Clang/Ninja CMake builds both pass their 2/2 CTest gates.
- The Visual Studio VM build uses precise floating point so model evaluation
  preserves NaN and infinity behavior used by the embedded speech runtime.
- The ARM64 emitter now grows its call and address patch table with the
  program. Windows PE relocations use the page containing the entry stub's
  address literal, including when it crosses the page boundary. The full
  Tezz CLI builds as a Windows ARM64 executable using the runtime's HTTP
  download import.
- Linux ARM64 native exit terminates the process and its idle worker threads.
  The Linux x86-64 shared runtime calls emitted async callbacks with the
  generated code's calling convention. Windows x86-64 string output preserves
  its length across the system call that retrieves the output handle.
- Boundaries remain explicit: macOS shared-runtime packaging/imports and full
  Windows x86 unsigned-64 arithmetic are unsupported; generated-C and GPU
  emitters retain their documented target-specific subsets. These paths are
  not advertised as full native runtime targets.

### 7. Diagnostics, standard library contracts, and release gates

- Status: complete for the documented core and release gates. The Windows stable-core gate exposed exponential
  traversal of self-referential pointer types while checking nested `Result`
  values. The semantic walk now tracks visited type nodes; the pointer-cycle
  fixture completes on Windows instead of stalling.
- Corrected stale stable-core case counts to 39 (21 valid and 18 invalid) in
  the conformance, stability, and test-corpus documentation.
- The compiler accepts two or four spaces for block indentation and consistent
  literal tabs. Dedent errors include a source location and help. The formatter
  can convert code indentation between two and four spaces without rewriting
  program tokens. The VS Code rules follow the editor's indentation settings.
- Windows and Linux stable-core conformance pass all 39 cases, and the Windows
  and Linux developer-experience gates pass all 25 cases. Added explicit
  source-position and help-text checks for unknown names, wrong arity, unknown
  modules, and use of moved pointers. The backend gate checks source-position
  and caret diagnostics for an unsupported HLSL loop and verifies the compiler
  leaves no partial output artifact. HLSL generation now stages output until
  code generation succeeds.
- The same cycle-aware type walk removes the earlier legacy AI import
  timeouts: all 30 `sdk_legacy_ai` bytecode/native regressions pass. IPv6
  regression ports now avoid the OS ephemeral range and retry failed binds;
  all eight networking regressions pass, and the IPv6 case passed 10 repeated
  bytecode/native runs.
- Audit and document standard-library API ownership, failure, and platform
  contracts separately from optional SDK modules; the inventory now points to
  the task contract and records Linux ARM64 networking coverage. Keep
  feature-level gates in CI and require them before marking a phase complete.
- Package metadata now matches the local library sources, including component
  checksums in source-template facades. The generated lock and registry agree
  across all 69 declared dependencies. Registry and manifest generation can
  process more than the former 16/64 dependency limits; package trust verifies
  installation, publication, and registry output beyond the old 16-item cap.
- Windows verification passed the 39-case stable core, 25-case DX gate,
  12-case package-trust gate, six backend target/source-location checks, and
  both Visual Studio CTests.
  The Linux stable-core and DX gates passed in the corresponding CI runs; the
  backend gate also verifies the supported Linux runtime-import rejections.

## First implementation phase

Phase 1 addressed the existing gap where `class` syntax only provided embedded
base-field method lookup. Runtime dispatch, override validation, class literal
initialization, layout, and focused bytecode/native regressions are now in
place. Work can proceed to phase 2 without claiming Python or C++ lifecycle
semantics for TezzNative classes.
