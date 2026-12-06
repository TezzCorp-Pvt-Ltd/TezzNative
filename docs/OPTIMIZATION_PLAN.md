# TezzNative Optimization Plan

This is the execution roadmap for turning TezzNative from an ambitious language
surface into a trusted native programming platform.

The strategy is not to add more features first. The strategy is to make the
core impossible to ignore: predictable compiler behavior, stable language
contracts, clear module maturity, native performance proof, and excellent
developer experience.

## North Star

TezzNative should become the language for:

> Python-readable native programming with C-level control and single-binary
> deployment.

The strongest adoption path is:

1. Win CLI tools and automation scripts.
2. Win native utilities and small services.
3. Win C interop and Python acceleration use cases.
4. Expand into larger systems, GUI, database, and runtime work after trust is
   earned.

## Product Position

TezzNative should not claim to replace Python or C everywhere. The sharper
message is:

> Use TezzNative where Python feels slow and C feels painful.

This gives the language a believable wedge:

- Python-like readability.
- Static checks before runtime.
- Native executable output.
- Manual memory and C ABI when needed.
- A bundled standard library for practical programs.

## Current Priority

Trust beats feature count.

The repository already contains a wide standard library and experimental
runtime surfaces. The next optimization pass must make the language reliable,
measurable, and easy to adopt.

## Stability Policy

All public surfaces should be labeled:

| Label | Meaning | Change Policy |
| --- | --- | --- |
| Stable | Normal application use | Breaking changes require migration notes |
| Beta | Useful but still hardening | Breaking changes allowed with release notes |
| Experimental | Design and backend validation | APIs may change or be removed |
| Internal | Compiler/runtime implementation | No compatibility promise |

Stable and beta documentation must explain platform support, fallback behavior,
and examples. Experimental modules must be clearly marked so ambition does not
damage trust.

## Milestone 0: Public Trust Baseline

Status: completed for the current public surface.

Goal: make the public project story accurate, restrained, and useful.

Delivered:

- Replaced broad marketing claims with an accurate capability map.
- Added public stability documentation.
- Added this optimization roadmap.
- Marked GPU and NPU modules as experimental surfaces.
- Corrected public metadata and duplicated manifest entries.
- Added the initial platform support matrix.
- Added the initial standard library maturity inventory.
- Added public conformance, C ABI, benchmark, release-engineering, telemetry,
  and trust-baseline documents that tie claims to evidence.
- Published website documentation pages for stability, roadmap, conformance,
  C ABI, benchmarks, and the public trust baseline.
- Published SDK release manifests and checksums so download/install claims can
  be verified independently.

Exit gate:

- GitHub README describes the real 1.0.0 state.
- Website has public stability and roadmap pages.
- Stable, beta, and experimental labels are visible to new users.
- Public replacement claims are bounded by `docs/TRUST_BASELINE.md`.

## Milestone 1: Conformance And Correctness Harness

Status: completed for the current stable-core surface.

Goal: make compiler correctness measurable before deep backend work.

Build these test groups:

| Suite | Coverage |
| --- | --- |
| Lexer/parser | Valid syntax, invalid syntax, indentation, literals, comments |
| Type checker | Calls, returns, casts, arrays, structs, pointers, externs |
| Unsafe rules | Deref, address-of, pointer arithmetic, borrowed values, free checks |
| Diagnostics | Snapshot tests for common user errors |
| IR verifier | Labels, control flow, loads, stores, calls, conversions, returns |
| Native smoke | Hello world, math, strings, structs, file IO, loops |
| ABI | Struct layout, function signatures, header generation, abidump/abiverify |
| Stdlib smoke | Core module imports and small examples |

Acceptance gates:

- `tezzc check` never crashes on the test corpus.
- Invalid programs fail with deterministic diagnostics.
- Valid stable-core programs pass on every supported development platform.
- Native smoke tests pass for x86_64 Windows and x86_64 Linux before new native
  backend claims are added.

Immediate tasks:

1. Create `TEZZ/tests/conformance/parser`.
2. Create `TEZZ/tests/conformance/typecheck`.
3. Create `TEZZ/tests/conformance/diagnostics`.
4. Add a small test runner command that returns non-zero on failure. Done:
   `TEZZ/tests/conformance/run.ps1`.
5. Add CI jobs for stable-core checks.

Delivered:

- Added the public `TEZZ/tests/conformance` corpus with stable-core valid and invalid
  cases for arithmetic, control flow, structs, type mismatches, and unknown
  names.
- Added diagnostic snippet checks for the first invalid conformance cases.
- Added Windows and POSIX conformance runners.
- Added a stable stdlib import smoke fixture for `std`, `io`, `str`, `math`,
  `time`, `vec`, and `arena`.
- Expanded valid stable-core coverage for fixed arrays, indexing,
  `sizeof`/`alignof`, and unsafe pointer/address-of workflows.
- Expanded invalid and diagnostic-snippet coverage for unsafe address-of,
  unknown struct fields, named unknown values/modules/functions, and wrong
  function arity.
- Added first-class parser valid/invalid suites for comments/literals, nested
  blocks, struct/fixed-array syntax, bad indentation, missing block markers,
  and unterminated strings.
- Added first-class typecheck valid/invalid suites for function return/call
  flow, pointer-array roundtrip, struct value flow, array index type mismatch,
  return mismatch, and struct field assignment mismatch.
- Reworked Windows and POSIX runners to execute stable-core, parser,
  typecheck, diagnostics, and stdlib suites with deterministic suite-qualified
  output and `CONFORMANCE_SUMMARY passed=26 failed=0`.
- Added `docs/CONFORMANCE.md` describing the suite contract, commands, and
  rules for adding new cases.

## Milestone 2: Native Backend Reliability

Status: completed for the current Windows/Linux x64 surface.

Goal: make native builds dependable for a narrow target set before expanding.

Primary targets:

- x86_64 Windows
- x86_64 Linux

Secondary targets after the primary gates pass:

- x86_64 macOS
- aarch64 Linux
- aarch64 macOS

Backend work:

- Track supported IR operations by target.
- Add a native backend feature matrix.
- Add register allocation stress tests.
- Add stack frame and calling convention tests.
- Add constant folding and dead code elimination tests.
- Add loop lowering tests.
- Add string/global data emission tests.
- Add import table and syscall/backend-specific tests.

Optimization order:

1. Correctness.
2. Deterministic output.
3. Debuggability.
4. Simple IR optimizations.
5. Register allocation quality.
6. Platform expansion.

Release gate:

- Native executable output must be reproducible for stable examples.
- Backend failures must produce clear errors instead of silent bad output.
- Unsupported targets must fail explicitly.

Started:

- Added the first native smoke runner:
  `TEZZ/tests/conformance/run-native-smoke.ps1`.
- Added the POSIX native smoke runner:
  `TEZZ/tests/conformance/run-native-smoke.sh`.
- Added native executable smoke cases for hello output, loop/math lowering,
  deterministic `math` module helpers, string utilities and transforms, file
  read/write and line wrappers, portable path helpers, vector/arena allocation,
  and struct array field access.
- Promoted native smoke from advisory syntax coverage to hosted Windows and
  Linux execution gates.
- Fixed the shared x64 register allocation surface so Linux ELF output no
  longer keeps live values in `RDI`/`RSI` across calls.
- Fixed Linux/macOS native allocator lowering so `malloc(size)` calls the
  Tezz allocator ABI with the requested size instead of the Windows
  `VirtualAlloc` argument shape.
- Hardened Linux/macOS native `fread`/`fwrite` guard jumps so null and
  zero-length calls return deterministically.
