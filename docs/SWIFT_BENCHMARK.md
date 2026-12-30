# L0–L4 · Matched Swift and TezzNative kernels

## r15 matched repeat

The [audit input](../benchmarks/swift_parity/arm64_wsl_r15.json) came from a clean ARM64 Linux compiler build on WSL2 Ubuntu 26.04, Swift 6.4.4 and logical CPU 4. The same six inputs ran across three compiler variants, three builds per variant and 24 timed launches per variant. All 432 launches matched the expected outputs. The 27 lowering and allocation checks also passed. Wall time includes process launch, output and exit.

| Workload | TezzNative median ms | Swift median ms | Shared IR disabled ms | TezzNative faster than Swift |
|---|---:|---:|---:|---:|
| Arithmetic | 5.096 | 7.403 | 5.136 | 24/24 |
| Allocation | 0.630 | 2.780 | 0.574 | 24/24 |
| Copies | 3.848 | 5.455 | 3.826 | 24/24 |
| Callbacks | 3.445 | 5.583 | 5.716 | 24/24 |
| Virtual-list arithmetic | 3.250 | 3.012 | 2.612 | 9/24 |
| Sustained reuse | 1.940 | 5.582 | 1.970 | 24/24 |

The [callback changes](CALLBACKS_R15.md) eliminate the indirect call in the scalar loop. Layout still ran faster with shared optimizations disabled. Profile the generated ARM64 row loop before changing defaults. The comparison does not measure OS startup, painting, battery life or memory safety.

The [Intel Windows pair](../benchmarks/swift_parity/intel_windows_r15.json) alternated the two complete SDKs for 24 measured pairs after warmup. Median time on the Core i5-12400F changed from 12.885 to 9.152 ms for callbacks and from 18.972 to 15.379 ms for layout. Arithmetic changed from 11.167 to 11.014 ms. These are r14 versus r15 timings on x64, with both runtime and compiler changing together.

## r14 matched repeat

The [r14 raw results](../benchmarks/swift_parity/arm64_wsl_r14.json) cover six workloads, three variants, three builds per variant and 24 timed launches per variant on WSL2 Ubuntu 26.04 ARM64 pinned to logical CPU 4. Swift 6.4.4 used optimization. Scalar here means the shared IR optimizations were disabled, while backend lowering was still active. All 432 timed results passed the independent checksums and report audit. The allocator and lowering preflight passed 27 cases.

| Workload | TezzNative median ms | Swift median ms | TezzNative scalar median ms | TezzNative faster than Swift |
|---|---:|---:|---:|---:|
| Arithmetic | 5.221 | 7.537 | 5.138 | 24/24 |
| Allocation | 0.502 | 2.183 | 0.525 | 24/24 |
| Copies | 3.674 | 4.597 | 3.615 | 23/24 |
| Callbacks | 5.230 | 5.079 | 5.297 | 6/24 |
| Virtual-list arithmetic | 3.461 | 2.642 | 2.856 | 3/24 |
| Sustained reuse | 1.838 | 4.820 | 1.862 | 24/24 |

Investigate optimized row arithmetic before enabling more loop transformations. The scalar median was lower on this workload. Profile closure calls separately. Process startup and library loading are included, and the allocators have different contracts. This comparison excludes painting, the TEZX scheduler, macOS and physical Dell behavior.

## r11 ARM64 backend comparison

The [r11 measurements](../benchmarks/swift_parity/arm64_wsl_r11.json) cover six unchanged workloads on 30 December 2026. Each round ran the new backend, the previous compiler, Swift 6.4.4 with optimization and the new backend with shared IR passes disabled. The previous compiler and all six of its executable hashes match the r10 report. This isolates the backend changes from the concurrent language and GUI work. The measurements include process startup, output and exit on Ubuntu 26.04 in WSL2, pinned to Linux CPU 4.

