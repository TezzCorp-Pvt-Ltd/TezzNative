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

The [stability checklist](https://github.com/TezzCorp-Pvt-Ltd/TezzNative/blob/main/docs/LANGUAGE_STABILITY.md)
tracks the checks behind these ratings, the platforms exercised, and the work
remaining for each area. See the [stable API list](docs/STABILITY.md#stable-library-operations) for exact functions, ownership rules and limits.

| Area | Status | Coverage |
| --- | --- | --- |
| Core language | Stable, conformance-gated | Functions, scalar types including `bool`, arrays, structs, enums, imports, loops, explicit casts, and scoped `unsafe` operations. |
| Type system | Stable core, beta extensions | Static type and call checking, class inheritance and virtual dispatch, generics, traits, and scoped ownership. Check extensions against your target. |
| Execution | Stable bytecode and in-range signed integer casts, beta native backend | Hosted native output covers Windows and Linux x64 and ARM64. Windows x86 supports GUI and selected runtime imports through the x86 SDK. macOS has a narrower verification scope. |
| Concurrency | Stable local mailbox operations, beta async runtime | Typed futures, `async fn`, `await`, cooperative cancellation, and supervised local actors with bounded FIFO mailboxes and selective receive. Distributed actors and hot code replacement remain open. |
| Standard library | Stable numeric helpers and Unicode 17 grapheme boundaries, other modules vary | Strings and UTF-8, collections, files and directories, paths, JSON, subprocesses, clocks, math, and networking. |
| Networking | Stable HTTP status parsing, beta transports | TCP, UDP, TLS, HTTP/1.1–3, and WebSocket clients and listeners on tested targets. HTTP/2 and HTTP/3 require compatible bundled providers. |
| C and Python interop | Beta | C externs, header emission, ABI manifests, and a CPython wrapper generator for supported primitive and buffer signatures. |
| Packages and tooling | Stable local first-party imports and repair, beta tooling | Project initialization, lockfiles, package checksums, formatter, lint, doctor, build tooling, and VS Code LSP support. |
| Tensors and neural networks | Experimental | Typed tensors, runtime shapes, views, autograd, optimizers, dense and convolutional layers, recurrent layers, and attention. CPU, CUDA, and selected Direct3D 12 and DirectML fixtures have device coverage. |
| Local model inference | Experimental | Selected GGUF model families, packed quantization, bounded caches, and CPU or CUDA generation. Model compatibility and token agreement vary by backend. |
| Desktop GUI | Beta | Build retained interfaces on Win32, X11, and Wayland with responsive Flex and Grid, scoped TCSS themes, localized controls, and virtual grids. The SDK includes live inspection, component previews, headless tests, and paginated print preview with PDF export and native print dialogs. Retained layers support Direct3D 11, EGL, and software composition. [GUI guide](docs/GUI_CORE.md#desktop-starter-and-tooling) |
| TEZZOS GUI reference | QEMU verified | A freestanding TezzNative desktop runs on x64 and ARM64 in UEFI and after hardware handoff on the tested boards. [Build and driver guide](docs/TEZZOS_GUI.md) |
| TEZZOS | x64 QEMU verified | TEZZ KERNAL boots through UEFI, including an owner-enrolled Secure Boot image, or Limine on legacy BIOS. The desktop uses the retained widget stack and can persist notes on a TEZZFS SATA/AHCI volume. [Kernel and download guide](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS) |
| NPU and speech | Experimental, device-dependent | Snapdragon HTP passed an ONNX inference fixture. TTS and STT are prototype workflows. |
| Self-hosting | In development | The TezzNative bootstrap lexer runs from `TEZZ/compiler/`. Full self-hosted compilation remains open. |

See [stability](docs/STABILITY.md), [target support](docs/PLATFORM_SUPPORT.md),
[stdlib inventory](docs/STDLIB_INVENTORY.md), and [the public feature guide](https://tezznative.org/docs/features).

## Common workflows

| Task | Command or reference |
| --- | --- |
| Create and check a project | `tezz init demo` then work from the project directory |
| Format or lint | `tezzc fmt hello.tn` and `tezzc lint hello.tn` |
| Build a project for release | `tezz build --release` |
| Serve a directory locally | `tezz serve` and open `http://127.0.0.1:8000/` |
| Serve a frontend build | `tezzc serve 3000 --root dist --spa` |
| Inspect a C ABI | `tezzc cheader`, `abidump`, and `abiverify`. See [C ABI](docs/C_ABI.md). |
| Set up an editor | Use the [VS Code extension](tezznative-vscode/README.md) or `tezzc lsp --stdio`. |

For package pins and import lookup, see [package trust](docs/PACKAGE_TRUST.md).
For local servers, see [developer experience](docs/DEVELOPER_EXPERIENCE.md).

## AI and inference benchmarks

The December 6, 2026 source-build benchmark used matched Q8_0 checkpoints and
greedy generation. On RTX 3060, TezzNative ran Qwen2.5-0.5B at **291 tokens/s**
on short prompts and **205 tokens/s** after a 766-token prompt. The pinned
llama.cpp reference reached **315–319** and **285** tokens/s respectively.
All 32 output IDs matched on the long prompt. The TinyMoE benchmark also
includes Snapdragon, Intel, Ryzen, and GTX 1650 results.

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