- Reworked `io.File` line wrappers to use the guarded byte IO path instead of
  backend-specific line helpers, making read/write-line behavior portable across
  the Windows and Linux x64 native targets.
- Reworked `io.file_size_bytes` to use the portable `fopen`/`fseek`/`ftell`
  path instead of target-specific file-size lowering, and added native smoke for
  BigFile chunk reads plus StreamWriter buffered writes across buffer
  boundaries.
- Added native smoke for file exists/delete/rename and directory
  exists/make/remove workflows, with null-guarded public wrappers.
- Wired Linux ELF native filesystem lifecycle calls to syscall shims and moved
  Windows x64 native `remove`/`rename` lowering onto C-runtime return semantics.
- Confirmed direct-native directory enumeration remains a backend parity gap;
  runtime-backed directory listing/glob is hardened separately under the stdlib
  gate instead of being promoted as native-complete.
- Hardened direct-native `list_dir`, `list_dir_recursive`, `glob`, and
  `proc_out` fallbacks so unsupported OS-backed calls return `null` instead of
  a synthetic newline string.
- Added Linux x64 direct-native `dir_list` using the ELF syscall shim layer and
  promoted it behind a Linux-only native smoke gate; recursive directory
  listing and glob were later bridged through the native-smoke-gated stdlib
  helpers, and process-output capture now has Windows/Linux x64 parity.
- Added Windows x64 direct-native `dir_list` using `FindFirstFileA`/
  `FindNextFileA`/`FindClose`, and replaced the public `io.glob_list` wrapper
  with a portable stdlib implementation backed by `dir_list`; both are now
  native-smoke gated.
- Replaced public `io.dir_list_rec`/walk helpers with a portable stdlib
  implementation backed by the native-smoke-gated `dir_list`, and added
  Windows/Linux native executable coverage for recursive discovery.
- Bridged raw direct-native `list_dir_recursive` and `glob` calls to the same
  stdlib helper implementations loaded through the production prelude, with
  null-guard and positive raw-builtin smoke coverage.
- Added Windows x64 direct-native `proc_run`/`proc_out` lowering through the C
  runtime with bounded output capture and a Windows-only native smoke gate;
  added Linux x64 ELF syscall-backed `proc_run`/`proc_out` using
  fork/execve/wait4 and bounded pipe capture, with a Linux-only native smoke
  gate.
- Hardened `time.date_local()` with strict date-shape validation and
  Windows/Linux process-backed local-time formatting fallback, and promoted it
  into the native time smoke gate.
- Hardened `io.path_join_p` to use a single allocation/copy path and tightened
  `io.path_norm_p` pointer guards so portable path helpers pass native smoke on
  Windows and Linux x64.
- Added a Linux x64 ELF syscall-backed `net` bridge for IPv4 loopback TCP:
  socket, bind, listen, connect, accept, send, recv, close, and network
  constants now lower through direct-native stubs and are covered by a
  Linux-only loopback send/recv smoke test.
- Added Windows x64 direct-native `net` socket parity through the PE import
  table and Winsock adapters for WSA startup/cleanup, socket, bind, listen,
  connect, accept, send, recv, close, blocking mode, and socket timeouts. A
  Windows-only loopback smoke gate now validates bidirectional TCP send/recv.
- Added native smoke gates for 8-argument call/stack-argument handling on
  Windows/Linux x64, covering integer, string, and nested-call argument
  patterns that are common in stdlib service APIs.
- Added shared direct-native IPv4 literal host parsing for Windows/Linux x64
  `net.bind` and `net.connect` lowering. A new smoke gate proves invalid remote
  literal binds fail while `127.0.0.1` and `0.0.0.0` binds succeed; DNS-backed
  socket names and public-network HTTP remain the next networking gates.
- Normalized `localhost` in the public `net` module before backend socket calls
  so `net.connect`, `net.bind`, `tcp_connect`, `tcp_listen`, and `udp_connect`
  behave consistently across direct-native Windows/Linux x64. Native smoke now
  gates mixed-case localhost bind/connect plus TCP send/recv and UDP connect.
- Added an HTTP response reader that stops on `Content-Length` or completed
  chunked framing instead of waiting for peer close/timeout. `tcp_request` now
  uses this path, `Transfer-Encoding` token matching handles comma-separated
  values, and native smoke gates keep-alive fixed-length and chunked responses.
- Added `docs/NATIVE_BACKEND.md` as the public backend feature matrix and
  reliability contract for the current primary targets.
- Added Windows/Linux native reliability runners that build focused fixtures
  twice, compare executable SHA-256 hashes, execute host-safe outputs, and
  assert unsupported `buildexe --target` names fail closed without emitting an
  artifact.
- Promoted native reliability into hosted Windows and Linux conformance CI.

Completed exit gate:

- Native executable output is reproducible for focused stable fixtures on
  Windows x64 and Linux x64.
- Backend failures for unknown targets produce clear errors instead of silent
  fallback.
- Unsupported targets fail explicitly and are documented as outside the current
  primary release promise.

## Milestone 3: Standard Library Hardening

Status: completed for the current stable-candidate stdlib slice.

Goal: make the stable standard library small, documented, and testable.

Stable-core candidates:

- `std`
- `io`
- `str`
- `math`
- `time`
- `vec`
- `arena`

Beta candidates:

- `net`
- `tls`
- `tezzserve`
- `tezzapi`
- `tezzdb`
- `tezzdbql`
- GUI host modules

Experimental candidates:

- `gpu`
- `npu`
- `tensor`
- `nn`
- `llm`
- `tokenizer`
- `tts`
- `stt`
- `kernel`
- `os`
- `arduino`
- `raspi`

Hardening rules:

- Every stable public function must have a signature, behavior note, example,
  and failure behavior.
- Runtime-backed modules must state whether they use a real backend, CPU
  fallback, or stub.
- The default prelude should stay convenient but not silently import unstable
  experimental modules forever.
- Stable modules should have smoke tests.

Near-term stdlib optimization:

1. Create a module inventory table.
2. Add docs for stable-core modules first.
3. Add examples for file IO, strings, math, vectors, and time.
4. Add platform notes for networking, TLS, GUI, GPU, and NPU.
5. Split large prelude behavior into `std` and a future `std.full` or
   `std.experimental` path if needed.

Started:

- Added native executable smoke for `str` helpers, file read/write through C
  runtime IO, portable `io` path helpers, deterministic `math` helpers, `vec`
  integer vectors, and `arena` allocation/reset workflows.
- Hardened `io.File` wrapper ownership/failure behavior so failed opens return
  null and null handles do not reach low-level runtime calls; native smoke now
  gates wrapper open/write/read/write-line/read-line/flush/seek/tell/close plus
  null-read and EOF guards.
- Hardened `StreamWriter` flush/close behavior so invalid handles mark errors
  and close reports flush or `fclose` failures.
- Hardened `io.file_exists`, `io.dir_exists`, `io.file_delete`,
  `io.file_rename`, `io.dir_make`, `io.dir_remove`, `io.dir_list`,
  `io.dir_list_rec`, and `io.glob_list` null/failure behavior.
- Hardened VM/runtime directory enumeration to return deterministic sorted
  listings, sorted recursive walks, and glob results built from the same
  listing path; added a runtime gate for listing contents, ordering, recursive
  discovery, glob inclusion/exclusion, and cleanup.
- Fixed the runtime-hardening freestanding manifest so hosted `say` examples do
  not appear in the freestanding-ok boundary list.
- Reworked `io.path_join_p` to avoid intermediate ownership ambiguity and
  reduce allocations.
- Reworked `io.path_norm_p` guarded pointer reads so native code never touches
  a buffer before its bounds condition has passed.
