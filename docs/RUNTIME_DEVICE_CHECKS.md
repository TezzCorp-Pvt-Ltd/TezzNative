# Native runtime and device checks

Results for the 14 December 2026 stability build. See the
[implementation plan](LANGUAGE_STABILITY_IMPLEMENTATION_PLAN.md) for open work.

## Tensor placement and recovery

The 14 December 2026 v1.0.0 build keeps the public `nn.model`,
`nn.training` and `nn.checkpoint` entry points. Layer factories construct
models, `nn.model_placement` validates the target and stages unique parameters,
and `nn.model_state` owns the final swap. Execution and numerical kernels
remain separate. The checkpoint, inference, tokenizer and gradient readers
now share `nn.archive_io`. Use the public save and load functions in projects.
The underscored stream helpers formerly in `nn.checkpoint` are internal.

### What failed and how to recover

- The previous build let a layer with no parameters report device 99999.
  Placement and replication now validate CUDA ordinals even for empty layers.
  CPU is -1. A rejected move leaves the original tensors in place. When a
  weight is registered in two modules, move the tree containing both or
  release the other registration first.
- An ordinary FP16 SGD step with a rate of 10 billion previously returned
  success and advanced the step after overflow. The update now validates
  staged weights and moment buffers before committing. A nonfinite staged
  value returns -2. Lower the rate or change precision and retry. Validation
  uses a binary64 sum for the supported storage types and avoids allocating
  two full FP64 buffers per value. This check adds work to ordinary updates.
- The checkpoint reader validates rank, extents, element count and remaining
  payload before allocation. The test gives a two-step model just 16 bytes
  of tensor storage for a restore. The failed load preserves all six live
  parameters, both sets of moments, step and caller progress. Retrying with
  the limit lifted restores the old first step and reproduces the second.

The [training test](../TEZZ/tests/regression/sdk_ai/nn_training_recovery.tn)
embeds a 514-byte version 1 checkpoint written with the library at
`86b2bced`. The new CPU writer reproduced its SHA-256
`12a1a0e9cd1b23c529d14f102d44e63dbd71a3c023431cec559d6adcf555a28a`.
The [scalar reference](../benchmarks/references/check_training_recovery.py)
calculates the matrix output, the six MSE gradients, two AdamW updates and
both moments independently. It checks 46 expected values and the 18 stored
values. The TezzNative fixture uses an absolute tolerance of 0.000003.
A CUDA readback detaches the observation so the original tape stays live.

### Matrix views for Windows accelerators

`nn.host_view.matrix(data, capacity, offset, rows, columns, row_stride,
column_stride)` borrows an FP32 allocation for one synchronous operation.
Capacity, offset and strides count elements. The caller keeps the allocation
alive and supplies its actual capacity. The limit is 536,870,911 elements.
Positive dimensions and nonnegative strides are required. A broadcast is
valid for input. Writes require distinct addresses for every cell.

| Operation | Storage and failure behavior |
| --- | --- |
| `nn.d3d12.upload_view(view, scratch_bytes)` | Packed input needs no host scratch. Strided input needs four bytes per element. On success the caller owns a resident handle and must call `free_tensor` before ending the scope. |
| `nn.d3d12.download_view(handle, view, scratch_bytes)` | Requires matching rows and columns. A strided destination uses four scratch bytes per element. Invalid dimensions, overlapping writes and insufficient scratch return -1. |
| `nn.directml.run_views(model, input, output, scratch_bytes)` | Requires fixed rank-two FP32 ports. Reserves four bytes per input and output element together. Input is copied before execution, so the views may alias. Only a successful run writes the result. |

The scratch limit covers the wrapper's host allocations. Direct3D 12 has a
separate resident budget. DirectML owns its internal allocations and exposes
no device memory counter here. Session creation disables CPU fallback.
The tests exercise insufficient scratch, shape mismatches, recovery and
in-place output. They do not force an operating-system GPU reset or exhaust
all physical VRAM.

### Tested configurations

