# T1 · Shared compiler and optimizer

**21 December 2026 · Verified offline · Keep TEZX scalar by default**

[Implementation plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t1-shared-compiler-and-optimizer) · [Compiler contract](../TEZZC/docs/IR_SEMANTICS.md) · [Test guide](../TEZZ/tests/optimizer_t1/README.md) · [Raw results](../TEZZ/tests/optimizer_t1/results.json)

All seven individual experiments and the combined mode matched the scalar reference and independent expectations on the tested programs. The combined mode cut median emulated arithmetic time from 40.11 to 23.97 ms but barely changed the array copy time. Inlining alone increased executable bytes by 25% on one workload. Keep the new TEZX options available for trials. The evidence does not justify changing defaults or predicting laptop performance.

## Implementation

- The [validator](../TEZZC/src/ir_validate.c) checks module and instruction structure, register ranges, types and widths, source ownership, branch destinations and definite definitions at reachable joins and loops. It accepts the compiler's non-SSA locals. A missing label now fails validation. The compiler no longer invents a replacement destination.
- The [shared optimizer](../TEZZC/src/ir_optimizer.c) validates lowering before mutation, inlining at module scope, each selected function pass and the later native and bytecode local rewrites. The validator assumes compiler-owned arrays with accessible backing storage. The image readers and emitters retain responsibility for untrusted bytes and target-specific limits.
- The [semantics and target table](../TEZZC/docs/IR_SEMANTICS.md) specify integer width, overflow, shifts, signedness, faults, floating-point ordering, aliasing, evaluation, cleanup, services and volatile and atomic boundaries. The IR still has no dedicated atomic or volatile opcode. Provider calls remain observable. The frontend, type checker and common lowering stay shared. The image writers and calling conventions stay target-specific.
- [`buildexe --ir-opt`](../TEZZC/docs/NATIVE_BACKEND.md#shared-ir-experiments) accepts `none`, `all`, single names and unique comma-separated subsets. Selection order is fixed. Inlining and promotion precede two rounds of folding, copying, unreachable-block removal, value numbering, loop motion and dead-code removal. The two removal stages share `dce`. Explicit choices isolate the passes from extra hosted local optimizations and implicit vectorization. The ordinary hosted pass set excludes the new copy pass.
- A nonempty TEZX shared selection first checks scalar lowering in memory. This extra work preserves rejection of unsupported instructions even when a pass would delete them. TEZX machine optimizations and guarded SSE2 remain separate controls. Inlined instructions retain their source function and line. The caller owns the result move.

## Verification

The compiler under test was built from a copy of the working tree. Parent `6f114ea6497e`, TEZZC `bf2ac5ff8516` and TEZZ-OS `0c03d9f39f18` are base revisions with local changes. The raw record includes source digests and the guest image digest. The 413 compiler inputs matched between the build copy and checkout. Compiler SHA-256 was `58745103e876fd7e9daf50d0bf52fdb7296c357a4f07c6d2306704b01018630c`.

Windows ARM64, MSVC Release, Visual Studio 18 2026, Clang/LLD, WSL, QEMU x86-64 10.2.1 and the existing private SDK guest were used. The shared differential targets were TEZX x64, PE x64 and Linux ELF x64. Other targets received baseline or supplementary checks. No Dell measurement, signed release, kernel, runtime provider or installer change is part of this result.

| Check | Final result |
| --- | --- |
| CTest | `ir_validation`, `ir_arithmetic` and `tezx_lowering` passed. The validator exercised 78 negative checks. A separate bad branch failed before any function changed under all 128 masks. The arithmetic suite also passed Clang address and undefined-behavior sanitizers |
| [Differential runner](../TEZZ/tests/optimizer_t1/run.py) | 261 program/mode checks passed. Nine modes each ran 13 TEZX, eight PE and eight ELF programs. The runner checks exit values and output against independent expectations, including the scalar run. Seed `0x54455A58` |
| Feature dispatch | All nine TEZX tail tests took SSE2 with the feature present and the scalar path with SSE2 masked. Each path returned the expected result |
| Rejections | 63 source rejection checks matched the scalar diagnostic byte for byte. 21 malformed switch combinations failed. Existing executable and debug files survived. Reversing the list of all seven passes gave the same edge-case image |
| [Source ranges](../TEZZ/tests/optimizer_t1/debug_locations.py) | Nine shared modes with both `--tezx-opt=none` and `all` passed division, bounds and initializer location checks from two directories. Debug sidecars did not change image bytes. The N6 symbol suite also passed |
| Language and runtime | 39 conformance checks passed. Windows ARM64 regression suite recorded 363 bytecode, 362 native and 155 diagnostic passes, five skips and two known CUDA failures. All 364 selected hosted C sources emitted successfully |
| [T0 replay](TEZX_FEATURE_MATRIX.md) | Two passes over 136 target cases each yielded 82 executions, 48 rejections and six structural emissions. No result, application exit, recorded diagnostic or SDK match changed. All ten runnable TEZX images matched the staged SDK byte for byte |
| N2 | 59 inspector cases, 20 rejected builds, 16 fixtures at two load addresses and the launch checks passed. The ABI controls passed at `-O0`, `-Os` and `-O2` |
| Lowering, readers and N3 | Two reproducible runs each covered 13 IR cases in two modes, 13 emission checks, 26 reader cases, 81 program/machine-mode checks, six bad options and three diagnostics |

The [edge cases](../TEZZ/tests/optimizer_t1/edges.tn) exercise signed and unsigned limits, conversion widths, shift counts and wrapping arithmetic. The [effects fixture](../TEZZ/tests/optimizer_t1/effects.tn) checks an exact `1234` ledger, module initialization, call order, short-circuiting and aliased pointers. The suite also exercises ownership cleanup, captures, launch initialization, 32 arguments and an actual [worker](../TEZZ/tests/optimizer_t1/worker.tn) in the unchanged SDK guest. The historical nested-block case compares against 5. The new runner independently expects `0 − 1 + 2 − 1 + 4 − 1 = 3` for `classify(6)` and leaves the original T0 input intact.

### Problems found and resolved

| Observation | Resolution and evidence |
| --- | --- |
| Hosted constant unsigned division in the edge case exited 19 | Use the operand's unsigned interpretation and defined bit operations. The edge case now exits 42 in all three targets and all nine modes |
| More conservative handling of loads exposed an unresolved `pass` symbol | Lower a standalone `pass` as a no-op. `runtime_trait_dispatch` and `scoped_inheritance` now build and run |
| Dead-code removal hid an unsupported TEZX floating-point assignment | Require the scalar target check. [Unreachable float](../TEZZ/tests/optimizer_t1/unreachable_float.tn) still fails in every mode |
| Early inlining returned 256 for a `u8` result | Keep calls requiring conversions, normalized booleans or hidden aggregate parameters. The [narrow fixture](../TEZZ/tests/optimizer_t1/narrow.tn) checks 256 → 0 and −129 → 127 |
| Optimizations could lose fault locations and local value kinds | Retain inline origins, typed moves and escaping storage. Check source ranges, definite stores and register provenance before accepting substitutions |

### Known limits and baseline failures

- `codegen/check_ptx_device.tn` still fails on the bytecode path at `cuInit` and on the ARM64 native path at `cuMemFree_v2`. The five skips cover the two Linux-specific tests on both backends and native `vm_async_runtime`. The [raw record](../TEZZ/tests/optimizer_t1/results.json) names each exception.
- The separate `backend_target_gates.py` script fails on Windows ARM64 in both T0 and T1. It expects a missing x86 hosted ABI diagnostic. The installed runtime DLL fails architecture validation first. All nine modes gave the same rejection and left no x86 output. Separate checks ran x86 unsigned arithmetic and ARM64 async successfully. Both Mach-O cross-builds passed their structural smoke checks with the script's source layout. ARM64 Mach-O still needs the bare `lib` location to avoid unresolved `len` from the automatic prelude. There was no macOS execution.
- The T0 replay uses its existing x64 compiler for the Windows x64 `async_await` case and the matching x64 runtime for Linux. That Windows case remains a compatibility control. Hosted code generation changed 68 artifact hashes and two generated C hashes. Their recorded outcomes stayed the same. The T0 source snapshot remains frozen. `matrix.py --check` verifies that record, while its source-pinning check intentionally distinguishes the modified compiler.

## Measurements

Each cell below gives **median compile ms / median run ms / executable bytes** for TEZX. Each mode had one discarded warm-up and five measured runs in interleaved order. The runner checked every answer and repeated image digest. Build times include compiler startup and debug output with the cache disabled. Run times use the N3 timer from entry to the exit trap. The full file size for these samples was 4,096 bytes plus the executable segment.

| Shared selection | Arithmetic | Byte array copy | Register moves |
| --- | ---: | ---: | ---: |
| `none` | 19.57 / 40.11 / 1019 | 20.18 / 45.13 / 1280 | 18.97 / 33.48 / 791 |
| `fold` | 16.27 / 41.98 / 1019 | 18.92 / 44.74 / 1237 | 16.53 / 33.09 / 782 |
| `promote` | 17.55 / 39.80 / 997 | 17.51 / 46.00 / 1280 | 20.80 / 33.73 / 769 |
| `copy` | 18.97 / 40.82 / 1019 | 19.06 / 44.21 / 1280 | 18.99 / 32.11 / 791 |
| `gvn` | 16.40 / 41.28 / 1019 | 19.09 / 43.59 / 1186 | 17.52 / 34.47 / 779 |
| `dce` | 16.92 / 39.87 / 1019 | 16.42 / 47.06 / 1280 | 17.64 / 34.02 / 791 |
| `licm` | 17.75 / 39.91 / 1019 | 18.13 / 45.16 / 1280 | 18.64 / 32.04 / 791 |
| `inline` | 18.97 / 28.37 / 1100 | 17.61 / 42.42 / 1280 | 17.94 / 24.07 / 991 |
| `all` | 16.87 / 23.97 / 1036 | 17.98 / 44.98 / 949 | 19.36 / 12.32 / 697 |

- The complete selection reduced median execution time by 40% on arithmetic and 63% on moves. It added 17 executable bytes on arithmetic and saved 94 on moves. On array copy it saved 331 bytes with less than 1% time change. These small loops are sensitive to the number of residual calls and instructions.
- Inlining on its own removed calls but duplicated code. Arithmetic grew by 81 bytes and moves by 200. Later simplifications recovered much of that cost. The `copy` pass alone emitted identical images to scalar on all three programs. To expose its effect, `fold,dce` took 19.10 / 32.97 ms and 726 bytes on moves. Adding `copy` took 19.63 / 30.60 ms and 702 bytes. Folding created moves for propagation and elimination.
- Several slower samples had identical binaries. For example, array copy with `dce` measured 47.06 ms against 45.13 ms for the identical scalar image. Process startup, concurrent test load and QEMU variation limit the timing resolution. Shared trials include the scalar preflight and extra validation. Five samples cannot establish a general compile-time gain or a small runtime regression. Use the [individual samples and image hashes](../TEZZ/tests/optimizer_t1/results.json) for comparisons.

### Separate machine-code trials

[Backend trials](../TEZZ/tests/optimizer_t1/backend.py) held shared optimizations off and omitted debug output. The first five rows share a computation. The last two compare a separate byte-copy workload. Frame counts measure static RBP-relative moves including locals. They estimate spill pressure, with no claim about dynamic spill counts.

| Variant | Compile ms | Run ms | Executable bytes | Frame stores / loads | Branches | XMM operations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `scalar` | 14.93 | 11.05 | 1245 | 42 / 62 | 31 | 0 |
| `registers` | 14.95 | 7.25 | 1015 | 5 / 25 | 31 | 0 |
| `schedule` | 15.06 | 10.84 | 1245 | 42 / 62 | 31 | 0 |
| `layout` | 14.89 | 11.23 | 1245 | 42 / 62 | 31 | 0 |
| `unroll2` | 15.81 | 11.29 | 1846 | 68 / 105 | 33 | 0 |
| `copy` | 15.35 | 41.36 | 1280 | 46 / 55 | 29 | 0 |
| `guarded` | 15.30 | 10.13 | 1384 | 46 / 55 | 33 | 2 |

Register allocation eliminated 74 static frame moves and reduced median emulated time by 34%. Reordering independent operations and reversing a branch changed time by less than 2% with equal static counts. Two-way unrolling expanded the loop body and added 69 frame moves without a timing win. The schedule, layout and unroll rows use controlled source variants. No new machine scheduler, branch rewriter or automatic unroller was enabled. The guarded vector copy used 104 extra bytes and reduced time by 76% in that trial. It still requires explicit OS-state opt-in and the runtime feature test.

## Reproduction and rollback

Use the prerequisites in the [test guide](../TEZZ/tests/optimizer_t1/README.md). From the repository root, use a fresh output folder. The isolated source copy keeps CMake's output away from the working SDK.

```powershell
$base = 'build/t1-replay'
if (Test-Path $base) { throw 'Use a new directory' }
$copy = New-Item -ItemType Directory -Path "$base/ms/TEZZC" -Force
Copy-Item -Path TEZZC/CMakeLists.txt,TEZZC/src,TEZZC/lib,TEZZC/include,TEZZC/third_party,TEZZC/runtime,TEZZC/tests,TEZZC/tools -Destination $copy.FullName -Recurse
cmake -S $copy.FullName -B "$base/ms/b" -G 'Visual Studio 18 2026' -A ARM64 -DBUILD_TESTING=ON
cmake --build "$base/ms/b" --config Release --parallel 5 --target tezzc ir_validation ir_arithmetic tezx_lowering
$env:TEZZ_SDK_ROOT = $PWD.Path
$env:TEZZ_BUILD_CACHE = '0'
$cc = "$base/ms/TEZZC/tezzc.exe"
ctest --test-dir "$base/ms/b" -C Release --output-on-failure -R '^(ir_arithmetic|ir_validation|tezx_lowering)$'
python -B TEZZ/tests/optimizer_t1/run.py --tezzc $cc --out "$base/differential" --trials 5
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $cc --out "$base/backend" --trials 5
python -B TEZZ/tests/optimizer_t1/debug_locations.py --tezzc $cc
python -B TEZZ-OS/scratch/test_tezx_n2.py --tezzc $cc --out "$base/n2"
python -B TEZZ-OS/scratch/test_tezx_n6_symbols.py --tezzc $cc
powershell.exe -NoProfile -ExecutionPolicy Bypass -File TEZZ/tests/conformance/run.ps1 -Tezzc $cc
python -B TEZZ/tests/run.py --suite regression --backend both --compiler $cc --out "$base/regression"
```

For the two-pass comparison, repeat the [T0 drivers](TEZX_FEATURE_MATRIX.md) using this compiler, fresh output directories and the frozen `build/t0/x64` async provider. Compare `result`, `application_exit`, `diagnostic` and `sdk_match` in `record.probes` with `evidence.json`. Do not refresh T0. For hosted C, compile regression `.tn` files with `buildir SOURCE OUTPUT --target hosted-c`, excluding support directories, `linux_*` and cases with a `.diag.txt` sibling. The Windows check used `TEZZ_SDK_ROOT` pointing at the checkout's `TEZZ` directory for those emissions.

For a suspect transformation, rebuild with `--ir-opt=none` and, on TEZX, `--tezx-opt=none` without the SIMD opt-in. Add individual switches to isolate it. Retain validation and the failing fixture. For a compiler-wide regression use the frozen T0 compiler in a separate output tree. This work leaves the deployed SDK and OS unchanged.

## T2 handoff

1. Resolve specialized signatures and portable declarations while keeping unsupported reachable imports rejected. Track float instructions, typed memory, aggregate returns and cleanup independently.
2. Run new positive and negative fixtures with scalar, each pass and the combined mask. Preserve worker roots, the launch contract and line ranges. Review runtime-provider and Mach-O limits separately from optimizer results.
3. Keep escape analysis, PGO and LTO deferred until representative workloads exist. Revisit defaults only with repeatable application-level costs, including code size and startup on hardware. Build 100 remains on hold.