- Reworked `str.str_replace_first`, `str.str_replace`, and `str.str_pad_int`
  to use direct exact-size allocation/copy paths that are deterministic under
  both Windows PE and Linux ELF native codegen.
- Removed the demo `main` from `lib/math.tn` so `math` stays a library-only
  import surface.
- Closed the native `time` date-format gaps: Windows/Linux x64 now gate clock,
  sleep, UTC date-format, and local date-format helpers in native smoke.
- Hardened deterministic `net` helpers: URL path/query handling no longer
  duplicates query strings, scheme security/default-port checks use exact
  case-insensitive schemes, HTTP header lookup is case-insensitive, LF-only
  HTTP buffers are accepted, reason phrases preserve ordinary `r` characters,
  IPv4 octets are range checked, and query strings with fragments are handled.
  Native smoke now gates URL, DNS endpoint, HTTP parser, route, auth/cookie,
  and chunked response decoding helpers on Windows and Linux x64.
- Added a Linux x64 `net` loopback smoke gate that creates a listener,
  connects a client, accepts the server peer, and validates bidirectional
  `ping`/`pong` TCP send/recv through the direct-native backend.
- Added the matching Windows x64 `net` loopback smoke gate through Winsock PE
  imports, closing the first direct-native socket parity slice.
- Added Windows/Linux native smoke for socket timeout/blocking options, manual
  local HTTP request/read/response flow, and the higher-level
  `http_server_serve_route_once` route helper. `http_write_response` and the
  route helper now pass a concrete empty header string for the no-extra-headers
  case, avoiding nullable stack-argument behavior in nested native calls.
- Added Windows/Linux native smoke for IPv4 literal socket bind host handling
  so direct-native `net.bind` no longer collapses every host string to loopback.
- Added Windows/Linux native smoke for public localhost socket wrappers across
  bind, TCP connect, and UDP connect. DNS-backed sockets and public-network HTTP
  execution remain the next networking hardening gates.
- Added Windows/Linux native smoke for keep-alive HTTP response reads covering
  fixed `Content-Length`, chunked bodies with extensions/trailers, and
  comma-separated `Transfer-Encoding` tokens.
- Added `docs/STDLIB_CORE.md` as the public stable-candidate stdlib contract
  for ownership, failure behavior, platform notes, and verification commands.
- Hardened `math.divmod` null-output guards, `math.smoothstep` equal-edge
  behavior, and `math.atan2` quadrant handling; added native edge gates for
  divide-by-zero/null-output, smoothstep, inverse trig, and quadrant behavior.
- Hardened `str.str_replace_first` for empty needles so it returns a duplicate
  of the source instead of injecting the replacement at offset zero.
- Hardened `vec.vec_reserve` and `vec.vec_fill` so null vectors fail with
  `-1`, while zero-count fills remain a no-op for valid vectors.
- Hardened `arena.arena_alloc_aligned` to reject non-power-of-two alignments
  and `arena.arena_release` to reject future marks beyond current usage.
- Added native edge fixtures for stable-candidate stdlib math and collections
  behavior across Windows/Linux x64:
  `stdlib_math_edges.tn` and `stdlib_collections_edges.tn`.

Completed exit gate:

- Stable-candidate stdlib modules have public ownership/failure/platform rules
  in `docs/STDLIB_CORE.md`.
- `std`, `io`, `str`, `math`, `time`, `vec`, and `arena` have import or native
  smoke coverage; math/string/vector/arena edge behavior is now native gated.
- The standard library maturity inventory and public status text are
  synchronized with the gated surface.

## Milestone 4: Developer Experience

Status: completed for the current first-user workflow surface.

Goal: make TezzNative feel good before users know it is young.

Compiler diagnostics:

- Include file, line, column, and source snippet.
- Include expected vs actual type.
- Include one actionable help message when possible.
- Keep diagnostics deterministic for snapshot testing.

Started:

- Replaced generic untyped RHS failures in value contexts with named
  `unknown name` diagnostics.
- Named unknown module and module-function call failures, so import/call
  mistakes identify the exact missing symbol.
- Expanded wrong-arity diagnostics for normal and module calls with expected
  and actual argument counts while keeping deterministic snippet gates.
- Added deterministic `help:` lines for common unknown-name, unknown-module,
  wrong-arity, type-mismatch, unsafe, and missing-block-marker errors.
- Added the public Windows/Linux DX runner:
  `TEZZ/tests/conformance/run-dx.ps1` and `TEZZ/tests/conformance/run-dx.sh`.
- Added DX fixtures for actionable diagnostics, formatter idempotence, lint
  rule IDs, and lint suppression behavior.
- Added curated first examples under `examples/dx` for hello, CLI-style flags,
  file read/write, HTTP parsing, route matching, C extern calls, native builds,
  and a beta TezzDB starter.
- Added `docs/DEVELOPER_EXPERIENCE.md` with the DX contract and commands.
- Promoted the TezzNative LSP source and VS Code snippets into the DX gate, and
  removed aspirational default snippets that referenced experimental module
  flows without matching public examples.
- Added the DX gate to hosted Windows and Linux conformance CI.
- Included examples and DX conformance files in the packaged SDK manifest.

Tooling:

- `tezzc fmt` must preserve meaning and be idempotent.
- `tezzc lint` should support rule IDs and disable comments.
- VS Code snippets must match supported syntax only.
- LSP should prioritize diagnostics, hover type info, go-to-definition, and
  completion for imports/functions.

First examples:

- Hello world.
- CLI args.
- File read/write.
- HTTP request.
- HTTP server.
- C extern call.
- Native executable build.
- TezzDB small database.

Adoption gate:

- A new user can install, run, check, build, and read errors without needing
  private knowledge of the repo.

Completed exit gate:

- `DX_SUMMARY passed=25 failed=0` on Windows and Linux for the current SDK.
- Public examples are checkable, `TEZZ/examples/hello.tn` runs, and `native_build.tn` builds
  and executes through `buildexe --verify`.
- Editor snippets, LSP source, formatter, linter, and actionable diagnostics
  are part of the public conformance story.

## Milestone 5: Ecosystem And Package Trust

Status: completed for the current first-party SDK package set.

Goal: give users confidence that projects can be shared and reproduced.

Package manager requirements:

- `tezz init` done for SemVer project scaffolds.
- `tezz add` done as the first-class dependency install path.
- `tezz remove` done with deterministic `tezz.mod`/`tezz.lock` rewrites.
- `tezz update` done for explicit SDK update modes.
- `tezz lock` done for deterministic lockfile generation.
- `tezz publish` done for validated registry metadata generation.
- `tezz test` done through the existing tooling/conformance lanes.
- `tezz build --release` done for release-default builds with lock refresh.

Registry requirements:

- Semantic versions: `tezz.mod`, dependency pins, optional dependency pins,
  `tezz.lock`, and `registry.tnx` now use `x.y.z` package versions.
- Lockfile checks: Windows and POSIX package-trust runners verify lock metadata,
  payload hash, deterministic ordering, URL provenance, and duplicate safety.
- Package checksums: lock and registry entries are verified against local
  `lib/*.tn` package sources using the same deterministic 8-hex package hash
  used by `tools/tezz.tn`.
- Package metadata validation: `tezz.mod`, `tezz.lock`, and `registry.tnx` are
  checked together for name/version/url/checksum parity.
- Docs generated from package source: the package-trust gate regenerates
  `build/package_docs.generated.md` from `tezz.mod` and `tezz.lock`.
- Example and test requirements: first-party package targets are documented in
  `docs/PACKAGE_TRUST.md` with promotion rules for examples, tests, metadata,
  and failure behavior.

First-party package targets:

- JSON.
- CLI argument parser.
- Logging.
- Config file support.
- Regex.
- SQLite binding.
- HTTP client/server polish.
- Testing assertions.
- Benchmark helpers.

