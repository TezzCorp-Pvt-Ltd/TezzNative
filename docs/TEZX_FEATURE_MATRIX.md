# T0 — TezzNative language and codegen feature audit

**21 December 2026 · Audit verified · Build 100 remains on HOLD**

[Full matrix (CSV)](TEZX_FEATURE_MATRIX.csv) · [Implementation plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md) · [Reproduce](#reproduce) · [T1 handoff](#t1-handoff)

**The first portability problem occurs before optimization.** Both hosted x64 targets ran all 22 valid language probes. TEZX ran 10. For 11 of the other 12, the compiler rejects a declaration before it builds target IR. The remaining program uses floating point inside an integer-returning function and reaches the emitter. Even a perfect optimizer could not make those 12 programs run through the current path.

The fresh compiler and the private SDK agreed on the TEZX images and rejections in two independent passes. The failures below are part of the starting baseline. No compiler, runtime, SDK, OS, deployment or default optimization setting changed. The audit cannot date the original failures or attribute the Dell's latency to a compiler pass.

## Reading the matrix

Each of the **262 rows** includes an ID, feature, family, case kind, profile, target, stage, runtime, test, expected and actual outcome, diagnostic, evidence path, priority, follow-up phase and status. Paths start at the TezzNative repository root. All **25 families** have positive, boundary and negative cases. Filter by `status=Missing` and `priority=P0` to start triage. Filter by `target` and `stage` before comparing results.

| Status | Rows | Interpretation |
| --- | ---: | --- |
| Verified | 140 | Evidence supports the stated operation in the stated environment. An emission test covers emission only. |
| Missing | 40 | 12 portable language cases, 16 emitter cases, 5 existing library examples and 7 SDK capabilities. Some share a cause. |
| Restricted by design | 65 | A deliberate rejection or access boundary behaved as required. Keep its test. |
| Partial | 7 | Four freestanding targets reached C output, one checkout tool is stale, one parser example has a disputed expected result and one archived launch measurement misses the goal. |
| Unverified | 10 | Six Mach-O executions, one Linux RISC-V suite, live app HTTPS, service retry limits and automatic app rollback lack a qualifying run. |

Counts include overlapping tests and different execution environments. They cannot support a language completeness percentage. `expected` describes the intended feature. The [probe catalog](../TEZZ/tests/tezx_audit/cases/cases.json) also pins today's rejection text so a change in either direction requires review.

## Three priority reproductions

All three returned **42** without output on Windows x64 and Linux x64 in both passes. Each failed before TEZX execution, with the same diagnostic on the fresh and staged compilers.

| Reproduction | First stop in TEZX | What the controls establish |
| --- | --- | --- |
| [Float load, call and return](../TEZZ/tests/tezx_audit/cases/float_call.tn) loads `21.0` from an array, calls `twice(f64)` and converts the result to `int` | `TEZX parameters must be integer, bool or pointer values` at the parameter of `twice` | [Integer equivalent](../TEZZ/tests/tezx_audit/cases/int_call.tn) runs. [Return only](../TEZZ/tests/tezx_audit/cases/float_return.tn) fails the result check. [Local float](../TEZZ/tests/tezx_audit/cases/float_local.tn) reaches the emitter and reports `unsupported function signature or host import`. Direct IR tests independently reject a floating load and the arithmetic. |
| [Owned typed result](../TEZZ/tests/tezx_audit/cases/result_owned.tn) moves a scoped token through `?` on success and error. Dropping digits 4 then 2 produces 42 | `TEZX results must be integer, bool, pointer or void` at `acquire` returning `Result<Token,Token>` | A [scalar-payload Result](../TEZZ/tests/tezx_audit/cases/result_scalar.tn) also fails across a call. A [local Result](../TEZZ/tests/tezx_audit/cases/result_local.tn) runs. The forbidden [implicit copy](../TEZZ/tests/tezx_audit/cases/owned_copy.tn) stays rejected. TEZX cleanup across the blocked call remains untested. |
| [Portable import](../TEZZ/tests/tezx_audit/cases/import_unused.tn) calls only `answer()` in a [module with an unused host declaration](../TEZZ/tests/tezx_audit/cases/support/lib/with_host.tn) | `TEZX does not support external function imports` at `with_host.tn:1` | The [plain import](../TEZZ/tests/tezx_audit/cases/import_plain.tn) runs. N2 deliberately rejects unused externs today. Portable module reuse is a proposed extension. Reachable arbitrary host calls must still fail. |

[`check_tezx_abi`](../TEZZC/src/main.c#L694) walks every loaded module and function, including unused declarations. [The call at line 813](../TEZZC/src/main.c#L813) precedes `ir_build_tezx_graph`. A signature rejection therefore tells us nothing about the correctness of later cleanup or machine instructions. [The x64 emitter](../TEZZC/src/ir_x64_tezx.c#L783) has additional restrictions. Changing only the front-end check would leave those failures in place.

### Other language boundaries

| Working in the raw guest | Reproduced gap | Next phase |
| --- | --- | --- |
| Local generic use, borrowed trait dispatch | Constrained generic function and projected associated result encounter the declaration check | T2 |
| Class methods, virtual dispatch and a local closure | A factory returning a closure fails the result check | T2 |
| Local padded record | Passing the padded record by value fails the parameter check | T2 |
| Synchronous work | Both an unused async declaration and a typed spawn/await program fail the synchronous-function requirement | T4 |

## Coverage and environment

All fresh probe passes used separate output and cache directories. The 136 target and source pairs per pass comprise four full sets of 30 and four subsets of four. Each subset covers an integer call, a float call, an owned result and an invalid numeric expression. The staged build repeats the TEZX portion. [Paired results](../TEZZ/tests/tezx_audit/evidence.json) are keyed by `target/case` under `samples`.

| Target | How it was checked | Result per pass |
| --- | --- | --- |
| Windows x64 PE | Windows x64 translation on ARM64 | 22 ran, 8 required rejections |
| Linux x64 ELF | WSL2 and QEMU user mode with the x64 sysroot | 22 ran, 8 required rejections |
| Windows ARM64 PE | Native on the audit host | 22 ran, 8 required rejections |
| TEZX x86-64 | Inspector, Linux launch harness at a different base per pass, then the N6 raw console CD in QEMU | 10 ran with exit 42 and empty output, 12 gaps, 8 required rejections |
| Linux ARM64 ELF and Windows x86 PE | WSL2 AArch64 and Windows x86 translation respectively | Each ran 3 and rejected 1 |
| macOS x64 and arm64 Mach-O | Header, CPU type, executable kind and repeatable hashes. ARM64 used library-mode source placement | Each emitted 3 and rejected 1. No macOS runner |
| Hosted C | GCC on Linux ARM64 and x64, with QEMU for x64 | Both returned 42. Linux RISC-V lacks `riscv64-linux-gnu-gcc` here |
| Freestanding | `arduino-uno`, `raspi3b`, `pc-x86_64` and `riscv64-virt` | Stable UART C output and expected flag rejections. AVR float rejected. No board link or boot |
| Installed desktop and physical Dell | Prior N10 evidence and SDK inspection only | No new desktop install, hardware session or physical performance claim |

The raw guest uses the SDK's N6 Build 97 console image, QEMU TCG, q35, one virtual CPU, 512 MiB and no network. The N10 SDK validation separately checks the private Build 100 candidate. These environments serve different purposes.

**Runtime qualifications.** The Windows x64 task case needed an x64 compiler and DLL. The ARM64 compiler could not inspect that DLL through its loader check. Linux x64 used a [focused build of the project's task and allocator runtime](../TEZZ/tests/tezx_audit/runtimes.md). The full headless build encountered undeclared `text_timing_depth` and `text_timing_us` in `host_gui_backend.c`. The task result covers only that runtime subset. An alternate Windows Clang/Ninja compiler exited with `0xC0000139` on `--version`. The successful fresh Windows runs used MSVC. Preserve these toolchain issues for T10.

## Independent checks

| Evidence | Findings |
| --- | --- |
| [Front-end transcripts](../TEZZ/tests/tezx_audit/conformance.txt) | Windows and Linux ARM64 each passed 39/39 twice with identical transcripts. Each run checked 21 valid programs and 18 expected diagnostics. `tezzc check` does not execute code. |
| [Direct opcodes](../TEZZ/tests/tezx_audit/opcodes.c) and [results](../TEZZ/tests/tezx_audit/evidence.json) | All 32 declared IR opcodes tested in scalar and combined modes. 17 emitted text. `I_FCONST`, `I_FBIN`, `I_FCMP` and 12 conversions were rejected. A separate `f64` load failed although the integer load emitted. These are emission tests. |
| [Lowering, N3 and readers](../TEZZ/tests/tezx_audit/suites.json) | 13 IR fixtures in two modes, including 11 invalid cases, plus 13 emission checks. N3 matched all 9 programs in 9 configurations on each pass. Six bad flag sets preserved the prior output. Three unsupported programs kept the same diagnostics. The compiler, SDK and hosted kernel reader agreed on 26 images, 3 accepted and 23 rejected. |
| [N2 image and ABI tests](../TEZZ-OS/scratch/test_tezx_n2.py) | The embedded `n2` report covers 59 inspector cases, 20 build rejections, 16 programs at two bases and register preservation checks. Boundaries include 32 vs 33 arguments and an 8 MiB file vs one byte over. Both reports had the same hash. |
| [SDK and application inventory](../TEZZ/tests/tezx_audit/inventory.csv) | N7 service and N8 GUI host dispatcher checks passed twice. The 60 inventory rows distinguish fresh tests, API inspection, earlier reports and untested providers. Rechecking a report's hash confirms its identity only. |
| [N10 SDK reference](../TEZZ-OS/docs/tezx/n10-sdk.json) | Both reruns reproduced the reference byte for byte. The 63-file SDK manifest, rebuilt images, signed Calculator, Reminder and Text Find packages and original Build 100 update stayed pinned. No repackaging or signing. |

### Existing programs beyond the small probes

The [corpus report](../TEZZ/tests/tezx_audit/corpus.json) covers 78 existing top-level conformance programs. Each compiler built each input twice. Both agreed on all 20 images and all 58 rejections. The guest ran each accepted program twice and matched its recorded bytes and exit code.

| Group | Emitted / attempted |
| --- | ---: |
| Core valid | 7 / 7 |
| Parser valid | 2 / 3 |
| Type check valid | 6 / 7 |
| Standard library | 0 / 4 |
| ABI | 0 / 3 |
| Native | 5 / 52 |
| Python bridge | 0 / 2 |

The first blockers were 23 external declarations, 22 result signatures, 6 parameter signatures and 7 unresolved helpers. Some examples explicitly depend on a host. The [emitter's call resolution](../TEZZC/src/ir_x64_tezx.c#L665) reported `len` four times, `strcmp` twice and `free` once. The standard-module example reaches a float signature in `std.tn`. File I/O encounters a `PipePair` result in `io.tn`. Later failures can remain hidden behind the first one.

**One fixture needs review.** Nineteen images exited 0. [`nested_blocks.tn`](../TEZZ/tests/conformance/parser/valid/nested_blocks.tn) exited 1 twice on each of PE x64, ELF x64 and the TEZX console. For `classify(6)` the three even contributions total 6 and the three odd steps subtract 3. The source compares the result with 5. Keep the parser test intact until its intended execution result is reviewed. Agreement among the three targets alone cannot prove correctness.

## Performance baseline

The [integer control](../TEZZ/tests/tezx_audit/cases/int_call.tn) returned 42 and produced no output in both passes. Each pair below gives first / second observation. Bytes and hashes repeated. These samples establish a reproducible workload and a scale for the harness overhead.

| Target | File bytes | Build ms | Compiler peak KiB | Run ms | Runner peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| TEZX scalar | 4,790 | 20.503 / 14.463 | 18,028 / 18,012 | 87.085 / 86.489 | 8,724 / 8,724 |
| Windows x64 PE | 69,632 | 144.727 / 132.894 | 115,176 / 115,128 | 81.337 / 42.994 | 11,336 / 11,336 |
| Linux x64 ELF | 1,125,376 | 270.960 / 269.718 | 132,056 / 132,036 | 86.750 / 93.060 | 8,980 / 8,972 |

Build time is compiler wall time. Windows peak is process peak working set. Linux and TEZX use GNU time maximum RSS including QEMU. Run time includes process and WSL startup where applicable. TEZX timing excludes assembly, harness linking and guest boot. Hosted output and TEZX have different runtime dependencies. Do not rank the platforms by these figures.

For N3, each entry is the median of three shuffled trials after one warm-up, shown in pass order. Seed `0x54455A58`. Combined enables `--tezx-opt=all --tezx-simd=sse2-tested`. The test also exercises unconfirmed SIMD, forced scalar fallback and QEMU with SSE2 masked.

| Staged SDK workload | Expected value | Scalar ms | Combined ms | Scalar / combined bytes |
| --- | ---: | ---: | ---: | ---: |
| Arithmetic | 1499919245802 | 37.129 / 37.801 | 9.610 / 9.597 | 5,115 / 4,828 |
| Copy | 16711680 | 41.112 / 43.190 | 8.807 / 8.913 | 5,376 / 5,046 |

These gains apply to two QEMU workloads. Neither measures a desktop frame or native app startup on the Dell. The [N10 review](../TEZZ-OS/docs/tezx/N10.md) still governs SSH latency, Notes frame time, launch cost and sustained transfers. Keep the scalar default pending independent tests.

## Pinned inputs

| Checkout | Revision | Existing local state at audit |
| --- | --- | --- |
| TezzNative | `6f114ea6497e85c6e31248aee2f92f019e5a4262` | 3 modified entries including GUI, the compiler submodule and stability plan, 2 untracked entries including the implementation plan |
| TEZZC | `bf2ac5ff85161e86dc07243a5ffaed4705be6d17` | 16 modified, 5 untracked including TEZX sources |
| TEZZ-OS | `0c03d9f39f180adedfcd43ea9b20d579eea5658f` | 102 modified, 316 untracked entries |

The revisions alone cannot reconstruct these worktrees. `repositories` records filtered Git status digests. `sources` records relative-path and byte digests for the 407 compiler inputs, 318 library and project inputs and 18 SDK source files. Both isolated compiler trees matched the compiler inputs. `fixtures`, `other_inputs`, [suites](../TEZZ/tests/tezx_audit/suites.json) and [corpus](../TEZZ/tests/tezx_audit/corpus.json) pin the test inputs. The inventory includes companion checkout paths.

| Identity | SHA-256 |
| --- | --- |
| Fresh MSVC ARM64 Release compiler | `67c68bc99ca909da1f2c7602401f84f297aa6d384d11f9fde1d1f86a2290a815` |
| Staged Build 100 SDK compiler | `44019c695abf8cd9c77381d3901916b1b778df637c777bbdab6efe267c09ba0a` |
| Older checkout compiler, TEZX target rejected | `050d8c8fcb2b6cd8507356291401914eab23e1e2ea5688c9ad92a462622475cc` |
| Scalar `int_call` TEZX | `a4bd3e110b171ba3939d1152e121c3cb3317decf9f0a3ac006d2673fad6ef58b` |
| Private `TEZZOS.UPD` | `7aec7c4698e9faa5ae13121b5e0a32115c0593d782e8246c6575da84947ea6a3` |

The older and working tools can report `tezzc 1.0.0`. Select by path and digest. The original scalar artifact is under `build/t0/p2/1/tezzos-x86_64/int_call/app.tezx` with a second copy under pass 2. Private signed binaries remain in their original ignored directories. The report stores their digests.

## Reproduce

For an offline check from the repository root, use Python with assertions enabled. The first command regenerates the CSV in memory and checks the recorded local evidence, schema, IDs, statuses and family coverage. The second also checks the referenced compiler, fixture and OS files in the full workspace. Neither command rebuilds the programs.

```powershell
python -B TEZZ/tests/tezx_audit/matrix.py --check
python -B TEZZ/tests/tezx_audit/matrix.py --check --inputs
```

### Full paired run

Use a separate copy of the same working trees with fresh output directories. The recording commands below replace the audit snapshots in that copy. Keep the original SDK stage, console ISO, candidate packages, older checkout compiler and Build 100 update available. Stop on any unexpected nonzero exit. Test drivers check rejection exit codes internally.

The audit used Windows 11 ARM64 on a 12-core Snapdragon X Elite X1E78100 with Arm FP, ASIMD, atomics and FP16. Tools included 64-bit Python 3.14.6, Visual Studio 18 2026, MSVC 19.51, Windows SDK 10.0.26100.0, CMake 4.4, Clang and LLD 21.1.8, QEMU system x86-64 10.2.0, WSL2 Ubuntu 26.04 ARM64, Bash, GNU time, GCC 15.2 with x86-64 cross libc and QEMU user 10.2.1. The [conformance record](../TEZZ/tests/tezx_audit/conformance.txt) gives the Linux compiler setup and the commands to repeat twice on each host.

1. Isolate the MSVC build because the project writes executables into its source tree. Use the [x64 runtime instructions](../TEZZ/tests/tezx_audit/runtimes.md) separately, then run the front-end commands above.

```powershell
$base = 'build/t0'
$a = 'TEZZ/tests/tezx_audit'
$cc = "$base/ms/TEZZC/tezzc.exe"
$stage = 'TEZZ-OS/build/tezx-n10/sdk'
if (Test-Path $base) { throw 'Use a fresh audit workspace' }
$copy = New-Item -ItemType Directory -Path "$base/ms/TEZZC" -Force
Copy-Item -Path TEZZC/CMakeLists.txt,TEZZC/src,TEZZC/lib,TEZZC/include,TEZZC/third_party,TEZZC/runtime,TEZZC/tests,TEZZC/tools -Destination $copy.FullName -Recurse
cmake -S $copy.FullName -B "$base/ms/b" -G 'Visual Studio 18 2026' -A ARM64 -DBUILD_TESTING=ON
cmake --build "$base/ms/b" --config Release --parallel 5 --target tezzc tezx_lowering
```

2. From the same PowerShell session, use the checkout SDK for the portable probes. The drivers run two passes, disable the build cache for language probes and compare outputs. The scalar command is `buildexe SOURCE OUTPUT --target tezzos-x86_64 --verify --repro --tezx-opt=none`.

```powershell
$env:TEZZ_SDK_ROOT = $PWD.Path
$env:TEZZ_BUILD_CACHE = '0'
python -B "$a/probes.py" --tezzc $cc --x64-sdk "$base/x64" --out "$base/p2"
python -B "$a/targets.py" --tezzc $cc --probes "$base/p2"
python -B "$a/corpus.py" --tezzc $cc --out "$base/corpus3"
Copy-Item "$base/corpus3/corpus.json" "$a/corpus.json"
python -B "$a/suites.py" --tezzc "$stage/bin/tezzc.exe" --out "$base/staged-suites"
python -B "$a/summarize_suites.py" "$base/staged-suites"
python -B "$a/suites.py" --tezzc $cc --out "$base/fresh-suites"
python -B "$a/summarize_suites.py" "$base/fresh-suites" --out "$base/fresh.json"
```

3. Repeat N2 and the private N10 qualification. Collect paired results, run the opcode and dispatcher checks and regenerate the matrix.

```powershell
foreach ($pass in 1,2) {
    python -B TEZZ-OS/scratch/test_tezx_n2.py --tezzc $cc --out "$base/n2-$pass"
    if ($LASTEXITCODE) { throw 'N2 failed' }
    python -B "$stage/scratch/test_tezx_n10_sdk.py" --candidate "$PWD/TEZZ-OS/build/tezx-n9/packages" --update "$PWD/TEZZ-OS/build/preview100/TEZZOS.UPD" --report "$base/n10-$pass.json"
    if ($LASTEXITCODE) { throw 'N10 failed' }
}
python -B "$a/record.py" $base
python -B "$a/matrix.py" --inputs
python -B "$a/matrix.py" --check --inputs
```

Compare outcomes, image hashes, returned values, output bytes and normalized diagnostics. Timings and peak memory vary and remain as paired observations. A changed compiler identity needs a new recorded qualification. The archived inventory and front-end transcript require review when refreshing the snapshot. To roll back the audit, discard the isolated build products and revert only the audit files, ignore exceptions and progress edits. Leave the original signed artifacts and other local work intact.

## T1 handoff

1. **Make the expected results independent.** Review the nested-block fixture, add a standalone arithmetic reference, and preserve the drop ledger and negative cases. Compare defined outputs and diagnostics at each pass boundary.
2. **Validate shared IR before and after each pass.** Track types, layout, evaluation order, effects, ownership cleanup, indirect calls, module initialization, entry and worker roots and source ranges. Exercise seeded inputs, malformed IR and CPU fallback. Keep regressions disabled.
3. **Give T2 precise blockers.** Decide how to validate specialized signatures and select portable declarations while keeping reachable host imports forbidden. Treat float instructions, typed loads, aggregate returns and cleanup as separate requirements. Keep the Build 100 image and launch ABI stable.
4. **Carry provider gaps to their owners.** T3–T4 cover builtins, resource lifetime and tasks. T5–T9 cover files, networking, GUI, media and service recovery. T10 reviews toolchain selection, debug evidence and remaining targets. Physical qualification stays in the OS phases.

T0 closes the inventory and reproducibility work. It leaves all 40 missing checks visible and preserves the [release conditions](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#decision-to-resume-os-work).
