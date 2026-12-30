# T1 shared optimizer tests

Run the differential suite from the checkout with Windows Python and a freshly built compiler. Use a new output directory each time. As in the [T0 probes](../tezx_audit/probes.py), the workspace must include the separate `TEZZ-OS` tree. The runner imports the N2 and N3 test helpers in `TEZZ-OS/scratch`, their `tezx` fixtures and the guest runner in `TEZZ-OS/tools/tezsdk`. Check that these development files are available when reproducing a run on another machine.

The full run uses Clang and LLD on Windows, QEMU system emulation, an N6-compatible TEZZOS SDK ISO, and WSL with `qemu-x86_64` and the x86-64 Linux sysroot in `/usr/x86_64-linux-gnu`.

```powershell
python -B TEZZ/tests/optimizer_t1/run.py --tezzc build/t1/ms/TEZZC/tezzc.exe --out build/t1/differential --trials 5
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc build/t1/ms/TEZZC/tezzc.exe --out build/t1/backend --trials 5
```

- `--vm PATH` overrides `TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso`.
- `--target x86_64`, `--target linux` and `--target tezzos-x86_64` restrict the run. Repeat the option to select more than one target.
- `--mode fold --mode all` checks those selections against `none`. The default checks every individual pass and `all` against `none`.
- `--trials 0` skips benchmarks.
- `--baseline` exercises an older compiler without passing T1 switches. This is a diagnostic control. The T0 hosted PE and ELF builds return 19 on the unsigned constant division in [edges.tn](edges.tn). Keep that failure visible. The expected quotient is 6,148,914,691,236,517,205.

## What counts as a pass

Each generated program must match the independently computed status and exact stdout in every mode, including scalar. The fixed random seed feeds [N3](../../../TEZZ-OS/scratch/test_tezx_n3.py) arithmetic and branch generators. The historical nested-block fixture is checked against the sum `0 - 1 + 2 - 1 + 4 - 1 = 3`. Other fixtures exercise integer width and signedness, overflow, shift counts, aliased pointer stores, module initialization, evaluation order, short-circuiting, a captured function and both ownership cleanup branches.

PE executables run on Windows. Linux ELF and the [N2 TEZX adapter](../../../TEZZ-OS/scratch/test_tezx_n2.py) run in QEMU user mode. Extra TEZX cases cover the alternate `app_main` entry, signed 64-bit results and a 32-argument function. The SDK guest creates and joins a worker and must return 42. A second build of the tail and boundary case enables guarded vector code. The QEMU execution trace must show the vector instructions only when the CPU exposes SSE2.

For source locations, run `python -B TEZZ/tests/optimizer_t1/debug_locations.py --tezzc build/t1/ms/TEZZC/tezzc.exe`. This checks the TEZX debug ranges independently against faulting instructions.

The TEZX [narrow return](narrow.tn) checks that a call returning `u8`
wraps 256 to 0 and a call returning `i8` wraps −129 to 127. The inliner
must preserve both conversions. The CTest targets `ir_validation` and
`ir_arithmetic` check malformed IR, including one invalid branch under all
128 pass masks, and compare positive and negative transformations directly.

Invalid option lists and invalid source files must preserve the previous executable and TEZX debug sidecar. Source errors must contain the required diagnostic and agree with the scalar diagnostic byte for byte. The [unreachable floating-point assignment](unreachable_float.tn) must still fail for TEZX with dead-code elimination enabled. Any failure exits nonzero. Inspect `report.json` and the failing target's `input.tn` under the chosen output directory.

## Reading the measurements