Delivered:

- Promoted `tezz`, `tezz.cmd`, `tezz.ps1`, `tools/tezz.tn`, and
  `registry.tnx` into the public repository surface.
- Added first-class `tezz add`, `tezz remove`, and `tezz publish` command
  handling in `tools/tezz.tn`.
- Added `--release` handling to `tezz build` so release builds refresh the
  dependency lock when project metadata is present.
- Migrated first-party package metadata from `0.1` to `0.1.0` SemVer pins and
  regenerated `tezz.lock` plus `registry.tnx` through the tool path.
- Added Windows and POSIX package-trust conformance runners:
  `TEZZ/tests/conformance/run-package-trust.ps1` and
  `TEZZ/tests/conformance/run-package-trust.sh`.
- Added `docs/PACKAGE_TRUST.md` as the public package trust contract.
- Added package-trust checks to hosted Windows and Linux conformance CI.
- Included package trust docs, launchers, tool source, registry, and package
  runners in the release manifest surface.

Completed exit gate:

- `PACKAGE_TRUST_SUMMARY passed=12 failed=0` on Windows and Linux.
- `tezz.mod`, `tezz.lock`, and `registry.tnx` have validated SemVer package
  versions, deterministic metadata, and lock/registry parity.
- Package checksums match the first-party SDK `lib/*.tn` package sources.
- Package inventory docs are generated from source metadata instead of being
  hand-maintained.

## Milestone 6: Python Bridge Strategy

Status: completed for the current CPython extension scaffold surface.

Goal: compete with Python by integrating with Python first.

The fastest adoption path is not "replace Python today." It is:

> Keep Python for orchestration, use TezzNative for native hot paths.

Target command:

```bash
tezzc pyext module.tn
```

Required capabilities:

- Generate Python extension module wrappers.
- Map primitive TezzNative types to Python objects.
- Pass buffers safely for numeric/string workloads.
- Provide clear ownership rules for returned memory.
- Include examples for speeding up loops, parsers, and numeric kernels.

Success metric:

- A Python developer can accelerate a hot function without writing C.

Delivered:

- Added `tezzc pyext <module.tn> [out_dir] [--module <name>]`.
- Generated CPython wrapper C for exported ABI-safe functions.
- Mapped `int`/`i64`, `u8`, `float`/`f64`, `void` returns, and borrowed
  `*char`/`*u8` buffer parameters.
- Added deterministic `pyext_manifest.tnx` output with wrapped/skipped
  function status and skip reasons.
- Added generated `setup.py`, ABI header, and ownership README output.
- Added `TEZZ/tests/conformance/python_bridge/hot_math.tn`.
- Added Windows and POSIX Python bridge conformance runners.
- Added the Python bridge gate to GitHub Actions.
- Added `docs/PYTHON_BRIDGE.md` as the public bridge contract.

Completed exit gate:

- `PYBRIDGE_SUMMARY passed=8 failed=0` on Windows and Linux.
- The generated wrapper proves primitive conversion, borrowed buffer handling,
  deterministic buffer release, skipped unsupported struct parameters, and
  skipped `main`.
- CI now gates the `pyext` command before ABI conformance.

## Milestone 7: C Replacement Strategy

Status: completed for the current starter ABI and fixed-width integer surface.

Goal: earn trust from C developers with exact layout and ABI behavior.

Delivered work:

- Added integer width types: `i8`, `i16`, `i32`, `i64`, `u8`, `u16`, `u32`,
  `u64`.
- Added fixed-width integer parsing, type checking, assignments/calls, casts,
  struct fields, arrays, indexing, pointer arithmetic indexes, and conditions.
- Added signed/unsigned narrow load behavior across IR VM, bytecode VM, C/CUDA
  codegen, GAS, ARM64, and x64/x86 native codegen.
- Fixed scalar promotion so narrow integer storage is not optimized into an
  incorrect full-width register value.
- Documented struct layout and alignment.
- Added ABI tests for common C signatures.
- Made `cheader`, `abidump`, and `abiverify` part of CI/local conformance.
- Added examples for calling C and being called from C.

Remaining beta work:

- Add packed/aligned struct support if real C interop use cases require it.
- Improve freestanding documentation and build flow.

Success metric:

- A C library author can predict binary layout without guessing.

Started:

- Added `TEZZ/tests/conformance/run-abi.ps1`.
- Added `TEZZ/tests/conformance/run-abi.sh`.
- Added starter ABI fixtures for struct layout, pointer fields, fixed arrays,
  nested structs, mixed scalar fields, and extern C signatures.
- Added ABI conformance to GitHub Actions through `cheader` and `abidump`, with
  full local `abiverify` available from the same runner.
- Expanded ABI runner assertions on Windows and POSIX so header and dump checks
  cover alignment assertions, array fields, nested struct fields, by-value
  struct parameters, and pointer parameters.
- Fixed `abidump` field offsets so the ABI manifest records computed layout
  offsets instead of parser placeholder offsets.
- Promoted `abidump` to strict structured JSON with schema
  `tezznative.abi.v1`.
- Replaced brittle dump string checks with parsed JSON assertions for struct
  sizes, alignment, field offsets, field type shapes, extern return types, and
  parameter type shapes.
- Promoted Windows hosted ABI CI to full `abiverify`; Windows and Linux now
  both run `cheader`, `abidump`, and `abiverify` against the published SDK
  compiler.
- Added `docs/C_ABI.md` with the current layout contract, C type mapping,
  header/dump workflow, and C interop examples.
- Added fixed-width integer ABI coverage in `AbiWidths`, including header
  checks for `int8_t`/`uint32_t` style mappings and JSON checks for exact
  field offsets, sizes, alignments, extern return types, and parameter types.
- Added native/check conformance for integer-width truncation, signed
  extension, unsigned extension, struct field loads, array loads, and `u32`
  indexing in `TEZZ/tests/conformance/native/int_widths.tn` and
  `TEZZ/tests/conformance/valid/integer_widths.tn`.

## Milestone 8: Benchmarks And Performance Proof

Status: completed for the current public benchmark surface.

Goal: publish honest performance data.

Benchmark against:

- Python
- C
- Go
- Rust
- Node.js

Benchmark categories:

- Startup time.
- Compile time.
- Binary size.
- Memory usage.
- File read/write.
- String processing.
- JSON parsing.
- HTTP server throughput.
- Numeric loops.
- Matrix math where backend support is real.

Benchmark rules:

- Publish hardware, OS, compiler flags, and exact versions.
- Include source code for every benchmark.
- Do not hide losing results.
- Separate bytecode mode from native mode.
- Separate real GPU/NPU backend results from fallback results.

Delivered:

- Added `benchmarks/run.ps1`.
- Added `benchmarks/run.sh`.
- Added source-visible TezzNative, Python, and C starter fixtures for a numeric
  loop benchmark.
- The harness records OS, architecture, PowerShell version, command, exit code,
  elapsed time, and binary size where available.
- Added CI check-only validation so public benchmark TezzNative sources stay in
  the supported syntax subset.
- Expanded the source-visible workload set to startup, numeric loop,
  string-scan, and binary file read/write.
- Added optional comparison fixtures for Python, C, Node.js, Go, and Rust.
- Upgraded the runners to emit schema-labeled CSV plus metadata JSON with
  command lines, exit codes, output hashes, timeout status, binary sizes, and
  peak working-set memory where the host exposes it.
- Separated TezzNative check, bytecode run, native build, and native run phases
  so compile time, runtime, and binary size are not mixed.
- Documented the public workload matrix, skipped-tool behavior, result schema,
  and publishing rules in `docs/BENCHMARKS.md`.

