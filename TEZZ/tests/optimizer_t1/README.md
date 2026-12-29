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