| Workload | r10 ms | r11 ms | Lower median vs r10 | r11 faster than r10 | Swift ms | r11 faster than Swift |
|---|---:|---:|---:|---:|---:|---:|
| Arithmetic | 13.577 | 5.064 | 62.7% | 24/24 | 7.174 | 22/24 |
| Allocation | 0.842 | 0.540 | 35.8% | 23/24 | 2.417 | 24/24 |
| Copies | 7.517 | 3.680 | 51.0% | 24/24 | 4.731 | 24/24 |
| Callbacks | 8.796 | 5.424 | 38.3% | 24/24 | 5.965 | 22/24 |
| Virtual list | 5.870 | 3.596 | 38.7% | 24/24 | 3.688 | 11/24 |
| Sustained reuse | 2.246 | 2.107 | 6.2% | 18/24 | 6.000 | 23/24 |

Times are medians of 24 launches per variant. All 576 measured outputs matched. The virtual list improved consistently over r10, but its median paired time ratio to Swift was 1.008. The Swift comparison is inconclusive there. Disabling the shared IR passes also gave a faster virtual list median of 3.037 ms, which warrants further profiling. The test exercises row calculations without painting a window. These timings do not establish TEZX, Intel, macOS or whole-application performance.

The ARM64 backend can now keep a scalar local in its address register after proving that every access is direct, eight bytes wide and initialized. A call or an alias that exposes the address keeps the local in memory. Register-only leaf functions skip stack setup. Other improvements include shifted adds for constant products, direct field addressing and exact-width built-in copies of one through six words. Both shared IR settings use these backend changes. Production default compilation also has independent target-local IR simplification.

The [workload checks](../benchmarks/swift_parity/heap_check.py) passed all 27 combinations across default, shared passes off and shared passes on. The [new lowering test](../benchmarks/swift_parity/arm64_lowering.tn) checks 512 constant-size copies per mode, including guard bytes, unaligned addresses, return pointers and fallback widths. It also exercises address-taking, the ninth argument on the stack and a 40-bit shift. The ARM64 backend SHA-256 was `60bcb78106b3270bae58f132f39e5b09f7b0e1befba4c69b0f14e46ed6f2257b`.

Recompute the saved results with `python3 -B benchmarks/swift_parity/audit.py benchmarks/swift_parity/arm64_wsl_r11.json --sustained`. To reproduce on a compatible host, use the same Swift installation and set the compiler paths before running the following commands.

```sh
python3 -B benchmarks/swift_parity/heap_check.py --tezzc "$TEZZC_NEW"
python3 -B benchmarks/swift_parity/run.py --tezzc "$TEZZC_NEW" \
  --previous "$TEZZC_R10" --swiftc "$(command -v swiftc)" --linker lld \
  --baseline --sustained --cpu 4 --trials 24 --builds 3 --out "$OUT"
```

## Final r10 source comparison

The [r10 ARM64 run](../benchmarks/swift_parity/arm64_wsl_r10.json) repeated the complete six-workload matrix after the final borrow and concurrency edits. A fresh Linux ARM64 Release build from the r10 sources passed the 24 allocator controls before timing. The Windows x64 SDK and this Linux ARM64 build target different hosts. This comparison measures Linux process time including loading and teardown. It cannot predict the speed of TEZX applications or isolate the allocator from startup costs.

| Workload | TEZZC optimized median ms | Swift 6.4.4 -O median ms | TEZZC IR off median ms | Pairs with lower optimized TEZZC time |
|---|---:|---:|---:|---:|
| Arithmetic | 14.027 | 7.886 | 13.869 | 0/24 |
| Allocation | 0.800 | 2.131 | 0.802 | 24/24 |
| Copies | 7.827 | 5.634 | 8.013 | 0/24 |
| Callbacks | 8.529 | 4.968 | 12.276 | 1/24 |
| Virtual list | 5.612 | 2.493 | 5.835 | 0/24 |
| Sustained reuse | 1.913 | 4.649 | 2.067 | 24/24 |