### Compiler startup and loops

The workspace launcher uses a versioned compiler probe. Help, version, and
status load a small TezzNative tool. The compiler handles common formatter,
lint, executable build, and LSP invocations directly. The REPL defers reading
and hashing the compiler binary until the first native evaluation.

Bytecode fuses adjacent integer comparisons and conditional branches. Both
interpreters reuse the most recent allocation lookup and check newer local
allocations first on a cache miss. Native Windows builds use the comparison
flags directly and address eligible scalar locals in their stack slots.
Executable optimization visits functions reachable from the entry point.
Full module checking still runs before execution.

Native `run` rebuilds from the current imports, stages its executable and
runtime libraries in a private directory, and preserves the program's arguments
and exit code. Concurrent launches use separate directories.

Measured process wall times with Release builds. The bytecode timings include
compilation and execution of the existing `benchmarks/tezz` fixtures. The
50-million-iteration native test times the already-built executable.

| Host and workload | Before | After |
|---|---:|---:|
| Windows ARM64, CLI version | 181 ms | 89 ms |
| Windows ARM64, CLI run of the startup fixture | 570 ms | 418 ms |
| Windows ARM64, REPL startup and exit with the same compiler | 338 ms | 165 ms |
| Windows ARM64, bytecode numeric loop | 1,930 ms | 285 ms |
| Windows ARM64, bytecode string scan | 4,423 ms | 416 ms |
| Windows x64, Core i5-12400F, bytecode numeric loop | 1,553 ms | 258 ms |
| Windows x64, Core i5-12400F, bytecode string scan | 3,188 ms | 367 ms |
| Windows x64, Core i5-12400F, compiled native numeric loop | 108 ms | 79 ms |
| Windows ARM64, compiled native numeric loop | 391 ms | 391 ms |

The next pass added live-range based register allocation for Windows ARM64
and x64. It keeps eligible scalar locals in registers, rotates counted
loops, uses comparison flags directly for branches, and emits indexed loads
for adjacent address calculations. The ARM64 integer emitter also uses
immediate arithmetic and bit masks, and lowers remainder with a divide and
multiply-subtract.
The Windows loader skips the extra DLLs when the entry point and global
initializer use only local data and instructions. The workspace and staged SDK
launchers read `version.json` directly for `tezz --version`.

For counted reductions of `index & (2^k - 1)`, the native optimizer can
compute the sum from the start and stop indices in constant time. It keeps
the initial loop guard and the final index value and applies the transform
only when it can prove that the loop body has no observable intermediate
state. The optional accumulator mask is delayed only when every observation
of the accumulator is outside the recurrence.

The following are median Windows process wall times in milliseconds. The
prebuilt executables were sampled in rotation with the earlier TezzNative
build and matching optimized C++ and Rust builds. Numeric workloads verify
checksums of `667776` for 2.4 million iterations, `174016` for 50 million
iterations, and `785664` for the 60,000-pass byte scan. The CLI rows include
process launch and source processing where applicable.

| Host and workload | TezzNative before | TezzNative after | C++ | Rust |
|---|---:|---:|---:|---:|
| Snapdragon X Elite ARM64, `tezz --version` | 93.28 | 15.38 | 26.49 | 37.47 |
| Snapdragon X Elite ARM64, lint | 201.39 | 186.00 | 32.68 | 36.70 |
| Snapdragon X Elite ARM64, `tezz run` | 424.20 | 416.77 | 142.66 | 181.17 |
| Snapdragon X Elite ARM64, `tezzc run --native` | 202.85 | 195.82 | 142.66 | 181.17 |
| Snapdragon X Elite ARM64, REPL open and exit | 254.86 | 248.12 | 42.70 | — |
| Snapdragon X Elite ARM64, prebuilt startup | 6.77 | 4.22 | 4.80 | 5.20 |
| Snapdragon X Elite ARM64, 2.4M numeric iterations | 27.58 | 9.02 | 7.40 | 7.48 |
| Snapdragon X Elite ARM64, 60K string scan passes | 35.98 | 11.31 | 7.52 | 7.81 |
| Snapdragon X Elite ARM64, 50M numeric iterations | 394.93 | 10.25 | 36.36 | 36.72 |
| Core i5-12400F x64, prebuilt startup | 6.29 | 3.76 | 4.22 | 4.86 |
| Core i5-12400F x64, 2.4M numeric iterations | 12.51 | 9.41 | 5.68 | 5.88 |
| Core i5-12400F x64, 60K string scan passes | 18.05 | 11.07 | 6.08 | 6.41 |
| Core i5-12400F x64, 50M numeric iterations | 85.77 | 9.80 | 28.37 | 22.84 |

The prebuilt measurements use 11 samples after warm-up. The older CLI
baseline comes from the prior tool comparison. Short numeric loops and
string scans still trail Rust in these process timings. Lint, source-to-run
and REPL startup remain compiler and front-end targets. These fixtures
measure scalar code and tool startup. Tensor and inference comparisons use
their own benchmark workloads.

### Native CLI and bytecode startup

The build emits `tezz.exe` on Windows and `tezz` on Linux. The SDK packages
the CLI beside `tezzc` so the executable can find its libraries and tools
from any working directory. Common commands dispatch in the same process.
The REPL opens with native input handling and loads the TezzNative evaluator
on the first source line. Package commands and advanced run options still
use the existing CLI implementation.

Module loading reuses normalized project paths and indexes structure names
by name. Bytecode generation lowers functions reached from the entry point,
global initializers, and generated task thunks after semantic checking. The
VM keeps non-escaping integer locals in registers and combines adjacent
address arithmetic and loads. The x64 emitter uses zero-extension for byte
and word masks and compares spilled operands directly from their frame slots.

| Windows ARM64 workload | Previous | Native CLI build |
|---|---:|---:|
| Tool version | 15.38 ms | 11.97 ms |
| Minimal source via `tezz run` | 417.04 ms | 81.31 ms |
| Minimal source via `tezz lint` | 186.00 ms | 79.99 ms |
| Native source build and run | 195.82 ms | 160.78 ms |
| REPL open and exit | 248.12 ms | 10.76 ms |
| 2.4M numeric iterations from bytecode source | 269.48 ms | 155.81 ms |
| 60K string scan passes from bytecode source | 407.13 ms | 254.68 ms |

The new ARM64 timings are medians over nine samples after warm-up. Set
`TEZZ_PROFILE_BYTECODE=1` to record import and parsing time, type checking,
lowering, VM initialization, and execution separately on stderr. The minimal
run spent about 38 ms parsing and resolving imports and 34 ms type checking.
Bytecode lowering took 0.26 ms. The scan still spent about 172 ms executing
inside the VM. On Windows x64, the prebuilt native scan took 10.84 ms
against 6.18 ms for Rust and 6.23 ms for C++, with identical checksums.

### Executable lowering and scalar loops

The parser allocates expression and statement nodes in blocks owned by the
type environment. Semantic checking indexes function names in larger modules
and registers generic instances as they are created. Windows executable builds
lower reachable functions, global initializers, task thunks, and the function
addresses used by callbacks after checking the complete import graph. Reproducible
builds keep the full lowering path. Windows programs that need only arguments
and allocation from the general runtime can load `tnargs.dll`. SDKs without the
matching sidecar continue to build those programs with `tnrt.dll`.
Package installation checks the SDK's `lib` and a checkout's `TEZZ/lib` for
verified source components before downloading them.

Bytecode now converts integer-only locals on assignment and removes redundant
loads and copies from their loops. A counted, side-effect-free recurrence of
the form `state = (a * state + b) & mask` can compose powers of the affine map
in logarithmic time when the constants and mask meet the compiler's checks.
Native ARM64 can also use `madd` when the product feeds only the adjacent add.