The TEZX benchmarks interleave the modes in seeded order, discard one warm-up per mode and check image reproducibility and the computed result on every run. The report includes individual nanosecond samples, medians, image bytes, executable segment bytes and ratios to scalar. A time ratio below 1 means faster. Compile timing includes compiler startup, validation and debug sidecar generation with caching disabled. Execution timing uses [N3's clock adapter](../../../TEZZ-OS/scratch/tezx/n3/time.S) from TEZX entry through the exit trap. QEMU times describe the emulated workloads only.

The `copy` benchmark copies byte arrays. The `copy` pass propagates IR register values. A separate [moves](moves.tn) workload gives folding identities to simplify. The `fold,copy,dce` build must have fewer executable bytes than `fold,dce`. The independent result is twice the sum of the integers from 0 through 999,999.

[backend.py](backend.py) keeps the shared mask at zero and builds without
debug output. It uses WSL's `x86_64-linux-gnu-objdump` to count static
frame loads and stores. The counts include local slots. Comparing the same
source under `none` and `reg` isolates traffic removed by register allocation.
The schedule, inverted branch and two-iteration loop are deliberately
controlled source variants. They measure sensitivity to those choices
without enabling a general machine scheduler or automatic unrolling.
Only compare times within an experiment. The guarded byte-copy test uses
the N3 SSE2 opt-in and the same independent checksum as the scalar control.

The division loop visits -200000 through 200000 with a constant divisor
of 256. The default suite compares no backend passes with immediate
folding. For a compiler comparison, supply an older executable. This mode
only runs the division case. It uses identical reg, imm and copy flags,
alternates launch order, discards the first pair and saves the individual
samples and disassembly counts in `division.json`. Run the `pow2_div` ABI
case as well to check individual signed and unsigned results.

```powershell
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --compare-division $env:TEZZC_REFERENCE --trials 9 --out build/division-compare
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --case pow2_div --out build/division-abi
```

The multiplication loop uses eight integer constants. Under `--tezx-opt=imm`
the compiler handles 0, 1, positive powers of two fitting a signed 32-bit
immediate and the address scales 3, 5 and 9 without IMUL. The remaining
factor 7 exercises the ordinary multiply path. Check the numerical outcome
in `stride_mul` as well as the count. The symmetric timing loop alone would
also produce 42 if every product were zero.

```powershell
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --compare-strides $env:TEZZC_REFERENCE --trials 9 --out build/stride-compare
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --case stride_mul --full --out build/stride-abi
```

The paired report in `strides.json` uses the same flags and alternating
launch order as the division comparison.

## Left-hand integer literals

The `literal` and `left` workloads check the same arithmetic against a separate oracle. The immediate pass may commute a single-use integer literal for addition, multiplication and bitwise AND, OR or XOR. Use the asymmetric `stride_mul` fixture to check operand order, side effects and boundary values as well.

```powershell
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --compare-left $env:TEZZC_REFERENCE --trials 9 --out build/left-compare
python -B TEZZ/tests/abi_t2/run.py --tezzc $env:TEZZC --case stride_mul --full --out build/left-abi
```

The paired run alternates launch order with `--ir-opt=none --tezx-opt=reg,imm,copy` for both compilers. Compare executable bytes and static instruction counts separately from the emulated loop timings in `left.json`.

## Register pressure and overlapping moves

The `pressure` workload keeps independent integer terms live in a right-nested expression. Use the compiler from before the linear-scan change as the reference. Inspect static frame traffic and code size in `pressure.json` independently of timing.

```powershell
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --compare-pressure $env:TEZZC_REFERENCE --trials 9 --out build/pressure-ab
python -B TEZZ/tests/optimizer_t1/backend.py --tezzc $env:TEZZC --trials 5 --out build/backend-gate
```

The allocator assigns single-definition intervals inside one basic block. Two volatile registers can feed outgoing calls. Four more are available for values whose last read precedes any call. The planner may return a less useful interval to its original frame slot before emission. Frame sizes stay fixed.

The `reverse` workload checks every byte around overlapping moves for 18 offsets and 97 sizes. The runner verifies the guarded reverse MOVDQU pair in the image and exercises the same image with QEMU SSE2 enabled and disabled. It needs `qemu-x86_64` even on a native Linux x64 machine. This optimization targets the memory helper. General loop vectorization is independent.

The TEZX backend recognizes a whole function consisting of one forward integer loop over three same-width buffers and a signed count. The supported operations are add, subtract, AND, OR, XOR and 16-bit multiply. Use `--tezx-opt=vector --tezx-simd=sse2-tested` only on targets with SIMD context support. The default build stays scalar. Exact aliases permit packed reads before the store. Partial destination overlap, short or unsupported counts and missing SSE2 take the original scalar path. The original loop also processes the tail.

The `map_*` cases assert the packed opcodes in the image and inspect QEMU translation traces for both CPU profiles. The `stream_*` pair uses the same optimized 1,023-element in-place kernel for 1,024 calls, varying only `--no-vectorize`. Compare medians in report.json separately from compile times and code size. Run `abi_t2/run.py` with `--case packed_map --case packed_edges --full` for additional overlap, narrowing, stride and branch oracles.

### Native x64 qualification

Run `python -B TEZZ/tests/optimizer_t1/native_maps.py prepare build/native-maps --tezzc COMPILER --report build/backend-gate/report.json` with the exact compiler used for the completed backend gate. The builder verifies each TEZX image against that report and wraps the trusted code in the existing Linux timer. On x86-64 Linux or WSL run `python3 -B TEZZ/tests/optimizer_t1/native_maps.py measure build/native-maps`. Only use probes you prepared locally. For a separate host transfer the script, maps.json and the five executables listed in the manifest, verifying their hashes independently. The harness alternates order and checks every result, recording 15 samples after warmup. Its timer covers payload entry through the exit trap, excluding host process startup.
