# T2 · TEZX language and calling conventions

**Verified for the x86-64 test matrix on 21 December 2026.** The same 35 valid programs ran on Windows PE, Linux ELF and TEZX. Seven invalid programs produced matching front-end diagnostics. The existing TEZZOS loader ran current and earlier images. T2 keeps the TEZX 1.0 envelope, entry points, service interface, feature mask and optimizer defaults. No installed OS, signing key or published SDK changed.

[Phase requirements](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t2-tezx-language-and-calling-conventions) · [Test guide](../TEZZ/tests/abi_t2/README.md) · [Results and digests](../TEZZ/tests/abi_t2/results.json)

## What changed

- The [x64 emitter](../TEZZC/src/ir_x64_emit.h) shares scalar SSE2 arithmetic, comparisons and conversions. [TEZX lowering](../TEZZC/src/ir_x64_tezx.c) handles typed storage, globals, constants, calls, returns, overlapping moves and console output. The [formatter](../TEZZC/src/ir_x64_float_output.h) gives PE, ELF and TEZX the same decimal spelling.
- [IR generation](../TEZZC/src/ir.c) snapshots an earlier by-value argument before a later argument can change it. Scoped values keep their existing ownership and cleanup paths. The hosted x64 emitter also accounts for a hidden result pointer when all 32 declared parameters are in use.
- [Declaration checks](../TEZZC/src/main.c) and the [private signature rules](../TEZZC/src/tezx_signature.h) work on concrete specializations. The entry module retains its functions, including worker entry points. Imports contribute definitions transitively through direct calls, address references and module initialization. An unused hosted function in an imported module no longer blocks portable code.
- An external function in the entry module, an external global anywhere, or a selected host call or host function address still fails. The only external declarations with target implementations are the exact integer signatures of `tezzos_call` and `tezzos_worker`. The mixed-module test follows an initializer, an indirect callback and a worker provider. The negative tests cover taking a host address and calling a host function during initialization.

## Value layout and calls

The [N1 contract](../TEZZ-OS/docs/tezx/N1.md) governs the public boundary. Keep one `main() -> int` or `app_main(launch:*u8) -> int`. External adapters use full-width integer, Boolean and pointer slots. Pass records across that boundary through typed pointers. Private float and aggregate calls below apply to functions built together inside one image. They create no new public ABI version.

| Value | Layout and private transfer |
| --- | --- |
| Integer, Boolean, enum, pointer | Little-endian fixed-width integers. Sign-extend signed and zero-extend unsigned narrow arguments and returns. Boolean memory is one byte with value 0 or 1. Enums use signed 64-bit values. Pointers occupy eight bytes. |
| Floating point | Store 1 byte for each f8 format, 2 for f16 and bf16, 4 for f32 and 8 for f64. Carry bits in the low part of a zero-extended integer slot. The same rule applies to a scalar result in RAX. |
| Record | Resolve nested types first. Place each field at its next natural alignment in declaration order. Round the total up to the largest field alignment, including tail padding. Padding carries no language value. Incomplete, zero-sized and invalidly aligned aggregate signatures are rejected. |
| Fixed array | Elements are contiguous at the element's size and alignment, including any record tail padding. A zero-length array reserves one alignment unit and has no accessible elements. |
| `Result<T,E>` | A one-byte `is_ok` tag at offset zero selects success (1) or error (0). Round the following offset to the larger payload alignment. Both variants share that offset. Reserve the larger payload size and round up to the aggregate alignment. Only the active variant owns a value. |

A private call uses up to 32 declared parameters. A record or array result reserves an additional leading slot pointing to caller-owned result storage. Aggregate inputs travel by address and the callee takes a private copy. Both direct and indirect calls account for the extra result slot. The type checker verifies callback types. Lowering also checks callable shape, argument count and return storage size and alignment. This includes class dispatch, closures and associated trait implementations.

Slots 1–6 use RDI, RSI, RDX, RCX, R8 and R9. Slot 7 is at entry RSP + 8, with successive eight-byte slots above it. Padding follows the arguments. The caller aligns RSP to 16 bytes before a call and reclaims the outgoing area. Preserve RBX, RBP and R12–R15, keep R15 reserved and return with the direction flag clear. TEZX uses neither a red zone nor Win64 shadow space. Hosted C interoperation follows the [C ABI guide](C_ABI.md) independently.

## Numeric behavior

Scalar f32 and f64 operations use their declared precision and the [TEZZOS task FP environment](../TEZZ-OS/kernel/task_context.h). The [loader](../TEZZ-OS/kernel/tezx_task.h) requires FP state support. Vector copy and length optimizations still require explicit opt-in. Tested behavior includes subnormals, signed zero, both infinities, round-to-nearest with ties to even and NaN comparisons. For unordered operands only `!=` is true. Negating zero reverses its sign.