| Target | Evidence |
| --- | --- |
| Windows ARM64 and Linux ARM64 under WSL | Native, bytecode and IR passed the CPU recovery case. Both general suites also ran the host bounds checks. |
| Snapdragon Adreno and Intel PC with RTX 3060 | Each extracted ARM64 or x64 SDK passed six programs in native and bytecode modes. These cover resident D3D12 operations, training, DirectML ReLU, strided transfers and CPU recovery. A 32-byte resident scope rejected a third allocation and succeeded after one release. |
| RTX 3060 CUDA | The recovery test checked live weights and both moments on device 0, a failed placement, FP16 overflow and a successful retry. Four strided bridge, matrix, vision and SDK view fixtures also passed with CUDA required. |

Both Windows ARM64 and x64 installers in this release enable
`TN_D3D12_TENSOR` and `TN_DIRECTML`. DirectML still needs a matching
ONNX Runtime DirectML DLL. The CUDA verification used the separate CUDA
runtime. The x86 installer has no GPU commitment.

Run the following from the repository root. For the optional Windows
checks, point `TEZZ_TEST_DIRECTML_RUNTIME` to the absolute provider DLL
path and `TEZZ_TEST_DIRECTML_MODEL` to the fixed [1, 4] FP32 ReLU graph
from [fixture_model()](../TEZZ/tests/regression/npu/check_ort.py).
Set `TEZZ_TEST_REQUIRE_D3D12=1` to require a real adapter. For the separate
CUDA training run, set `TEZZ_TEST_REQUIRE_CUDA=1` and use a CUDA build.

```powershell
python benchmarks/references/check_training_recovery.py
tezzc run --native TEZZ/tests/regression/sdk_ai/nn_training_recovery.tn
tezzc run --native TEZZ/tests/regression/sdk_ai/nn_accelerator_views.tn
tezzc run --native TEZZ/tests/regression/sdk_ai/nn_directml.tn
tezzc run --native TEZZ/tests/regression/sdk_ai/nn_d3d12_resident.tn
```

## Native imports

A Linux ARM64 build of a program calling an absent runtime function used to
pass `buildexe --verify`. The executable could then fail when the loader tried
to resolve the call. The compiler now checks the required library's dynamic
exports before opening the output file. This works when cross-compiling from
Windows without running the target library.

The [ELF fixture](../benchmarks/interop/elf_imports.py) builds shared libraries
with GNU, System V and combined hash tables. For each table it checks six cases.

- An absent name, hidden definition, undefined reference or exported data
  object must produce a diagnostic. A fresh build must leave no executable.
  An existing output must retain its original bytes.
- Global and weak functions must link and run after removing the ELF section
  directory. The runtime loader uses the program headers.

All 18 combinations passed on Linux ARM64 and x64 under WSL. A Windows ARM64
cross-build also rejected a missing Linux ARM64 function. A valid cross-built
program bound a socket and printed its assigned port when run in WSL.

| Import inventory | Windows x86 | Windows x64 | Windows ARM64 | Linux x64 | Linux ARM64 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed mappings | 525 | 525 | 525 | 525 | 525 |
| Prefix-mapped runtime externs | 154 | 154 | 154 | 154 | 154 |
| Prefix-mapped CPU externs | 91 | 91 | 91 | 91 | 91 |
| Missing exports | 0 | 0 | 0 | 0 | 0 |

These counts describe source mappings. Aliases can share a target. Supplying
`--cpu-library` to the [inventory tool](../benchmarks/interop/runtime_exports.py)
enables the two prefix checks. The tool reads the standard library under
`--lib`, which defaults to the checkout's `TEZZ/lib`. It checks symbol names.
Only the separately tested [socket signatures](NETWORK_RUNTIME_CHECKS.md)
have a C declaration comparison. A device bridge can exist without an
installed hardware provider.

Run the following with the Linux SDK and a host C compiler. On Windows use
`tnrt.dll` and `tzcpu.dll` for the inventory and run the ELF fixture in Linux.

```sh
python3 benchmarks/interop/runtime_exports.py --library "$sdk/bin/libtnrt-native.so" --cpu-library "$sdk/bin/libtzcpu-native.so" --lib "$sdk/lib" --out build/verification/imports.json
python3 benchmarks/interop/elf_imports.py --compiler "$sdk/bin/tezzc"
```

## X11 window lifetime

On Linux ARM64 the original backend failed 10 of 400 direct opens with a
connection reset when Xvfb reset after the last client closed. The same test
had zero failures with a persistent display. Retrying only resets and broken
pipes exposed temporary resource errors as well. The final code handles
those errors and interruptions during the initial connection handshake.
It makes up to five retries, with 2, 4, 8, 16 and 32 ms delays. Successful
first opens incur no delay. The retry never replays a window or an event.

