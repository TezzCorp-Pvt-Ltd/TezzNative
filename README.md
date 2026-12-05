<p align="center">
  <img src="tezznative-icon.png" alt="TezzNative official language logo" width="160" />
</p>

# TezzNative

> **Official Website & Portal:** [https://tezznative.org](https://tezznative.org)  
> **Documentation:** [https://tezznative.org/docs/](https://tezznative.org/docs/)

TezzNative is a Python-readable, C-adjacent native programming language. It is
designed for developers who want simple syntax, static typing, native binaries,
manual low-level control when needed, and a bundled standard library.

This repository is the public TezzNative distribution surface. It contains:

- The C compiler project in `TEZZC/` (a submodule of the dedicated TEZZC repository)
- The TezzNative standard library, conformance tests, examples, projects, and `.tn` tooling in `TEZZ/`
- The package metadata in `tezz.mod`, `tezz.lock`, and `version.json`
- The official VS Code language extension in `tezznative-vscode/`
- Public project documentation

## Compiler Projects And Build Output

The repository has two compiler projects with separate roles:

- `TEZZC/` is the C implementation of the native TezzNative compiler and its
  runtime, maintained in the separate `TezzCorp-Pvt-Ltd/TEZZC` repository.
  Clone this repository with `--recurse-submodules` to initialize it. Build it
  with `cmake -S TEZZC -B TEZZC/build` followed by
  `cmake --build TEZZC/build --config Release`. On Windows, the canonical
  compiler output is `TEZZC/tezzc.exe`; Linux builds place `tezzc` and the
  `tezzc-linux-x64` alias in `TEZZC/`.
- `TEZZ/` contains the standard library, CLI, examples, projects, and
  conformance suites. The self-hosting bootstrap currently tokenizes TezzNative
  source. Its entry point is [TEZZ/compiler/tezz.tn](TEZZ/compiler/tezz.tn) and
  its lexer is [TEZZ/compiler/lib/lexer.tn](TEZZ/compiler/lib/lexer.tn).
  The repository `tezz` wrapper launches the CLI in `TEZZ/tools/tezz.tn`.

Build products stay with their owning compiler project. `TEZZC/bin/` keeps
compatibility copies used by SDK packaging; `TEZZC/tezzc.exe` is the primary
Windows compiler path used by local workflows.

Current language metadata: **TezzNative 1.1.0**, release channel, API `v1`.

## Run a web project locally

From your web project directory, run `tezz serve` and open
`http://127.0.0.1:8000/`. For a built frontend, run
`tezzc serve --root dist --port 3000 --spa`. See the
[local web development guide](docs/DEVELOPER_EXPERIENCE.md#local-web-development).

## Project Goal

TezzNative is not trying to clone Python or C. The strongest target is:

> Python-like readability with C-like native deployment.

The best early use cases are CLI tools, automation scripts, native utilities,
small services, embedded runtime experiments, and C interop code where Python is
too slow or C is too noisy.

## Status

The stable compatibility contract covers core language syntax and bytecode
development. Native targets, tooling, and libraries have their own verification
scope.

| Area | Status | Notes |
| --- | --- | --- |
| Core syntax | Stable | Conformance covers functions, indentation-based blocks, control flow, structs, arrays, imports, `sizeof`/`alignof`, and unsafe pointer operations. |
| Static type checking | Stable core, beta extensions | Core checks cover type mismatches, unresolved names and imports, call arity, and unsafe operations. Regressions cover generic specialization, associated types, and scoped ownership rules. |
| Classes and async | Beta | Classes support virtual dispatch, checked construction, and scoped cleanup. `async fn` and `await` support typed futures, suspending tasks, async methods, cooperative cancellation, and offloading blocking calls. |
| Native executables | Beta | Windows and Linux x64 are the primary verified targets. Windows ARM64 and Linux ARM64 under WSL have packaged native profiles. Windows x86 native output has a narrower runtime surface, and macOS x64 and ARM64 verification covers cross-built binaries. |
| Bytecode run flow | Stable | `tezzc check` and bytecode-backed `tezzc run` support development on hosted targets. The installed Windows x86 CLI uses bytecode for ordinary `run` commands. |
| Self-hosting bootstrap | In development | The compiler source under `TEZZ/compiler/` tokenizes TezzNative files. Parsing, semantic analysis, code generation, and a repeatable self-hosted build remain open. |
| C ABI and extern calls | Beta | `extern fn`, C header emission, and structured ABI checks cover pointers, arrays, nested structs, fixed-width scalars, field offsets, and function signatures. |
| Python bridge | Beta scaffold | `tezzc pyext` generates CPython wrappers and packaging metadata for supported primitive and borrowed-buffer signatures. Its manifest records wrapped and skipped functions. |
| Package trust | Stable/Beta for first-party packages | Release gates cover the `tezz` package workflow, SemVer pins, registry and lockfile agreement, package checksums, and first-party package inventory. |
| Standard library candidates | Stable/Beta | Native checks cover math, strings, file and directory I/O, paths, vectors, arenas, subprocesses, and time helpers. The library also includes UTF-8 scalar operations and bounded JSON parsing, mutation, and serialization. |
| Networking and TLS | Beta | Windows and Linux checks cover TCP, UDP, TLS, HTTP/1.1–3, and WebSocket clients and servers. HTTP/2 and HTTP/3 depend on the runtime providers bundled for the target. `tezz serve` and `tezzc serve` support local web testing. |
| Actor runtime | Beta foundation | In-process actors support mailboxes, restart supervision, and OTP-style application helpers. Distributed actor transport, scheduling, and hot module replacement remain open. |
| Tensors and neural networks | Experimental, CPU and CUDA tested | Typed tensors support runtime dimensions, strided views, mixed precision, autograd, and optimizers. Model checks cover dense, convolutional, recurrent, and attention layers, plus CPU, CUDA, and combined training on tested configurations. |
| LLM inference and fine-tuning | Experimental, benchmarked | Selected GGUF models can be exported to `.tnmodel` for offline CPU or CUDA inference. Tests cover quantized weights, cached and batched generation, and QLoRA checkpoint resume. Production-scale serving and broader model coverage remain open. [AI benchmark results](#ai-and-inference-benchmarks) |
| GPU and NPU backends | Experimental, device-specific | CUDA has device tests on RTX 3060 and GTX 1650. Windows Direct3D 12 and DirectML cover selected operators and model paths. A Snapdragon X Elite NPU passed a quantized inference fixture. NPU training and same-host multi-CUDA verification are deferred. |
| TezzMind and speech | Experimental | TezzMind has Windows-native training and checkpoint fixtures, with Linux-native lowering still tracked. Native speech synthesis and recognition have prototype workflows and limited quality validation. |

See `docs/STABILITY.md` for the full stability map.
See `docs/PLATFORM_SUPPORT.md` for target support and
`docs/STDLIB_INVENTORY.md` for module maturity. C ABI rules are documented in
`docs/C_ABI.md`. Stable-candidate stdlib ownership and failure rules are
documented in `docs/STDLIB_CORE.md`. Conformance and benchmark rules are documented in
`docs/CONFORMANCE.md` and `docs/BENCHMARKS.md`. Public claim boundaries are
documented in `docs/TRUST_BASELINE.md`. Native backend target scope and
reliability gates are documented in `docs/NATIVE_BACKEND.md`. Developer
experience gates are documented in `docs/DEVELOPER_EXPERIENCE.md`. Release
integrity and privacy policies are documented in `docs/RELEASE_ENGINEERING.md`,
`docs/TELEMETRY_PRIVACY.md`, and `SECURITY.md`. Package trust rules are
documented in `docs/PACKAGE_TRUST.md`. The LLM production-readiness boundary is
documented in `docs/LLM_PRODUCTION_PATH.md`. Actor and OTP-like runtime
boundaries are documented in `docs/ACTOR_RUNTIME.md`.

See the [tensor core reference](docs/TEZZC_TENSOR_CORE.md),
[Tensor and NN implementation plan](docs/TENSOR_NN_IMPLEMENTATION_PLAN.md),
and [NPU provider verification](docs/NPU_PROVIDERS.md) for device and model coverage.

## AI and inference benchmarks

Development builds have measured CPU and CUDA inference and QLoRA fine-tuning.
The AI backends remain experimental. Deployment coverage varies by model and device.

The RTX 3060 serving test used Qwen2.5-0.5B, four request slots, 256- and
768-token prompts, and up to 32 generated tokens per request. Both engines
matched the expected token IDs and met p95 limits of 2,000 ms to first token and
150 ms between tokens.

| Engine | Weight format | Requests/s | Output tokens/s | Peak VRAM above idle |
| --- | --- | ---: | ---: | ---: |
| TezzNative | Packed Q8 | 2.4 | 76.23 | 1,343 MiB |
| llama.cpp | Same Q8 values expanded to FP32 | 4.0 | 126.76 | 2,132 MiB |

TezzNative used 789 MiB less VRAM in these runs, and llama.cpp served more
tokens per second. The runs used different resident weight formats and request
rates. A packed-Q8 VRAM comparison at the same request rate remains open.

In a separate RTX 3060 test with the same Q8_0 source weights, Qwen3-0.6B
single-stream decode reached 181.20?182.34 tokens/s in TezzNative and
237.18?239.00 tokens/s in llama.cpp. All 32 generated token IDs matched on each
of the two prompts. See the [AI benchmarks on tezznative.org](https://tezznative.org/docs/benchmarks#ai-benchmarks)
for the latency and CPU/CUDA training results.

## Quick Example

```tn
import "std"

fn fib(n:int) -> int:
  if n <= 1:
    ret n
  ret fib(n - 1) + fib(n - 2)

fn main() -> int:
  say "fib(10) = ", fib(10)
  ret 0
```

Typical commands:

```bash
tezzc check TEZZ/examples/hello.tn
tezzc run TEZZ/examples/hello.tn
tezzc buildexe TEZZ/examples/hello.tn hello.exe
tezzc buildexe TEZZ/examples/hello.tn ./hello --target linux
```

## Language Snapshot

TezzNative currently supports:

- Indentation-based blocks
- `fn`, `let`, `struct`, `enum`, `typedef`, `extern`, and `static`
- `if`, `else`, `while`, C-style `for`, `switch`, `break`, `continue`, `ret`
- Primitive types such as `int`, `float`, `char`, `str`, `void`, and
  fixed-width integers `i8`, `i16`, `i32`, `i64`, `u8`, `u16`, `u32`, `u64`
- Pointers, arrays, casts, indexing, field access, `sizeof`, and `alignof`
- `unsafe` blocks for pointer and low-level memory operations
- C ABI-oriented attributes and extern declarations
- A bundled module system and standard library

## Standard Library

The standard library in `TEZZ/lib/` includes modules for:

- Core utilities: `std`, `io`, `str`, `math`, `vec`, `arena`, `time`
- Systems work: `sys`, `mmap`, `os`, `kernel`, `arduino`, `raspi`
- Runtime concurrency: `task`, `event`, `actor`
- Networking: `net`, `tls`, `tezzserve`, `tezzapi`
- UI/application work: `gui`, `gui_win`, `tzgui`, `tzui`, `tnui`, `tezzui`
- Data and AI experiments: `tezzdb`, `tensor`, `nn`, `mind`, `trainer`, `llm`, `llm_core`, `tokenizer`, `tts`, `stt`
- Acceleration surfaces: `simd`, `intrin`, `gpu`, `npu`

Not every module has the same maturity level. Stable applications should start
with the core modules and opt into experimental modules deliberately. The
stable-candidate stdlib contract, ownership rules, failure behavior, and
verification commands are documented in `docs/STDLIB_CORE.md`.
The native TTS/STT training workflow and model limitations are documented in
[`TEZZ/docs/SPEECH_TRAINING.md`](TEZZ/docs/SPEECH_TRAINING.md).

## Tooling

The compiler and wrapper tooling are designed around a simple workflow:

- `check`: parse and type-check a program
- `run`: execute through the supported runtime path
- `buildexe`: build a native executable where supported
- `tezz init/add/remove/update/lock/publish/test/build --release`: manage
  project metadata, reproducible locks, first-party package installs, and
  release-default builds
- `fmt`: format source
- `lint`: run static lint rules
- `cheader`, `abidump`, `abiverify`: inspect and verify C ABI surfaces
- `pyext`: generate a CPython extension scaffold for ABI-safe hot functions

The VS Code extension provides syntax highlighting, snippets, and editor
integration for TezzNative files.

The first public stable-core conformance corpus is available in
`TEZZ/tests/conformance/`. Run it with:

```powershell
.\TEZZ\tests\conformance\run.ps1
```

On Linux or WSL:

```bash
bash TEZZ/tests/conformance/run.sh ./ci/bootstrap/tezzc-linux-x64
```

The current gate covers flat stable-core, parser, typecheck, diagnostics, and
stdlib-import suites. Invalid conformance tests may also have diagnostic
snippets under `TEZZ/tests/conformance/diagnostics/`, including parser and typecheck
subdirectories. Run the source and clean-SDK release checks locally on Windows
and Linux. See [Release Engineering](docs/RELEASE_ENGINEERING.md#local-release-checks)
for the commands and [Conformance](docs/CONFORMANCE.md) for the suite contract.

The developer experience lane checks actionable diagnostics, formatter
idempotence, lint rule IDs, curated examples, VS Code snippets, LSP source
health, and the first run/build path:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-dx.ps1
```

On Linux or WSL:

```bash
bash TEZZ/tests/conformance/run-dx.sh ./ci/bootstrap/tezzc-linux-x64
```

The package trust lane checks the public `tezz` tool, launchers, SemVer package
metadata, lock/registry parity, package checksums, and generated package
inventory docs:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-package-trust.ps1 -Tezzc .\ci\bootstrap\tezzc-windows-x64.exe
```

On Linux or WSL:

```bash
bash TEZZ/tests/conformance/run-package-trust.sh ./ci/bootstrap/tezzc-linux-x64
```

The native backend smoke lane builds and runs small executable programs for
hello output, loops/math, math module helpers, strings and transforms, structs,
many-argument call handling,
raw/wrapped/line/stream file IO, directory lifecycle, direct directory listing,
raw/public glob filters, portable path helpers, vectors, arenas, time
clock/sleep/UTC/local-date helpers, stdlib math/collections edge behavior,
deterministic `net` URL/HTTP parsing,
Windows/Linux x64 TCP loopback sockets, socket options, localhost socket
wrappers, keep-alive HTTP response reads, and local HTTP client/server route
helpers, local actor/mailbox/supervision helpers, plus IPv4 literal socket bind host handling:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-native-smoke.ps1
```

Local runs can use the default execute mode, `-CheckIrOnly`, or `-BuildOnly`
for deeper backend verification.

On Linux or WSL:

```bash
bash TEZZ/tests/conformance/run-native-smoke.sh ./ci/bootstrap/tezzc-linux-x64
```

The first ABI starter lane checks C header layout assertions plus structured
ABI dump and verify behavior:

```powershell
powershell -ExecutionPolicy Bypass -File .\TEZZ\tests\conformance\run-abi.ps1
```

Windows and Linux CI both run this lane with full `abiverify` against the
published SDK compiler. The JSON ABI manifest records struct sizes, alignment,
field offsets, field type shapes, function return types, and parameter shapes.

The public benchmark harness records environment metadata, bytecode timing,
native build timing, native run timing, peak memory where available, exit codes,
output hashes, and binary size:

```powershell
powershell -ExecutionPolicy Bypass -File .\benchmarks\run.ps1
```

Use `-IncludeExternal` to run optional Python, C, Node.js, Go, and Rust
comparison fixtures when those toolchains are available. See
`docs/BENCHMARKS.md` for the workload matrix and publishing rules.

Release manifests can be generated and verified with:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\release\build_release_manifest.ps1
powershell -ExecutionPolicy Bypass -File .\tools\release\verify_release_manifest.ps1
```

Installers must verify archive SHA-256 files before extraction.

On Linux or WSL:

```bash
bash benchmarks/run.sh ./TEZZC/tezzc-linux-x64 --check-only
```

## Optimization Roadmap

The current priority is trust over feature count:

1. Stabilize and document the core language subset.
2. Split stable, beta, and experimental standard library surfaces.
3. Expand compiler, ABI, and runtime conformance tests.
4. Harden x86_64 native builds before widening target claims.
5. Keep expanding package metadata, examples, diagnostics, and benchmarks.

See `docs/OPTIMIZATION_PLAN.md` for the working roadmap.

## Repository Notes

The C compiler sources live in the TEZZC submodule. The `ci/bootstrap/` compilers
support conformance checks without relying on download availability. Generated
packages go under `build/`. Keep the website in the ignored
`tezznative.org/` directory and deploy it to Hostinger over SSH from the
local workstation.

## License

See `LICENSE.txt`.
