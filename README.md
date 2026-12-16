<p align="center">
  <img src="tezznative-icon.png" alt="TezzNative logo" width="160" />
</p>

# TezzNative

**Current release: v1.0.0 · SDK API `v1`**

TezzNative is a statically typed, indentation-based language for building
native applications. It pairs readable source with a C compiler, explicit
low-level operations, and a bundled standard library. Use the SDK to check and
run a program during development, then build a native executable for deployment.

[Website](https://tezznative.org/) · [Install](https://tezznative.org/download/) ·
[Documentation](https://tezznative.org/docs/) · [v1.0.0 changelog](CHANGELOG.md) ·
[VS Code extension](tezznative-vscode/README.md)

## Install the SDK

**Windows PowerShell**

```powershell
Invoke-WebRequest -UseBasicParsing -ErrorAction Stop https://tezznative.org/install.ps1 -OutFile install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

The installer selects the matching MSI for x64, ARM64, or 32-bit x86 and
verifies its SHA-256 checksum. The x86 SDK defaults to bytecode for `run`.
Its compiler also builds native x86 GUI executables with `buildexe`.

**Linux or WSL**

```sh
curl -fsSL https://tezznative.org/install.sh -o install.sh
bash install.sh
```

Published Linux SDKs target x64 and ARM64 and require glibc 2.41 or newer.
See the [download page](https://tezznative.org/download/) for per-architecture
packages and checksums.

Open a new terminal after installation and run:

```text
tezz --version
tezz doctor
```

## Write and run a program

Save as `hello.tn`:

```tn
fn main() -> int:
  let values: [int; 3] = [10, 20, 30]
  let total = 0
  for i = 0; i < len(values); i++:
    total = total + values[i]
  say "Total: ", total
  ret 0
```

```text
tezz check hello.tn
tezz run hello.tn --bc
tezzc fmt hello.tn
```

Build for the host. On Windows use `tezzc buildexe hello.tn hello.exe --verify`
and run `.\hello.exe`. On Linux use `tezzc buildexe hello.tn ./hello --verify`
and run `./hello`. Use `tezzc buildexe --status` to inspect the enabled targets.

Keep indentation consistent within each block. The formatter accepts
`--indent-size 2` and `--indent-size 4`. Standard library imports such as
`import "io"` resolve through the installed SDK.

## Language and library status

The [implementation plan](docs/LANGUAGE_STABILITY_IMPLEMENTATION_PLAN.md)
tracks all 15 areas in six phases. **Stable** applies to the operations in
each row. See the [API contracts](docs/STABILITY.md#stable-library-operations)
for ownership and limits and the [test record](docs/LANGUAGE_STABILITY.md)
for verified platforms.

| Area | Status | Stable coverage |
| --- | --- | --- |
| Core language | Stable | Functions, scalar types including `bool`, arrays, structs, enums, imports, control flow, explicit casts and scoped `unsafe` blocks. |
| Type system | Stable | Assignment and call checking, arity, unknown-name diagnostics, and scoped trait borrows across generic and virtual calls. |
| Execution | Stable | Bytecode development, in-range conversions between signed 64-bit integers and binary64, and [tested runtime calls](docs/LANGUAGE_STABILITY.md#native-runtime-checks) including signed 32-bit status returns. |
| Concurrency | Stable | Bounded FIFO mailboxes, selective receive, overflow reporting, restart cleanup, [compiled handler replacement and acknowledged TCP delivery](docs/ACTOR_RUNTIME.md) within a single-owner session. |
| Standard library | Stable | Decimal helpers, Unicode 17 grapheme boundaries, aligned arenas, vector growth and recovery, exact file reads, read-only file mapping, buffered write errors and UTC formatting. |
| C interop | Stable | [Direct shared-library calls](docs/C_ABI.md#direct-shared-libraries) support scalars, borrowed pointers and plain records with mixed scalar fields with `tezzc run` and `buildexe`. [Generated C libraries](docs/C_ABI.md#calling-c-from-a-generated-library) support two-way calls with plain records, borrowed scalar pointers and named scalar and record callbacks on Windows x86, x64 and ARM64 and Linux x64 and ARM64. |
| Python bridge | Stable | [Generated CPython extensions](docs/PYTHON_BRIDGE.md#ship-an-extension-with-a-native-dependency) support scalar and bounded buffer calls, bundled DLLs or Linux shared objects and optional `cp311-abi3` wheels. Windows x64 passed CPython 3.11 through 3.15. [Audited Linux wheels](docs/PYTHON_BRIDGE.md#linux-distribution-wheels) passed on Debian 12 and 13 under WSL on ARM64 and x64. |
| Networking | Stable | HTTP status and reason parsing, local port lookup, [duplicate bind rejection](docs/NETWORK_RUNTIME_CHECKS.md#listener-ownership) on IPv4 and IPv6 loopback, and [TLS client identity checks](docs/TLS.md). See the [network matrix](docs/NETWORK_RUNTIME_CHECKS.md#interoperability-and-packaging) for 1,533 peer reports across five targets. The Windows x86, x64 and ARM64 stability installers include HTTP/2 and HTTP/3 providers. |
| Packages and tooling | Stable | Local first-party imports, checksum verification, missing-file repair, formatter indentation and check mode, and diagnostics for unknown names and incomplete expressions during full-document edits. |
| Tensors and neural networks | Stable | [Tested model placement, FP16 overflow rejection and v1 checkpoint recovery](docs/RUNTIME_DEVICE_CHECKS.md#tensor-placement-and-recovery) for the documented dense training fixture. |
| Local model inference | Stable | [Pinned generation and cache checks](docs/LOCAL_AI_VERIFICATION.md#pinned-decoder-checks) for Qwen2.5 and TinyMoE on Snapdragon X Elite and RTX 3060, including context limits, bounded caches and fallback. |
| TEZZOS GUI reference | Stable | [Four QEMU configurations](docs/TEZZOS_GUI.md#verified-virtual-boards) cover the x64 and ARM64 reference desktop before and after firmware handoff, including drawing, editing, pointer input and exit. |
| Self-hosting | Stable | The bootstrap lexer's token spans and rejection cases in the conformance suite. The [experimental bootstrap](TEZZ/compiler/README.md) rebuilt itself twice on five targets through C11. Full SDK self-hosting remains open. |

### Additional capabilities under verification

The following features are available with narrower coverage. The implementation
plan lists the tests and fixes needed before each can join the table above.

| Area | Available today and remaining limits |
| --- | --- |
| Native NVIDIA interoperability | [Compile TezzNative kernels to PTX](docs/NATIVE_PTX.md) offline or launch from source through the NVIDIA driver. One-dimensional FP32 kernels ran on an RTX 3060 under Windows x64 and Linux x64 in WSL. |
| Type system and native execution | Class inheritance, virtual dispatch, generics, traits and scoped ownership. Hosted native output covers Windows and Linux x64 and ARM64. Windows x86 supports selected runtime imports and GUI workflows. |
| Concurrency and networking | Typed futures, `async fn`, `await`, cancellation, actor supervision, TCP, UDP, TLS, HTTP/1.1 through HTTP/3 and WebSockets. HTTP/2 and HTTP/3 need compatible providers. Actor peers require a trusted stream. Durable delivery and dynamic module loading remain open. |
| Standard library and tooling | UTF-8 strings, files, paths, JSON, subprocesses, clocks, math, project commands, publishing, doctor, build tools and VS Code language support. |
| C and Python interop | Direct executable callbacks, packed records and Linux wheel testing beyond the verified Debian targets remain open. |
| Tensors and neural networks | Typed tensors, runtime shapes, views, autograd, optimizers, dense and convolutional layers, recurrent layers and attention. Windows ARM64 and x64 SDKs include [Direct3D 12 and DirectML matrix views](docs/RUNTIME_DEVICE_CHECKS.md#matrix-views-for-windows-accelerators). DirectML needs a matching runtime. CUDA uses a separate build. |
| Local model inference | [Six-checkpoint Q8 comparison](docs/LOCAL_AI_VERIFICATION.md#cuda-prompt-attention-and-q8-replay). All 38 original cases matched llama.cpp for 32 output IDs, including Qwen3 Observatory. Eight of nine additional CPU cases matched. GPU first-token times and TinyLlama decoding still trail the reference. |
| Desktop GUI | Retained Win32, X11 and Wayland interfaces, Flex and Grid, TCSS, localization, virtual grids, previews, inspection, PDF and native printing, and Direct3D 11, EGL or software composition. [GUI guide](docs/GUI_CORE.md#desktop-starter-and-tooling) |
| TEZZOS | TEZZ KERNAL boots under x64 QEMU with UEFI, owner-enrolled Secure Boot or legacy BIOS via Limine. [TEZZFS recovery tests](docs/LANGUAGE_STABILITY.md#tezzos-boot-and-recovery) cover interrupted writes and saving again after rollback on SATA/AHCI. The 0.1.0 desktop booted on an i5-6300U, where restart failed. [0.1.1 x64 ISO](https://tezznative.org/download/tezzos/0.1.1/tezzos-x64.iso) boots into Notes and opens Terminal with F1. Restart and Intel 82540EM DHCP passed in QEMU. Physical retesting remains open. [Kernel guide](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS) |
| NPU and speech | [Linux audio and speech checks](docs/DESKTOP_SPEECH_CHECKS.md#speech) cover file-backed playback, capture and missing devices. The default voice failed a listening check. [Windows ARM64 QNN inference](docs/RUNTIME_DEVICE_CHECKS.md#windows-qnn-recovery) supports explicit reload after a worker failure. Snapdragon HTP matched all prepared values. DirectML matched all raw values on the same three graphs. HTP rounding, speech quality and audio device coverage remain limited. |

See [stability](docs/STABILITY.md), [target support](docs/PLATFORM_SUPPORT.md),
[stdlib inventory](docs/STDLIB_INVENTORY.md), and [the public feature guide](https://tezznative.org/docs/features).

## Common workflows

| Task | Command or reference |
| --- | --- |
| Show the compiler version | `tezzc --version` |
| Create and check a project | `tezz init demo` then work from the project directory |
| Format or lint | `tezzc fmt hello.tn` and `tezzc lint hello.tn` |
| Build a project for release | `tezz build --release` |
| Serve a directory locally | `tezz serve` and open `http://127.0.0.1:8000/` |
| Serve a frontend build | `tezzc serve 3000 --root dist --spa` |
| Build a CPython extension | `tezzc pyext values.tn extension --module values --emit-native` then [build with setuptools](docs/PYTHON_BRIDGE.md). |
| Inspect a C ABI | `tezzc cheader`, `abidump`, and `abiverify`. See [C ABI](docs/C_ABI.md). |
| Export functions to C | `tezzc cheader values.tn values.h --emit-native values.c` then compile the generated C with your caller. [Record example](docs/C_ABI.md#passing-records-by-value). |
| Set up an editor | Use the [VS Code extension](tezznative-vscode/README.md) or `tezzc lsp --stdio`. |

For package pins and import lookup, see [package trust](docs/PACKAGE_TRUST.md).
For local servers, see [developer experience](docs/DEVELOPER_EXPERIENCE.md).

## AI and inference benchmarks

On RTX 3060, the tested Q8 profiles matched all 16 llama.cpp continuations
and decoded faster on 12. Qwen3 took 165.2 ms to emit its first token on
a 766-token prompt, down from 212.3 ms. llama.cpp took 69.9 ms over
loopback. TinyLlama still decoded more slowly on all four prompts.
See the [hardware, profiles and results](docs/LOCAL_AI_VERIFICATION.md#cuda-prompt-attention-and-q8-replay)
for the ARM64 checks and the additional Qwen2.5 divergence.

These measurements characterize the tested source build and settings. See
[methodology and hardware coverage](docs/LOCAL_AI_VERIFICATION.md),
[raw comparison results](benchmarks/references/results/all-hardware-decode-2026-12-06.json),
and [the tensor and NN plan](docs/TENSOR_NN_IMPLEMENTATION_PLAN.md).

## Build from source

```sh
git clone --recurse-submodules https://github.com/TezzCorp-Pvt-Ltd/TezzNative.git
cd TezzNative
cmake -S TEZZC -B build/tezzc -DCMAKE_BUILD_TYPE=Release
cmake --build build/tezzc --config Release --target tezzc tezz
```

- [TEZZC](https://github.com/TezzCorp-Pvt-Ltd/TEZZC) is the C compiler and
  runtime submodule. On Windows the compiler is `TEZZC/tezzc.exe`, and on Linux
  it is `TEZZC/tezzc`.
- [TEZZ](TEZZ/) contains the standard library, compiler bootstrap, CLI,
  examples, and tests.
- [Benchmarks](benchmarks/) and [release tooling](tools/release/) provide
  measurement and packaging workflows.

Run core conformance from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File TEZZ/tests/conformance/run.ps1 -Tezzc TEZZC/tezzc.exe
```

```sh
bash TEZZ/tests/conformance/run.sh ./TEZZC/tezzc
```

See [conformance](docs/CONFORMANCE.md) for test expectations and
[release engineering](docs/RELEASE_ENGINEERING.md) for SDK packaging and
integrity checks.

## Contributors

- [Rohit Pathak (@RohitPathakDev)](https://github.com/RohitPathakDev)

## License and security

[License](LICENSE.txt) · [Security policy](SECURITY.md) ·
[Telemetry and privacy](docs/TELEMETRY_PRIVACY.md)