| Windows ARM64 workload | Previous TezzNative | Current TezzNative | C++ | Rust | Python |
| --- | ---: | ---: | ---: | ---: | ---: |
| Minimal diagnostics | 78.79 ms | 65.24 ms | 32.72 ms | 37.97 ms | 47.51 ms syntax only |
| Minimal source to native build and run | 155.89 ms | 98.15 ms | 143.50 ms | 180.62 ms | 19.03 ms interpreted |
| Bytecode string scan, 60K passes | 250.76 ms | 155.59 ms | 7.99 ms | 8.38 ms | 193.16 ms |
| Prebuilt native string scan, 60K passes | 11.48 ms | 10.12 ms | 7.99 ms | 8.38 ms | 193.16 ms interpreted |
| Prebuilt native affine recurrence, 2.4M iterations | 13.51 ms | 9.30 ms | 9.73 ms | 9.88 ms | 146.64 ms interpreted |
| Prebuilt native masked sum, 50M iterations | 9.58 ms | 8.80 ms | 35.71 ms | 35.77 ms | 2,262.71 ms interpreted |

The loop fixtures use matching checksums and report median process wall time.
The ARM64 bytecode string scan measured 90.20 ms in the VM, down from
171.05 ms. On the Windows x64 Core i5-12400F the prebuilt string scan measured
9.63 ms, compared with 7.30 ms for C++ and 7.40 ms for Rust. The 50M masked
sum measured 8.21 ms, compared with 28.68 ms and 22.66 ms. Those masked sum
and affine results measure specific loop transformations. The remaining gaps
include cold import and type-check time, arbitrary bytecode loop dispatch, and
native string scanning.

### Import resolution, bytecode dispatch, and Windows startup

The lexer advances over identifiers and numeric spans without rescanning their
bytes. Syntax and type objects share the compilation arena. Named imports
reuse the same resolution across directories after enforcing each caller's
manifest and lock rules. Duplicate function checks use the module's name
index. The file ownership pass runs when semantic checking finds a typed
`file_close` call that can produce a diagnostic.

The bytecode VM uses specialized arithmetic instructions and can combine an
arithmetic operation with its mask or its loop branch. Scalar lowering reuses
an increment when the previous index and the temporary result have no uses
that would change meaning. Windows console programs skip unused User32 and
Winsock imports. Executable lowering can discard global data when reachable
code takes no addresses and startup would only write literals to that data.
Calls, loads, traps, and other observable initialization retain their order.

| Workload | Previous TezzNative | Current TezzNative | C++ | Rust | Python |
| --- | ---: | ---: | ---: | ---: | ---: |
| ARM64 minimal diagnostics | 65.24 ms | 57.98 ms | 32.72 ms | 38.54 ms | 50.78 ms syntax only |
| ARM64 minimal native build and run | 98.15 ms | 94.52 ms | 134.62 ms | 172.88 ms | 17.97 ms interpreted |
| ARM64 prebuilt startup | 4.50 ms | 3.63 ms | 4.30 ms | 4.55 ms | — |
| ARM64 native string scan, 60K passes | 10.12 ms | 7.44 ms | 7.60 ms | 7.93 ms | 183.75 ms interpreted |
| ARM64 bytecode string scan, 60K passes | 155.59 ms | 117.79 ms | 7.60 ms | 7.93 ms | 183.75 ms |
| Windows x64 native string scan, 60K passes | 9.63 ms | 6.80 ms | 6.33 ms | 7.10 ms | 125.35 ms interpreted |

The ARM64 comparison used Snapdragon X Elite. The Windows x64 comparison used
Core i5-12400F. In a separate paired run on ARM64, import resolution and parsing
took 27.43 ms, down from 33.99 ms, and type checking took 15.28 ms, down from
16.45 ms. The bytecode scan spent 62.82 ms in VM execution, down from 89.71 ms.
`TEZZ_PROFILE_NATIVE=1` reports reservation, compilation, child execution, and
cleanup time for `run --native`. Cold diagnostics and the VM scan still trail
the compiled references. The current bytecode scan is faster than the measured
Python interpreter on this fixture.

The local SDK metadata now pins `tzgpu` 0.1.1 to the updated source. Both
Windows and Linux package-trust gates verify the new checksum and complete
the package installation workflow.

### Cold diagnostics and bytecode follow-up

The Windows compiler defers loading GUI and networking libraries until they
are used. Named imports reuse the opened source stream when path normalization
preserves the selected path. Module search order, project lock checks, and
editor overlays still apply. The parser grows argument and statement lists
geometrically, and semantic analysis reuses scope storage within each function.

Bytecode instructions occupy 32 bytes. Call metadata lives alongside the
instruction stream in a table. Register analysis selects integer-only opcode
handlers when every possible value has an integer tag. Adjacent arithmetic,
indexed loads, and comparisons can skip writing temporary results when the
next instruction is their sole use.

Paired Windows ARM64 medians on Snapdragon X Elite used identical inputs and
alternated compiler versions. Each sample started a fresh process with the
normal OS file cache.

| Workload | Before | After |
| --- | ---: | ---: |
| Minimal `lint` | 60.19 ms | 54.07 ms |
| Minimal `check` | 59.49 ms | 52.24 ms |
| Minimal source to bytecode execution | 55.84 ms | 51.04 ms |
| Import loading and parsing during bytecode startup | 26.39 ms | 23.73 ms |
| Minimal source to native execution | 98.77 ms | 90.79 ms |
| Bytecode string scan, 60,000 passes, end to end | 121.34 ms | 102.95 ms |
| Bytecode string scan, VM execution only | 62.88 ms | 50.05 ms |

In the separate four-language run, minimal diagnostics took 51.49 ms in
TezzNative, 31.36 ms in C++, and 35.97 ms in Rust. Python syntax checking took
51.99 ms. The string scan took 99.41 ms end to end in bytecode and 183.63 ms in
Python. The native executables took 7.51 ms in TezzNative, 7.22 ms in C++, and
7.54 ms in Rust. The same Windows x64 native scan on the Core i5-12400F took
7.06 ms in TezzNative, 6.79 ms in C++, and 7.00 ms in Rust. The cost of cold
prelude loading and checking and the remaining VM dispatch overhead are open.

The full regression and conformance suites passed on Windows ARM64 (903 cases,
8 skips) and Linux ARM64 under WSL (905 cases, 6 skips). Native and control-flow
suites also passed on Windows x64 and Linux x64 under WSL on the Intel host.
The Windows ARM64 SDK payload verified with the rebuilt native launcher.

### Register promotion for pointers and floats

The bytecode compiler also promotes non-escaping, consistently typed pointer
and float slots to registers. It preserves zero initialization and the exact
bits stored in a slot. Address-taken slots and mixed-type loads continue to use
memory. The VM combines pointer casts with indexed byte loads, integer steps
with masked accumulation, and integer addition with ordered branches when the
intermediate values have no other uses.

Semantic analysis now looks up builtin names and signatures in one table and
reuses each resolved signature within the compilation. The source reader uses
the open file handle to obtain file length, and the lexer checks integer
literal overflow against fixed radix limits.

Paired medians on Windows ARM64 used fresh processes with the normal OS file
cache and compared against the previous optimized compiler.

| Workload | Before | After |
| --- | ---: | ---: |
| Minimal `check` | 51.43 ms | 50.79 ms |
| Minimal source to bytecode execution | 52.28 ms | 51.54 ms |
| Bytecode string scan, 60,000 passes, end to end | 101.66 ms | 84.75 ms |
| Bytecode string scan, VM execution only | 50.17 ms | 33.80 ms |
| Bytecode float accumulation, 2.5 million iterations, VM execution only | 39.49 ms | 24.18 ms |