All 432 timed launches matched their expected outputs. Both runs used CPU 4 in the same Ubuntu WSL2 environment, the same Swift installation and the same workload sources. Both showed the same ordering by median on every workload. Use `python -B benchmarks/swift_parity/audit.py benchmarks/swift_parity/arm64_wsl_r10.json --sustained` to check the final report against the six source pairs.

## Earlier r10 snapshot with the reclaiming allocator

The [new paired report](../benchmarks/swift_parity/arm64_wsl_reclaim.json) covers six workloads on 30 December 2026. Swift led on arithmetic, copies, callbacks and virtual layout. TezzNative led on the two allocation workloads. Each lower time held in all 24 same-round pairs for that workload. Each measured launch includes process startup and exit.

| Workload | TEZZC optimized median ms | Swift -O median ms | TEZZC IR off median ms | TEZZC p95 ms | Swift p95 ms |
|---|---:|---:|---:|---:|---:|
| Arithmetic | 13.380 | 6.630 | 13.376 | 13.742 | 7.399 |
| Allocation | 0.812 | 2.072 | 0.814 | 1.067 | 2.851 |
| Copies | 7.454 | 4.524 | 7.404 | 7.994 | 5.158 |
| Callbacks | 8.488 | 5.089 | 12.222 | 9.068 | 5.699 |
| Virtual list | 5.670 | 2.593 | 5.910 | 6.355 | 4.104 |
| Sustained reuse | 2.037 | 4.942 | 2.118 | 2.636 | 5.947 |

All 432 measured launches, 18 first launches and 54 separate memory probes produced their expected checksums. The six workloads each had three builds per configuration. Median optimized build time ranged from 396 to 450 ms with TEZZC and from 211 to 316 ms with Swift. The separate [allocator check](../benchmarks/swift_parity/heap_check.py) passed 24 checks. The sustained workload issued 65,792 variable-sized requests totaling 115,209,316 bytes plus two scratch arrays. This demonstrates repeated release and reuse inside the 1 MiB arena.

The host was a Qualcomm Snapdragon X Elite X1E78100 running Ubuntu 26.04 LTS in WSL2. The runner pinned compilers and applications to Linux logical CPU 4 of 12. Windows still controls physical scheduling. The Swift compiler and frontend hashes match the historical report, as do both languages' sources for all five existing workloads. The historical run lacked the same affinity setting, so differences between runs cannot be attributed to the allocator alone.

