# TezzNative kernels on NVIDIA hardware

The experimental backend compiles a single TezzNative kernel to PTX.
The compiler, driver bindings, examples and new tests are written in TezzNative.
The existing `tezzc` compiler builds the host tools. The device path uses
the installed NVIDIA driver directly. The CPU compiler, CUDA C++ inference
kernels and SDK installer are unchanged.

## Compile offline

Run from the source root with a current `tezzc`. Use a fresh output name.
No GPU is needed for this step.

```powershell
tezzc buildexe TEZZ/compiler/tezz.tn bootstrap.exe --verify
.\bootstrap.exe emit-ptx TEZZ/examples/ptx/axpy.tn axpy.ptx
tezzc run TEZZ/tests/regression/codegen/check_ptx.tn --bc
```

On Linux use `./bootstrap` and omit the executable suffix. For a smaller
standalone compiler, build `TEZZ/compiler/tezz_ptx.tn` and pass the two file
names directly. Both commands use [the same compiler](../TEZZ/compiler/lib/ptx.tn).
The NVIDIA toolkit is optional for offline assembly checks such as
`ptxas -arch=sm_86 -v axpy.ptx -o axpy.cubin`.

## Run on Windows x64

Use a fresh build directory and a compiler with direct native `--link`
support. The older December 7 x64 binary rejected `cuInit`. A compiler from
[TEZZC bf2ac5f](https://github.com/TezzCorp-Pvt-Ltd/TEZZC/tree/bf2ac5f)
supports this path. The linker stages a copy of the provider next to the
executable. Remove only that generated copy before running so the OS loads
the installed driver. Never redistribute driver files.

```powershell
$ErrorActionPreference = 'Stop'
$symbols = (Select-String -Path TEZZ/lib/nvidia.tn -Pattern '^extern fn (\w+)' | ForEach-Object { $_.Matches[0].Groups[1].Value }) -join ','
$provider = "$symbols=$env:SystemRoot\System32\nvcuda.dll"
New-Item -ItemType Directory -Path ptx-demo | Out-Null
tezzc buildexe TEZZ/examples/ptx/driver.tn ptx-demo/driver.exe --link $provider --verify
if ($LASTEXITCODE -ne 0) { throw "Link failed" }
Remove-Item -LiteralPath .\ptx-demo\nvcuda.dll
.\ptx-demo\driver.exe axpy.ptx
```

## Run on Linux x64 in WSL

Use the NVIDIA driver supplied by WSL. On native Linux select the actual
system `libcuda.so.1` path for that machine. Native Linux hardware testing
is still open.

```sh
set -eu
tezzc buildexe TEZZ/compiler/tezz.tn bootstrap --verify
./bootstrap emit-ptx TEZZ/examples/ptx/axpy.tn axpy.ptx
symbols=$(sed -n 's/^extern fn \([a-zA-Z0-9_]*\)(.*/\1/p' TEZZ/lib/nvidia.tn | paste -sd, -)
mkdir ptx-demo
tezzc buildexe TEZZ/examples/ptx/driver.tn ptx-demo/driver --link "$symbols=/usr/lib/wsl/lib/libcuda.so.1" --verify
unlink ptx-demo/libcuda.so.1
LD_LIBRARY_PATH=ptx-demo:/usr/lib/wsl/lib ./ptx-demo/driver axpy.ptx
```

For direct compilation in memory, substitute
[`check_ptx_device.tn`](../TEZZ/tests/regression/codegen/check_ptx_device.tn)
for `driver.tn` using the full source path, rebuild in a fresh directory
and run without arguments. It uses [`ptx_device.open_source`](../TEZZ/compiler/lib/ptx_device.tn)
to derive the entry name and buffer count from the compiler before loading PTX.

## Kernel and launch contract

[The AXPY example](../TEZZ/examples/ptx/axpy.tn) updates each element of
`y` with `2*x + y`. Every active lane owns the element at `gpu_tid()`.
The compiler emits [PTX 7.0](https://docs.nvidia.com/cuda/parallel-thread-execution/index.html)
for `sm_75` with 64-bit addresses. The host checks for compute capability
7.5 or newer and driver API version 11.0 or newer. Driver JIT errors propagate.

- Use one `kernel fn` with one to eight `*f32` buffers, an `unsafe` block,
  at least one store and a final `ret 0`. A `*char` parameter can be cast
  to `*f32`. All buffers hold four-byte elements. Only lane-local indexing
  is supported.
- Expressions allow FP32 loads, immutable local values, plain decimal
  constants, parentheses, unary minus and the four basic arithmetic operators.
  Operations use separate round-to-nearest FP32 instructions. Control flow,
  arbitrary address arithmetic, scalar parameters, reductions, shared memory
  and tensor cores remain outside this subset.
- The entry symbol is `tn1_b<N>_<name>`. Its parameters are N 64-bit device
  pointers in declaration order and a trailing unsigned 32-bit element count.
  A lane guard precedes memory access. The host issues 128 threads per block.
- The parser limits source and output to 1 MiB each, names of entries to 120
  bytes, bindings to 128, expression depth to 48, decimal spellings to 38
  characters and temporary registers to 4095. Unsupported constructs fail
  before the CLI opens its output.

## Ownership and errors

Use a zeroed `NvidiaSession`. [The driver example](../TEZZ/examples/ptx/driver.tn)
shows the sequence of calls. Only load trusted PTX. Arity in the symbol
prevents accidental mismatches and provides no sandbox for external code.

1. `nvidia.probe` returns device count, name, memory, driver and compute capability.
   `nvidia.open` retains and pushes the primary context, loads the module and
   allocates separate buffers of equal capacity. Memory is reused until close.
2. Upload every buffer, including initial values for output buffers. Pass
   valid host pointers with space for at least the requested number of FP32
   elements. Capacity and transfer lengths are in elements. Each upload
   establishes the initialized prefix for that buffer.
3. Launch one or more times, then download results. Launch synchronizes the
   context and can wait for unrelated work in that context. Concurrent
   scheduling and asynchronous transfers remain open.
4. Call `nvidia.close` on every exit path. Close nested sessions in reverse
   order on the same thread. Keep live sessions in place and preserve their
   current context. Close frees buffers, unloads the module, pops the context
   and releases the primary-context reference.

Zero indicates success. Positive results come from the [driver API](https://docs.nvidia.com/cuda/cuda-driver-api/group__CUDA__EXEC.html).
Local errors are `-1` for invalid arguments or ranges, `-2` for an unsupported
device or driver version, `-3` for an inactive or wrong context, `-4` for
incomplete uploads and `-5` for source rejection in the in-memory bridge.
Direct provider imports require the driver at application load time.
Keep offline tools independent of the driver module.

## Verification on December 16, 2026

| Check | Result |
| --- | --- |
| Windows ARM64 bootstrap | Native, bytecode and rebuilt compiler emitted identical AXPY PTX. Two bootstrap rebuilds, 21 programs, 36 diagnostics and two runtime errors passed. |
| Offline NVIDIA assembly | CUDA 12.8 ptxas assembled AXPY for SM 75 and SM 86, with 10 registers and zero spills. |
| Compiler regressions | Arithmetic order, guard position and 14 invalid kernels passed on Windows ARM64, Windows x64 and Linux x64 in WSL. |
| GeForce RTX 3060 12 GB, Windows x64 and WSL x64 on the same PC | Two launches returned 257 exact values and preserved the next element. Arity, missing uploads and range checks passed. In-memory kernels passed with one and eight buffers. |

The AXPY PTX SHA-256 was
`3c6865bd3eb164416d8a9b5c116474c51a1bcd34e3b3bbbd9169d5abaddd5f50`.
These tests establish correctness for the listed kernels. They provide no
inference speed comparison or evidence for other GPUs.