In a separate cross-language run before the final dispatch changes, the
Python scan took 191.74 ms. The prebuilt native results were 8.08 ms for
TezzNative, 8.20 ms for C++, and 8.22 ms for Rust. Minimal diagnostics took
51.18 ms in TezzNative, 32.40 ms in C++, and 36.42 ms in Rust. Prelude loading
and checking still dominate short commands, and bytecode still trails native
execution on the scan.

Final verification passed 903 Windows ARM64 and 905 Linux ARM64 cases, with
zero failures. Native and control-flow suites also passed on Windows x64 and
Linux x64. The sanitizer control-flow checks, native launcher and LSP checks,
package-trust checks, and Windows ARM64 SDK payload verification passed.

### Self-contained diagnostics and counted byte scans

`check` and `lint` can validate a file directly when its declarations, types,
and references resolve locally. Files that may refer to the prelude continue
through normal import resolution. An explicit `import "std"` requests the
standard library even for a self-contained file. Editor queries and executable
builds use the full import path.

The VM recognizes a counted, weighted byte scan when it can prove the base,
stride, mask, and limit stay constant during the loop. It accumulates in native
C scalars with TezzNative's wrapping integer arithmetic and writes back the
final index, loaded byte, and accumulator. Other loop shapes keep their usual
bytecode handlers.

Paired Windows ARM64 medians on Snapdragon X Elite:

| Workload | Before | After |
| --- | ---: | ---: |
| Minimal `check` | 54.71 ms | 7.33 ms |
| Minimal `lint` | 55.34 ms | 7.87 ms |
| Bytecode weighted string scan, 60,000 passes, VM execution | 33.73 ms | 2.37 ms |
| Bytecode weighted string scan, end to end | 86.74 ms | 54.43 ms |

The separate four-language comparison measured minimal diagnostics at 7.05 ms
in TezzNative, 30.83 ms in C++, and 35.75 ms in Rust. Python syntax checking
took 48.52 ms. The weighted scan took 52.83 ms end to end in bytecode, 184.83 ms
in Python, and about 7.5 ms in each of the three native executables. Import
loading and checking still dominate bytecode startup and dependency-heavy
diagnostics.

The loop matched 184 reference cases on Windows and Linux ARM64, covering
strides, signed indices, wrapping accumulators, and masks that vary during a
loop. The CLI checks cover diagnostics without a usable prelude, explicit
import errors, and fallback for implicit enum constants and type names.
The final full suites passed 903 cases on Windows ARM64 and 905 on Linux ARM64.
Native and control-flow suites passed on Windows and Linux x64. The first
Windows x64 sweep encountered one async HTTP loopback timeout, which passed
when the sweep was repeated.

### Dependency-aware startup

Hosted runs can start from the program's own code when the selected SDK prelude
opts into on-demand loading and the compiler proves all source references and
types resolve locally. Explicit imports and references to implicit names use
the full resolver. Unmarked project replacements of `std` retain eager loading
and execute their startup initializers.

Projects without a `dep.std` pin load their explicit dependency graph. New
templates use explicit imports. The compiler reads each selected manifest and
lockfile once and finds the correct project from nested working directories.
Running a source by bare filename also uses owned directory storage in both
interpreters.

Windows ARM64 paired medians on Snapdragon X Elite:

| Workload | Before | After |
| --- | ---: | ---: |
| Minimal source to bytecode execution | 52.54 ms | 7.53 ms |
| Minimal source to native execution | 95.22 ms | 49.08 ms |
| `check` with an explicit `str` import | 38.56 ms | 7.39 ms |
| Weighted bytecode scan with an explicit `str` import | 43.47 ms | 10.16 ms |

The `str` comparison used identical source and the same SDK in a project that
pinned the umbrella prelude and a project that pinned `str` directly. The scan
produced the same checksum in both cases. Programs that request the full `std`
graph still pay to parse and check its dependencies.

The final full suites passed 903 Windows ARM64 and 905 Linux ARM64 cases with
zero failures. Native and control-flow suites passed on Windows and Linux x64.
The package-trust suites, sanitizer control-flow checks, and staged Windows
ARM64 SDK verification passed. All six generated templates type-checked. The
GUI template reproduced the existing Windows ARM64 native link failure for
`fb_host_windowing` on both compiler versions.

Still intentionally unclaimed:

- JSON parsing, HTTP throughput, matrix math, and GPU/NPU performance remain
  outside public benchmark claims until source-visible fixtures and backend
  correctness gates exist.

## Milestone 9: Security And Release Engineering

Status: completed for the current release surface.

Goal: make releases reproducible and safer to install.

Required work:

- Release checklist.
- Artifact checksums.
- Signed release manifests.
- Installer verification.
- Dependency lock verification.
- Vulnerability reporting policy.
- Minimal telemetry policy.
- Crash/error report privacy notes.

Release gate:

- Every public binary has version metadata, checksum, and release notes.
- Site download pages and GitHub releases show the same version.
- Install scripts fail closed when checksums do not match.

Delivered:

- Added `SECURITY.md` with private vulnerability reporting and supported
  release-surface policy.
- Added `docs/RELEASE_ENGINEERING.md` with the public artifact list,
  manifest commands, installer checksum rule, and release checklist.
- Added `docs/TELEMETRY_PRIVACY.md` documenting that compiler/runtime use is
  local and that portal install/update events are best-effort and minimal.
- Added `tools/release/build_release_manifest.ps1` and
  `tools/release/verify_release_manifest.ps1` for SHA-256 manifest generation
  and verification.
- Added a GitHub `release-security` workflow that verifies a generated manifest
  and proves tampered artifacts fail verification.
- Hardened the Windows GitHub conformance download path to use bounded
  PowerShell HTTPS downloads and manifest/sidecar SHA-256 verification.
- Hardened Windows and Linux install scripts on `tezznative.org` so SDK
  archives are checked against published `.sha256` files before extraction.
- Published `download/release_manifest.json` and
  `download/release_manifest.json.sha256` beside the SDK archives.

## Milestone 10: LLM Production Path

Status: started for the dtype, tensor, checkpoint, decode, and benchmark
foundation.

Goal: make TezzNative capable of honest small-model inference experiments first,
then grow toward production LLM workloads only through tested dtype, tensor,
model IO, backend, and benchmark gates.

Current answer:

- TezzNative cannot yet build, train, and serve a production-scale LLM from
  scratch.
- TezzNative can now host a dtype-explicit CPU LLM kernel foundation for
  correctness experiments, tiny decoder fixtures, and backend validation, but
  it still cannot claim production-scale LLM training/serving.

Delivered:

- Added `lib/llm_core.tn` with explicit f64 transformer primitives:
  `matmul_f64`, `rmsnorm_rows_f64`, `softmax_rows_f64`, and `rope_f64`.
- Added `matmul_i8_f64` for signed int8 quantized weights, optional
  per-output-column f64 scales, and f64 accumulation.
- Added scalar TezzNative fallbacks behind runtime builtin calls so unsupported
  native backends fail back to a deterministic CPU path.
- Added runtime/VM support for f64 primitive writes and memory tagging so
  builtin outputs reload as floating-point values in bytecode paths.
- Added Windows/Linux x64 native fallback mapping for the new runtime calls.
- Promoted `llm_core` into first-party package metadata and registry locks.
- Added `TEZZ/tests/conformance/stdlib/llm_core_f64.tn` for small matmul, softmax,
  RMSNorm, and RoPE correctness.
- Added `TEZZ/tests/conformance/stdlib/llm_core_quant_i8.tn` for scaled,
  unscaled, runtime, and scalar fallback int8 matmul correctness.
