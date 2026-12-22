# T10 incremental TEZX builds

[The cache](../../../../tools/tezx_cache.py) reuses a complete reproducible
TEZX executable and its matching source map. A change to a build input
rebuilds the project. There is no function-level object reuse.

## Calling the cache

Supply an owner-controlled cache directory outside the staged input trees.
Pass `None` to request a clean build. The callable returns the raw executable
and source map as bytes. It must use the declared inputs only, with
reproducible code generation and a stable project-relative entry point.

```python
image, symbols, hit = tezx_cache.build(
    cache_dir, compile_pair, project=project_root, compiler=compiler_path,
    sdk=sdk_v1_tree, flags=("--repro", "--verify"), target="tezzos-x86_64",
    abi="1.0", cpu="x86-64", tools=(build_script, extra_import_tree))
```

The key covers the compiler and cache implementation bytes, target, ABI,
CPU policy, ordered flags, staged project, SDK and any additional tools or
external dependency roots. The trees include source, lock and binding files.
Use `tools` for inputs outside the project and SDK. Include effective
environment-dependent selections in the configuration. Move output files
outside all inputs or reserve the project's top-level `out` directory for
outputs. Never import from that output tree, `.git`, `__pycache__` or the
cache. Root location and file timestamps are absent from the key.
This supports relocating a staged project without embedding developer paths.

One atomic replacement publishes a bounded pair. The reader checks framing,
lengths, key, SHA-256, source map version, image digest and build ID. A torn
or mismatched entry causes a fresh compile. Symlinks and non-regular inputs
are refused. No failed compile is cached. The key is recomputed after a
miss to catch input changes during compilation. Avoid concurrent edits to
the input tree. Concurrent producers can publish identical pairs. Windows
may temporarily deny an open or rename during concurrent publication.
A denied rename accepts an existing winner only after verifying the key,
checksum and identical bytes. Reads and writes retry transient permission
errors for up to five delays totaling 310 ms. Persistent failures propagate.

The cache is local to the developer and assumes a trusted writer. A cache
checksum detects accidental damage. The SDK must still validate image layout,
symbols and project permissions before consumption. Package signing, admission,
grant evaluation and user consent always remain outside the cache.

## Repeat the tests

Use Python assertions, the current companion TEZZ-OS SDK sources and
a freshly built TEZX compiler. Choose new output directories. Supply
`--reference-tezzc` for an interleaved compiler comparison. Use a compiler
that should produce the same image and symbols for all three projects.

```powershell
python -B TEZZ/tests/developer_t10/cache/check.py --tezzc build/t10/release/TEZZC/tezzc.exe --reference-tezzc build/t9/compiler/TEZZC/tezzc.exe --out build/t10/cache-replay --trials 21
```

```sh
python3 -B TEZZ/tests/developer_t10/cache/check.py --tezzc "$CC_TEZZ" --out "$PWD/build/t10/cache-linux-replay" --trials 21
```

Use a Linux-native working directory in WSL for meaningful Linux file I/O.
The [runner](check.py) compares each hit and miss with a clean compile and
checks a relocated project with no local outputs. Its 26 cases include
same-size edits with restored modification times, a nested imported module,
a dependency lock, the SDK, a build tool, compiler, flags and SIMD policy.
Unsupported CPU, ABI and target changes must reach a refusing producer.
The harness also checks an invalid source, a mismatched debug map, changing
inputs, corrupted records, concurrent publishers, forced sharing violations
and 64 overlapping writes with immediate readback.

## Interpreting the report

Each project uses the protected Calculator, Reminder or Text Find sources
and the private SDK bindings. Every trial runs the [driver](measure.py)
in a new Python process. The order of clean and incremental runs alternates.
Clean bypasses storage. Cold starts with an empty build cache. Warm reuses
the same trial's newly written entry. The filesystem page cache stays intact.

The timer surrounds the API call, including compiler process creation on a
miss. Project setup, Python startup, SDK inspection and package signing are
outside that interval. `report.json` contains per-trial nanoseconds, median,
nearest-rank p95 and p99, maximum, executable and source-map digests, sizes,
mapped span and peak memory. Component medians need not sum to the total.
Windows reports process peak working set. Linux reports maximum RSS through
`getrusage`. Driver and compiler maxima are separate, with no compiler on a
warm hit. A short sample does not establish a tail-latency guarantee.

## Release compiler checks on 21 December 2026

