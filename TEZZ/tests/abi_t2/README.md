# T2 x64 differential checks

Use Windows with x64 execution support, Python 3, Clang, LLD and WSL with
`qemu-x86_64` and the x64 Linux runtime. The C reference additionally
requires Clang's Windows SDK environment and WSL's `x86_64-linux-gnu-gcc`.
Run from the repository root with fresh output paths.

The default suite includes annotated borrow acceptance and rejection,
preference packet round trips and the graphics tile lifecycle and path
fixtures. Use `--case parameter_borrow`, `--case preferences`,
`--case graphics_tiles` or `--case graphics_tiles_path` with `--full` to
exercise a single positive example across the optimization matrix.

```powershell
python TEZZ/tests/abi_t2/run.py --tezzc build/t2/ms/TEZZC/tezzc.exe --out build/t2-diff-gate --full --c-abi
python TEZZ/tests/abi_t2/format.py --tezzc build/t2/ms/TEZZC/tezzc.exe --out build/t2-diff-format
python TEZZ/tests/abi_t2/limits.py --tezzc build/t2/ms/TEZZC/tezzc.exe --out build/t2-limits --legacy build/t1/verified-final-p/1/staged --guest TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso
```

To narrow a run, repeat `--case NAME` or `--target TARGET`. Omit `--full`
to skip the seven individual IR passes. Every run checks the compiler defaults,
explicitly disabled IR optimization and all IR passes together. TEZX adds
backend-only and combined optimization. The compiler cache is disabled.

- The T0 audit provides the portable language inputs and expected hosted
  outcomes. Its old TEZX rejections document the original gaps. A T2 pass
  requires the same portable outcome on all three targets, including the
  compiler diagnostics for invalid programs.
- The L1 associated type fixtures under `regression/generics/associated_bounds*`
  exercise generic and runtime dispatch, forward layout, source packages
  and constraint failures. Run `--case associated_bounds` for the integer
  row-key example alone. Each negative fixture must reject before emission
  and match its expected diagnostic on all three targets.
- The `trait_defaults*` cases cover local and imported default methods,
  explicit overrides, inheritance and ambiguity. The ownership cases cover
  moves and suspension during a pending array access. `pending_snapshot`
  checks that copying the value first still executes and drops each owner
  once. The `value_history*` cases check the portable history container.
- `stride_mul` tests signed and unsigned products, wraparound, side effects
  and the immediate multiplier boundaries. Pair it with the
  [backend measurements](../optimizer_t1/README.md).
- The packet probe appends `packet_main.tn` to the record definitions and
  transformations from [the C ABI example](../../../docs/C_ABI.md). The
  optional C bridge runs the example's C caller on Windows and Linux.
  TEZX is checked for the same data layout and results using its internal ABI.
- `args32_return` includes a hidden return address in addition to the 32
  source arguments. `aggregate_snapshot` checks argument evaluation order
  when a later argument mutates an earlier argument's source.
- `run.py` executes PE directly and ELF through QEMU. The N2 probe maps TEZX
  segments at two base addresses across the modes, validates the launch and
  checks the full return value and output bytes. It runs trusted fixtures only.
  A passing probe does not establish that the TEZZOS kernel can run the image.
- `format.py` separately checks decimal output for exact IEEE bit patterns
  and forces partial writes. The report and generated files stay under
  the supplied output path. Inspect `report.json` for the compiler digest,
  case results and failed commands.
- `limits.py` checks source locations, rejection before replacement of prior
  output, and reachability of callbacks and global initializers in a mixed
  module. Use `--legacy` with the staged ABI 1.0 images from the T0 replay.
  Their hashes must match the frozen T0 evidence. Use `--guest` with a trusted
  SDK ISO and QEMU system emulation to check actual TEZZOS launches. Omitting
  either argument skips the corresponding checks. See the
  [T2 report](../../../docs/TEZX_T2_ABI.md) for the recorded run.