- Added `docs/LLM_PRODUCTION_PATH.md` to keep the public claim boundary honest.
- Hardened TezzMind core generation and verification with model validity
  checks, deterministic weight/logit checksums, safe empty-prompt generation,
  allocation guards, trainer telemetry getters, and clearer final-loss return
  behavior.
- Added `TEZZ/tests/conformance/native/tezzmind_verify_output.tn` for native
  forward/generation/training/save-load output proof.
- Added `projects/tezzmind/verify.tn` as the standalone on-device AI project
  verifier with visible checksum, top-token, loss, trainer-step, and checkpoint
  results.
- Added f32 API-shape transformer primitives and f16/bf16 storage-lane matmul
  with f32-style accumulation into TezzNative float outputs.
- Added uint8 and q4 quantized matmul fallback paths plus calibration metadata
  helpers.
- Added tensor descriptors for dtype, shape, stride, device, alignment,
  element bytes, logical size, and byte size, with pointer-fill APIs for
  native-safe descriptor use.
- Added KV-cache descriptors, streaming decode fit/window helpers, tiny decoder
  argmax, numerical accuracy helpers, and fail-closed CPU/GPU/NPU backend
  gates.
- Added tokenizer byte known-answer helpers and fixtures.
- Added native smoke fixtures for dtype lanes, tensor descriptors, tokenizer
  known answers, and decode/KV memory rules on Windows/Linux x64; tiny frozen
  checkpoint and trained checkpoint evaluation are Windows-native gated while
  Linux `mind` native lowering remains a backend blocker.
- Added `benchmarks/tezz/llm_core_matmul.tn` so latency, throughput, memory,
  binary-size, and output-hash measurement is source-visible through the public
  benchmark harness.

Next production gaps:

1. Add true packed f32 storage/backends and accelerated f16/bf16 kernels.
2. Add a stable mmap-capable model container with descriptor-checked tensors.
3. Add tokenizer compatibility fixtures for real vocab/merge files.
4. Add an end-to-end decoder fixture that combines tokenizer, checkpoint,
   KV-cache, logits, and decode output in one test.
5. Publish benchmark result baselines for latency, throughput, memory, and
   numerical accuracy on named hardware.
6. Fix Linux native lowering for `mind` so TezzMind checkpoint gates can run on
   both primary x64 targets.
7. Add GPU/NPU backend gates only when a real backend executes the kernels.
8. Add held-out trained checkpoint quality metrics before claiming reasoning AI
   behavior.

Promotion rule:

- `llm_core` can move toward stable only when dtype coverage, model IO,
  tokenizer, backend fallback policy, and benchmark gates are source-visible.
- Broad production LLM claims must remain blocked until the promotion rule is
  satisfied.

## Milestone 11: Actor Runtime And OTP-Like Apps

Status: started for the local deterministic actor foundation.

Goal: give TezzNative a believable service-runtime path without claiming
Erlang/OTP-scale behavior before the scheduler, distribution, and benchmark
gates exist.

Delivered:

- Added `lib/actor.tn` with local actor systems, `spawn`, `send`,
  `send_text`, FIFO `receive`, selective `receive_match`, mailbox capacity
  and dropped-message accounting.
- Added restart policies, parent links, `supervise`, `mark_failed`, restart
  counters, and an `OtpApp` wrapper with app start, worker spawn, worker stop,
  and app supervision helpers.
- Added node metadata and `node_send`; local nodes route through the mailbox,
  remote nodes fail closed with `actor.remote_unsupported()` until a real
  authenticated transport exists.
- Added version tags, `set_module`, and `hot_reload` as the first source-level
  hot-version contract. This is version metadata, not live code replacement.
- Added `TEZZ/tests/conformance/native/actor_runtime.tn` so the local actor
  contract is built and executed in the native smoke lane.
- Added installer download/self-contained metadata APIs and a compile-gated
  installer contract. SHA-256 verification fails closed until runtime file
  hashing is available.

Production gates still required:

1. Add a scheduler-backed actor runtime with per-actor stacks/state,
   backpressure, bounded mailbox policies, and cooperative/preemptive yield
   points.
2. Add native message serialization with stable type tags, ownership rules, and
   zero-copy paths for buffers.
3. Add node-to-node messaging over authenticated TCP/TLS with reconnect,
   heartbeats, delivery errors, and version negotiation.
4. Add supervisor tree strategies: one-for-one, one-for-all, rest-for-one,
   intensity windows, shutdown timeouts, and child specs.
5. Add versioned module replacement with two-version compatibility, safe
   quiescence points, rollback, and migration callbacks.
6. Add an OTP-like standard app framework with app specs, env config, lifecycle
   hooks, service registry, tracing, metrics, and crash reports.
7. Add service-scale benchmarks for actors/sec, messages/sec, mailbox memory,
   latency percentiles, TCP connection counts, restart storms, and hot upgrade
   latency.

Promotion rule:

- TezzNative must not claim Erlang/OTP replacement, billion-connection
  handling, or hot-code production support until the above gates are
  source-visible, CI-backed, and benchmarked on named hardware.
- The current claim is: local actor and OTP-like app foundation for native
  service-runtime experiments.

## CI Matrix

Minimum CI before claiming a stable release:

| Job | Purpose |
| --- | --- |
| markdown | README and docs sanity |
| stdlib-check | Check stable and beta `.tn` modules |
| parser-tests | Syntax conformance |
| typecheck-tests | Semantic conformance |
| diagnostics-tests | Error snapshot stability |
| native-win-x64 | Windows native smoke |
| native-linux-x64 | Linux native smoke |
| abi-tests | Header/layout/API verification |
| package-tests | Manifest and lockfile behavior |

## Definition Of Done

A change is done when:

- It has a test or a documented reason why a test is not practical yet.
- It does not expand public claims beyond verified behavior.
- It updates docs when public behavior changes.
- It fails clearly on unsupported platforms.
- It keeps stable, beta, and experimental boundaries intact.

## Immediate Next 10 Tasks

1. Add a tracked conformance test directory.
2. Add parser success/failure tests.
3. Add type-checker success/failure tests.
4. Add diagnostic snapshots for common mistakes.
5. Add a stable stdlib module inventory. Done for the initial public inventory;
   smoke coverage started with `TEZZ/tests/conformance/stdlib/stable_modules.tn`.
6. Add native smoke tests for hello, math, strings, loops, structs, file IO,
   portable path helpers, vectors, arenas, and time. Done for the initial gate:
   deterministic math/string/io wrapper/path/time/vec/arena workflows are now
   execution-gated on Windows and Linux.
7. Add an ABI layout test document and starter cases. Started with
   `TEZZ/tests/conformance/run-abi.ps1`, `TEZZ/tests/conformance/run-abi.sh`, and
   `TEZZ/tests/conformance/abi/starter_abi.tn`.
8. Add a platform support matrix.
9. Add a benchmark harness skeleton. Done: `benchmarks/run.ps1` with TezzNative,
   Python, and C starter fixtures.
10. Publish the roadmap and stability pages on GitHub and tezznative.org.

## Long-Term Release Gates

TezzNative should only claim broad replacement readiness when:

- The stable core has conformance tests.
- Native x86_64 Windows and Linux builds pass smoke tests.
- Stable stdlib modules have docs and examples.
- Package install/update/lock behavior is reproducible.
- C ABI layout is tested.
- Python extension interop exists through the gated `tezzc pyext` scaffold.
- Benchmarks are public and repeatable.

Until then, the public message should stay focused:

> TezzNative is a practical native language for Python-readable tools,
> automation, C interop, and systems experiments, with a rapidly hardening core.