The [official Swift archive](https://download.swift.org/swift-6.4.4-release/ubuntu2604-aarch64/swift-6.4.4-RELEASE/swift-6.4.4-RELEASE-ubuntu26.04-aarch64.tar.gz) passed the [Swift 6.x signature check](https://www.swift.org/install/linux/tarball/). TEZZC used an isolated source snapshot with GCC 15.2 and CMake 4.2.3 Release flags. The ARM64 backend source SHA-256 was `f9bf768df98a88c42f6ad3df4f526ce67353afcdc84fb76360965a4b84c72589`. Compiler, driver and program hashes are in the report. Later concurrent front-end changes need separate validation.

The new [audit command](../benchmarks/swift_parity/audit.py) checks the current driver and workload sources against the report, recomputes the independent answers, validates sample counts and compares summary statistics and paired results to the raw measurements. It does not rerun the binaries. To check the recorded matrix, run `python3 -B benchmarks/swift_parity/audit.py benchmarks/swift_parity/arm64_wsl_reclaim.json --sustained` with Python 3.11 or later.

For further work, prioritize virtual list layout and arithmetic. The median TezzNative launch took roughly twice as long as Swift for both. Retain the callback optimization, which cut the TezzNative median by 31% compared with shared IR passes disabled. Measure longer in-process runs before comparing allocator throughput.

## Historical ARM64 baseline before allocator reclamation

The [complete report](../benchmarks/swift_parity/arm64_wsl.json) records a local Ubuntu 26.04 WSL2 run on 30 December 2026. Both compilers and all executables ran as Linux AArch64 binaries. The Swift 6.4.4 Ubuntu ARM64 archive passed the [Swift 6.x release signature check](https://www.swift.org/install/linux/tarball/). TEZZC 1.0.0 was built from a private copy of the development sources. The baseline compiler was copied before rebuilding with the changed ARM64 backend. Both use the same snapshot of the compiler front end, independent of subsequent language edits.

All five checksums matched in four configurations over 480 measured launches, plus 20 first launches and 60 separate RSS probes. The table gives median process time in milliseconds across 24 measured launches per cell. The last column is the 95th percentile for the optimized new backend.

| Workload | Previous TEZZC | Updated TEZZC | Updated with shared IR passes off | Swift -O | Updated p95 |
|---|---:|---:|---:|---:|---:|
| Arithmetic | 13.544 | 13.609 | 13.561 | 7.327 | 13.825 |
| Allocation | 1.101 | 1.095 | 1.056 | 2.805 | 1.335 |
| Copies | 12.592 | 7.817 | 7.752 | 5.503 | 8.074 |
| Callbacks | 8.811 | 8.769 | 12.543 | 5.829 | 9.229 |
| Virtual list | 13.915 | 5.962 | 6.242 | 3.603 | 6.314 |

Replacing bytewise copies with bounded 32-byte and 8-byte blocks reduced median time by 37.9% in the copy workload and 57.2% in list layout. Both improved in every paired trial. Arithmetic and callback differences were below 1%. The optimization increased the executable segment by 96 bytes in all five cases. File length stayed at 1,129,008 bytes because of segment alignment. The [copy regression](../benchmarks/swift_parity/memcpy_bounds.tn) checked 6,784 cases per TEZZC configuration, covering all eight source and destination alignment residues, sizes 0 through 96 and neighbors of 128, 256 and 4096. It checks the returned pointer, source contents and destination sentinels. Sentinels detect accidental writes. They do not detect excess reads in mapped memory.

Swift remains faster on four workloads. Next investigate register pressure on dependent arithmetic and callbacks, avoid repeated aggregate copies in virtual layout and measure a runtime-backed allocator before drawing memory-management conclusions. The optimized TEZZC build medians were 394–498 ms versus 219–247 ms for Swift with a reused module cache. Build times include validation in TEZZC. These timings describe these compiler configurations and this host.

## Reproduce the comparison

Use the same 64-bit Linux machine for both compilers and all execution. The [driver](../benchmarks/swift_parity/run.py) accepts native x86-64 and ARM64 ELF compilers. Use Python 3.11 or newer and an empty output location on a filesystem that permits execution. The driver refuses a missing compiler, an unexpected ISA, an unmatched checksum or a changed executable.

The command below assumes a TezzNative checkout, CMake, C build dependencies and a local Swift toolchain. Follow the [Swift project’s Linux archive and signature instructions](https://www.swift.org/install/linux/tarball/). Keep the `swiftc` symlink name when selecting the compiler. To keep the TEZZC checkout unchanged, build from a private source copy. Output and build directories must be new.

~~~sh
work=$(mktemp -d)
mkdir "$work/compiler"
mkdir "$work/TEZZ"
cp -R TEZZ/lib "$work/TEZZ/"
cp -R TEZZC/CMakeLists.txt TEZZC/include TEZZC/src TEZZC/runtime TEZZC/lib TEZZC/third_party TEZZC/tests "$work/compiler/"
cmake -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release -S "$work/compiler" -B "$work/build"
cmake --build "$work/build" --target tezzc -j4
TEZZ_SDK_ROOT="$work" TEZZ_SDK_DIR="$work" python3 -B benchmarks/swift_parity/heap_check.py --tezzc "$work/compiler/tezzc"
TEZZ_SDK_ROOT="$work" TEZZ_SDK_DIR="$work" python3 -B benchmarks/swift_parity/run.py \
  --tezzc "$work/compiler/tezzc" --swiftc "$(command -v swiftc)" \
  --linker lld --baseline --sustained --cpu 4 --trials 24 --builds 3 --out "$work/samples"
python3 -B benchmarks/swift_parity/audit.py "$work/samples/report.json" --sustained
~~~

Choose an available CPU on other machines. Omit the ARM64-specific heap check on x86-64. To repeat the historical four-way run, omit `--cpu 4` and `--sustained` and add `--previous /path/to/earlier/tezzc` using a compiler built from the same inputs with only the previous `TEZZC/src/ir_codegen_arm64.c` substituted. The earlier allocator cannot run the sustained workload. Add `--only copies` for the copy benchmark alone. The copy regression runs automatically on either path. With only TEZZC present, check the native path directly on ARM64 Linux.

~~~sh
export TEZZ_SDK_ROOT="$work" TEZZ_SDK_DIR="$work"
for sample in memcpy_bounds copies; do
  "$work/compiler/tezzc" buildexe "benchmarks/swift_parity/$sample.tn" "$work/$sample" --target linux-arm64 --verify --repro --ir-opt=all
  "$work/$sample"
done
~~~

The expected output is 6784 followed by 856040318.

Both languages use signed 64-bit integers. The recurrences explicitly bound intermediate values. Swift uses wrapping arithmetic where appropriate. The same independent Python checksum is required for the first launch and every recorded run.

| Workload | Work per process |
|---|---|
| [Arithmetic](../benchmarks/swift_parity/arithmetic.tn) | 4,000,000 dependent multiply, XOR and mask steps |
| [Allocation](../benchmarks/swift_parity/allocation.tn) | Allocate 4,096 blocks of 128 bytes, fill all words, traverse backwards and call free on each |
| [Sustained reuse](../benchmarks/swift_parity/reuse.tn) | Allocate 257 blocks of 2–3,501 bytes per batch, write both endpoints, read and release in permuted order, repeat for 256 batches. Checksum 60592680. |
| [Copies](../benchmarks/swift_parity/copies.tn) | Update one source word, copy 4 KiB and fold every destination word, repeated 4,096 times |
| [Callbacks](../benchmarks/swift_parity/callbacks.tn) | Bind 8,192 different biases and fold 256 calls per bias |
| [Virtual list](../benchmarks/gui/row_layout/layout.tn) | 20,000 scroll positions and 32 visible rows per position from one million logical rows |

The matched Swift programs sit beside each TezzNative program. The times include process launch, runtime loading, one checksum write and process exit. They exclude compilation, GUI rendering, physical display and I/O other than output. The first launch is reported separately. No filesystem cache is flushed. Execution order rotates each trial, and build order reverses each round. Repeated builds share a local Swift module cache, while the TEZZC build cache is disabled. Intermediate IR optimizations can be disabled in TEZZC, but this does not disable backend transformations.

Each run saves full release flags, version strings, tool and program hashes, executable sizes, wall time, user and system time, and peak RSS from Linux wait4. The latter includes Python launcher overhead. Use the three separate GNU time measurements in `app_peak_kib` for application comparisons. The harness requires GNU time at /usr/bin/time. Executable segment size sums on-disk executable PT_LOAD segments. Static data, executable headers and dynamically loaded code differ between the platforms. File length cannot establish code density. Percentiles are nearest-rank and the 99th percentile is the maximum in a 24-run sample.

## Interpretation limits

The historical Linux ARM64 standalone backend used a 1 MiB bump heap and ignored individual frees without a runtime allocator import. The [reclaiming allocator](ARM64_ARENA.md) remains a bounded, single-threaded arena. The sustained workload reuses freed memory after every batch. It leaves the arena nearly empty between batches and cannot establish resilience to long-lived fragmentation or concurrent allocation. Swift uses its own dynamically linked runtime. Application launch and loader costs can dominate short allocation trials.

The comparison concerns hosted Linux programs. TEZX, the TEZZOS kernel, Apple’s UI frameworks and the Dell hardware need their own checks. A microbenchmark cannot establish OS speed or language safety.