An overlapping Windows publication exposed a transient sharing denial.
After adding verified winner handling and bounded retries, the same workload
and all 26 cases passed on Windows x64 (`72c86dcd0f0f`) and Linux ARM64
(`9425b1bcd787`). The cache implementation digest starts with
`d0c5b75b6ad5`. Another Windows stress check ran four parallel publishers
with immediate reads per destination for 128 destinations. All 512
publications and reads completed.

The final five-trial measurements below are in milliseconds. All images
and source maps matched the digests from the earlier compiler pair. Peak
cold driver and compiler readings are in MiB.

| Host and project | Clean T10 | Cache miss | Hit | Cold driver / compiler |
| --- | ---: | ---: | ---: | ---: |
| Windows Calculator | 66.614 | 99.807 | 23.088 | 35.38 / 24.54 |
| Windows Reminder | 42.841 | 83.555 | 22.348 | 35.01 / 24.29 |
| Windows Text Find | 49.637 | 79.427 | 21.475 | 35.31 / 24.52 |
| Linux Calculator | 12.405 | 18.887 | 3.401 | 38.88 / 20.66 |
| Linux Reminder | 8.489 | 15.392 | 3.240 | 38.88 / 20.66 |
| Linux Text Find | 12.921 | 19.428 | 3.883 | 38.88 / 20.66 |

In the short Windows run the clean Calculator and Text Find medians
increased 10.98% and 5.34% over T9. A follow-up held the Python driver
open, used `build(None, ...)` with `measure.compile_pair` and alternated the
compiler order for 31 clean pairs per project. All 186 new compiler runs
matched the expected executable and map digests. The larger increases did
not recur. The T9 and T10 medians were 57.348 and 56.650 ms for Calculator,
34.850 and 34.772 ms for Reminder, and 44.855 and 45.701 ms for Text Find.

Reports are under `build/t10/cache-fixed-final`,
`build/t10/cache-linux-fixed-final` and `build/t10/cache-release-paired`.

## 21 December 2026 baseline before the Windows contention fix

All 21 invalidation and integrity cases and the relocation test passed on
both hosts. Executables and source maps matched byte for byte across the
Windows x64 compilers (T9 `c28e19d84753`, T10 `6fb600a6b58e`) and Linux
ARM64 T10 (`fe5e897b229b`). Windows ran on an ARM64 machine. Ubuntu in WSL
used a Linux-native working tree. The host configurations differ. Compare
the modes within each host.

Each value below is a median in milliseconds over 21 trials per mode.
Peak memory is the largest cold driver and child reading in MiB.

| Host and project | Clean T9 | Clean T10 | Cache miss | Hit | Cold driver / compiler |
| --- | ---: | ---: | ---: | ---: | ---: |
| Windows Calculator | 49.020 | 48.210 | 77.395 | 36.990 | 35.41 / 24.22 |
| Windows Reminder | 35.705 | 37.622 | 65.798 | 19.026 | 35.25 / 24.09 |
| Windows Text Find | 41.230 | 42.429 | 71.937 | 20.339 | 35.36 / 24.44 |
| Linux Calculator | — | 9.180 | 16.541 | 3.696 | 29.75 / 20.66 |
| Linux Reminder | — | 7.027 | 14.193 | 3.421 | 29.88 / 20.66 |
| Linux Text Find | — | 9.174 | 16.611 | 3.725 | 30.00 / 20.66 |

| Project | Executable bytes | Source map bytes | Mapped bytes |
| --- | ---: | ---: | ---: |
| Calculator | 77,880 | 45,778 | 81,920 |
| Reminder | 8,279 | 2,495 | 16,384 |
| Text Find | 82,423 | 42,122 | 90,112 |

**Costs.** On misses, input hashing and the final recheck plus publication
together took roughly 28–30 ms on Windows and 7–8 ms on Linux. This made
empty-cache builds slower. Use uncached mode for builds that will never
repeat. A hit skipped the compiler and reduced median elapsed time by
23–52% on Windows and 51–60% on Linux. These measurements exclude project
staging, launcher checks, packaging, installation and guest execution.

**Investigated change.** Windows Reminder's clean T10 median was 5.37%
above T9. Both compilers slowed after the ninth trial. The median of
the 21 paired percentage differences was +0.89%. A fresh 41-pair run
alternated compiler order on a copy of the same Reminder inputs, calling
`check.sample` with cache disabled and checking both digests on every run.
The medians were 36.599 ms for T9 and 35.815 ms for T10 (−2.14%).
The original increase did not recur. Keep the original and repeat data
together for the next performance review.

Local reports are `build/t10/cache-final/report.json`,
`build/t10/cache-linux-final/report.json` and
`build/t10/cache-recheck/report.json`. The Linux report was copied back
from the WSL working tree.