Float conversion to `int` truncates toward zero. Invalid signed 64-bit conversions and the tested invalid unsigned conversions return the bit pattern `0x8000000000000000`. The unsigned path also accepts representable values above the signed maximum. [Boundary tests](../TEZZ/tests/abi_t2/fp_edges.tn) distinguish the last in-range values from overflow. Reduced storage formats use the existing portable bit-conversion helpers.

Floating `say` and `say_f` use six significant decimal digits, ties to even, lower-case special values and a signed exponent with at least two digits. Exponents −4 through 5 use fixed notation after rounding. The implementation uses 392 bytes of frame space, emits no locale-dependent punctuation and keeps TEZX short-write handling. This deliberately changes hosted x64 output for some programs. For example, one millionth previously printed as `1e-006` on PE and `0.000001` on ELF. All three now print `1e-06`.

## Verification

The isolated Release build used MSVC on Windows ARM64. Source bases were TezzNative `6f114ea6497e`, TEZZC `bf2ac5ff8516` and TEZZ-OS `0c03d9f39f18`, including the local development changes. The results file identifies the compiler and SDK VM by SHA-256. The T0 audit stays frozen.

| Check | Result |
| --- | --- |
| 42 cases across 10 PE, 10 ELF and 12 TEZX configurations | 1,344 passed, including 1,120 program executions and 224 expected rejections. Includes nested calls, 7 and 32 parameters, hidden returns, layout, aliasing, cleanup order, specialized generics, traits, classes, closures and typed errors |
| Separate live x86-64 desktop | 351 Windows runs and 351 WSL Linux runs including two C references. Another 35 combined TEZX builds ran in the Linux probe. All 737 passed. These repeat selected tests on the second machine |
| Target boundary | 100 expected rejections across ten configurations. Diagnostics preserved source locations and prior image and debug files. All ten mixed-provider runs passed |
| Exact decimal output | 2,456 values across six formats and two optimization settings, including one-byte writes and a base address above 4 GiB |
| Unchanged TEZZOS SDK guest in QEMU | 13 current cases in default and combined modes, plus ten hash-checked earlier images. All 36 launches returned expected output and status |
| Existing suites | Three CTest targets, 39 conformance cases, 32 T1 case/target pairs in nine modes, seven backend experiments, N2 loader and N3 option checks, N6 and T1 debug locations passed |
| Broader ARM64 regression | 880 passed, five skipped and two existing CUDA failures. `check_ptx_device.tn` lacks `cuInit` in the bytecode VM and `cuMemFree_v2` in ARM64 lowering |

Nine of the ten archived programs have matching source cases in this matrix. All nine rebuilt byte-for-byte under the default TEZX flags. The tenth image, `task_sync`, ran unmodified. Async provider work belongs to T4.

Across the 35 programs, default TEZX images total 462,514 bytes and the all-IR-pass images total 420,059 bytes. In the 34 cases shared with the immediately preceding formatter build, the shared formatter added 18,432 bytes in aggregate to PE files. ELF and TEZX file totals were unchanged. Three measured N3 trials after warm-up put scalar and combined median QEMU times at 41.92 and 9.62 ms for arithmetic, and 44.45 and 8.74 ms for copy. Other tests were running concurrently. Treat timings as smoke measurements. They do not establish a Dell speedup or justify changing defaults.

## Reproduction and rollback

Build in a fresh directory using the [isolated T1 build steps](TEZX_T1_OPTIMIZER.md#reproduction-and-rollback). Run the [T2 commands](../TEZZ/tests/abi_t2/README.md) with the resulting compiler. Supply both the frozen image directory and trusted SDK guest for compatibility. The desktop replay used the same binary hashes, native Windows PE execution, Linux ELF execution in WSL and the N2 probe for TEZX. It checked status, stdout and stderr, then removed its temporary files.

For an optimization regression, compare with `--ir-opt=none --tezx-opt=none` on TEZX and `--ir-opt=none` on hosted targets. For a lowering or spelling regression, use the preceding isolated compiler and its matching fixtures. Affected new sources may require T2. Keep earlier signed images and the current production toolchain intact. Physical Dell execution, preemption under sustained FP workloads and a new SDK release remain outside this gate.

## T3 handoff

Keep the layout and argument-order tests as regression cases. Exercise the active result variant, moved captures, early returns and close-once ownership under allocation failure. Extend the portable module checks to strings, Unicode, collections and library providers. Leave asynchronous execution and cross-task ownership acceptance for T4.
