# Linux ARM64 standalone allocation

The [Linux ARM64 backend](../TEZZC/src/ir_codegen_arm64.c) now reuses released blocks inside its 1 MiB static arena. The earlier [Swift benchmark](SWIFT_BENCHMARK.md) measured the previous bump allocator. Its allocation numbers apply only to that revision.

## Contract

- Each allocation has a 16-byte header containing a link and its total span. A live block links to itself. Free blocks form an address-ordered list. The list head sits beyond the arena.
- Requests must be positive and at most 1,048,560 bytes. The generated code checks this before rounding. A successful result is 16-byte aligned. An invalid size or an exhausted or fragmented arena returns null without changing other blocks.
- Allocation takes the first suitable block. A split leaves at least 32 bytes for a header and one aligned payload. Freeing joins adjacent free ranges on both sides. Both operations can visit all free ranges. Freed bytes can contain previous data.
- The caller must pass a live allocation from the same allocator or null to `free`. Range, alignment and header checks cannot prove provenance after an address has been reused.
- This is the single-threaded standalone path. Images importing native runtime services continue to use the runtime's paired allocator. The arena does not grow, return pages to Linux, or provide shared concurrent allocation. Windows and TEZX use separate backends.

## Verification

Use the isolated Linux compiler build from the [comparison guide](SWIFT_BENCHMARK.md#reproduce-the-comparison) with the current source tree. On ARM64 Linux, run the following from the repository root.

~~~sh
TEZZ_SDK_ROOT="$work" TEZZ_SDK_DIR="$work" python3 -B benchmarks/swift_parity/heap_check.py --tezzc "$work/compiler/tezzc"
~~~

The [runner](../benchmarks/swift_parity/heap_check.py) checks static and dynamic ELF routing and compares output against exact answers. The [arena workload](../benchmarks/swift_parity/heap_reuse.tn) includes a full-size allocation, invalid sizes, alignment, splitting, two-sided merging, tiny tail handling, neighbor preservation, 65,792 mixed-size allocations and 256 complete arena recoveries. The [file workload](../benchmarks/swift_parity/heap_files.tn) normally exercises a 2 MiB allocation through the imported runtime and 4,096 file open/close pairs.

On 30 December 2026 all 24 checks passed in WSL2 on ARM64. The matrix covered the two heap workloads, all five checksum kernels and 6,784 copy-boundary cases in default, disabled IR optimization and full IR optimization modes.

A second isolated, test-only build omitted the `fopen` and `fclose` import entries in its temporary copy of `native_imports.c` to exercise the built-in file stubs. With `--static-files`, the same 24 checks passed. Under a 64-descriptor limit the program rejected 128 opens while the arena was full, then successfully opened and closed the device 4,096 times and reclaimed the full arena. The normal compiler retains both imports.