| Final Linux ARM64 check | Resetting Xvfb | Persistent Xvfb |
| --- | ---: | ---: |
| Direct native window opens and closes | 600 / 600 | 600 / 600 |
| TezzNative native window and overlay lifecycles | 200 / 200 | 200 / 200 |
| TezzNative bytecode window and overlay lifecycles | 200 / 200 | 200 / 200 |
| Desktop framework, including menus and focus | Both modes passed | Both modes passed |

Linux x64 under WSL on the Intel PC passed the same two 200-cycle programs
on each display mode and all four desktop framework runs. Across both
machines that gives 1,600 TezzNative window lifecycles. The direct open
counts and memory samples apply only to ARM64.

The direct test sampled seven open file descriptors throughout. Resident
memory stabilized at 23,560 KiB at the 100-open sampling points after warmup
in both runs. This sample cannot establish memory behavior for a long-lived
desktop project. Earlier menu failures did not record a connection error,
so their exact cause is unconfirmed.

The [reopen fixture](../TEZZ/tests/gui/x11_reopen.tn) alternates ordinary
windows and overlays. It checks presentation, close and application ownership.
Run the following from a Linux checkout with Xvfb and `xvfb-run` installed.

```sh
sh TEZZ/tests/gui/x11_reopen.sh "$sdk/bin/tezzc"
```

## Snapdragon HTP inference

The test used a separate ARM64 runtime built with `TN_NPU_ORT_QNN=ON`
and a local Qualcomm provider. The standard Windows installers do not
bundle this provider. The runtime requires an enumerated NPU, disables CPU
fallback, selects HTP and checks the device assigned to the model's input.
The CPU supplies a separate numerical reference. No NPU training was run.

The ONNX fixture uses four f32 inputs, uint8 quantization with a scale of
0.25 and a zero point of 128, ReLU and four f32 outputs. The CPU reference
rounds to the nearest integer with ties to even and clamps the encoded value
to the uint8 range before applying ReLU.

| Comparison | Exact values | Largest absolute error |
| --- | ---: | ---: |
| Inputs already on the grid, including saturation tests | 264 / 264 | 0 |
| All raw inputs | 1,225 / 1,288 | 0.25 |
| Same inputs rounded to the model grid on the host first | 1,288 / 1,288 | 0 |

The first row is a subset of the second. The last row is a separate run.
For example, raw 16.12 yielded 16.25 on HTP and 16.0 on the CPU. The
63 differences were on the positive side, from 16.12 through 31.62 in steps
of 0.25. Each was close to a midpoint. The test records each mismatch and
fails if the result is more than one step away, falls outside the model
range or disagrees away from a midpoint. It also checks invalid counts,
nonfinite inputs, unchanged output after rejection and a released handle.
The production API does not round arbitrary model inputs to this grid.

The [compiled TezzNative check](../TEZZ/tests/regression/npu/support/qnn_device.tn)
independently compared 1,280 values in each of five runs. All five runs
reported the same 63 differences. The extra eight inputs in the Python
reference include the saturation probes.

### Cross-checking dense and convolution operations

The ARM64 adapter also ran a 4 × 4 matrix that computes pairwise sums
and differences, and a 1 × 1 convolution that negates each pixel in a
2 × 2 image. Both use the same quarter-step quantization grid. Each
graph ran 322 four-value vectors, including saturation probes. Three
separate supervised runs produced the same counts.

| Graph | Exact raw outputs | Exact outputs with prepared inputs | Largest absolute error |
| --- | ---: | ---: | ---: |
| ReLU | 1,225 / 1,288 | 1,288 / 1,288 | 0.25 |
| Matrix multiplication | 1,284 / 1,288 | 1,288 / 1,288 | 0.25 |
| Convolution | 1,162 / 1,288 | 1,288 / 1,288 | 0.25 |

The verifier accepts a different code only within 1/128 of a rounding
midpoint. All four outputs must agree with one possible set of adjacent
input codes. The two outputs of each dense pair must therefore agree on
both input values. An isolated run requesting `enable_htp_fp16_precision=0`
produced the same mismatches. The tests do not establish which internal
conversion caused them. Exact raw f32 agreement remains open on HTP.
On the same Snapdragon system, DirectML on Adreno matched all 1,288 raw
values for each of the three identical ONNX graphs. CPU fallback was
disabled. This gives developers an exact option for these graphs only.

During an earlier repeat, QNN reported system error 1003 during the
matrix test and the worker stalled. The verifier now runs the device
phase in a separate process with a 90-second default deadline, including
shutdown. Use `--device-timeout 45` to repeat the supervised runs.
Timeout returns 124 and records the current stage in `results.json`.
An abnormal exit also replaces any stale success report. A forced stall
and an early worker exit exercised both paths. The application has its
own deadline and recovery policy described below.

Run the [adapter check](../TEZZ/tests/regression/npu/check_ort.py) from a
native ARM64 Python with the matching C compiler, ONNX Runtime library,
pinned headers and QNN plugin. The report in `results.json` distinguishes
a bounded rounding difference from exact agreement and from absent hardware.

```powershell
python TEZZ/tests/regression/npu/check_ort.py --provider QNN --headers $headers --runtime $runtime --plugin $plugin --cc $cc --require-device --out build/verification/qnn
```

For the TezzNative check, compile the fixture with the QNN-enabled SDK.
Run it beside the generated `relu.onnx`, matching provider runtime and
ONNX Runtime DLLs. Set `TN_NPU_EP_LIBRARY` to the plugin's full path.

### Windows QNN recovery

Windows CMake builds with `TN_NPU_ORT_QNN=ON` run the provider in
`tezz-qnn-worker.exe` by default. The ordinary Windows installers do
not include QNN. The optional ARM64 package requires matching external
ONNX Runtime and Qualcomm libraries. The device checks used ONNX Runtime
1.32.0, the 1.23.2 C headers and QNN plugin 2.7.0.

Keep the worker beside its matching `tnrt.dll`. The bytecode runner uses
the pair in the SDK bin directory. For a native application, `buildexe`
copies both files when it sees an NPU import and an isolated runtime.
It rejects a missing companion. Place the vendor's `onnxruntime.dll` and
`onnxruntime_providers_shared.dll` beside the worker in each location.
Use the full plugin path in `TN_NPU_EP_LIBRARY` and include its dependency
directory in `PATH` before starting the application.

One process serves all loaded models in a runtime. Calls are serialized.
The worker grows a shared buffer for the largest combined input and output
seen since startup. Each request has a 30-second deadline once dispatched.
A queued call can wait longer. Cleanup may wait another second for exit.
A failed inference returns `-1` without writing to the caller's output.
Treat a provider failure as loss of all model handles. Call `npu.shutdown()`,
then `npu.init()` and `npu.model_load()` before an explicit retry. Check
each result and bound retries. The runtime never replays a request or
switches providers automatically. A bad input count or nonfinite input
alone leaves the model usable. Setting `TN_QNN_ISOLATE=OFF` at configure
time restores the in-process adapter and removes this protection.

The [recovery check](../benchmarks/references/check_qnn_recovery.py) ran
real HTP sessions on Windows ARM64. Its separate test executable substituted
an ORT error or a stall after loading the model. The original hardware
error was intermittent. The injected results below measure the caller's
response to each failure, including the wait for a worker to exit.

| Injected failure | Time to report failure | Successful calls after reload |
| --- | ---: | ---: |
| QNN system error 1003 | Under 0.1 s | 32 |
| Abrupt worker exit | Under 0.1 s | 32 |
| Blocked inference | About 30 s | 32 |
| Blocked shutdown | About 30 s | 32 |

The same caller rejected both old handles after each failure. Four
threads then ran fresh in-place requests. The check also loaded four-
and 256-element models together, reused the smaller one after releasing
the larger one and verified that a missing worker reports no device.
The native and bytecode TezzNative fixture each matched the previous
1,280-value result, including the 63 adjacent rounding differences.

Use an ARM64 Python and Clang, a QNN SDK bin directory and a separate
DirectML-enabled runtime. The test writes its temporary worker under
the output directory and leaves the installed SDK unchanged.

```powershell
python benchmarks/references/check_qnn_recovery.py --sdk $qnnBin --ort $ortDir --plugin $plugin --headers $headers --cc $clang --gpu $directmlTnrtDll --directml $directmlOrtDll --out build/verification/qnn-recovery
```
