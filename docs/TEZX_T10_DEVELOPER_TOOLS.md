# T10 developer tools and language readiness

**Ready for OS integration** for the three private examples. Begin T11 with
measurements and reversible pilots. Keep the resident Calculator, Classic
Notes and existing permissions in place. Public distribution and the N10,
B3, B8 and D7 decisions remain open.

[Plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t10-developer-tools-and-language-readiness-review) ·
[Developer guide](../TEZZ/tests/developer_t10/sdk/README.md) ·
[Results](../TEZZ/tests/developer_t10/results.json) ·
[Editor](../TEZZ/tests/developer_t10/editor/README.md) ·
[Debugging](../TEZZ/tests/developer_t10/trace/README.md) ·
[Build measurements](../TEZZ/tests/developer_t10/cache/README.md)

## What a developer can do

Extract the archive that matches the development machine. Check its digest
before executing anything, then use the inventory pin below with the guide.
`tools/replay.py` makes fresh projects in paths containing spaces. It removes
inherited SDK settings from child processes and runs all six examples with
the packaged compiler, bindings, tools and guest. It checks the inventory
again after running. No compiler installation, checkout, admin access or
network service is needed once the prerequisites are installed.

| Host and archive under `build/t10/dist` | SHA-256 of archive | SHA-256 of `sdk/SHA256SUMS` |
| --- | --- | --- |
| `windows/tezx-t10-windows-x64.zip` | `f5e70b0117d1c38762f6b4b3f7afd61a39d44aab6190ec85f170824ac1d3ae0d` | `4ddb872a577d4825e6c7300c89de23e42aaa0615f400a4151d05c625c5061984` |
| `linux/tezx-t10-linux-aarch64.tar.gz` | `44cd51b613d22ca2cdb724c618c58417f90aeeec31121c386e012deaa8fcb8f1` | `51131657a695218c81a6e921b6245fa4feed1638eda9508d028469cebb6ea268` |

These are private test archives, with 86 inventory entries each. Pins identify
these local files. They carry no public release signature. Windows used an x64
compiler on ARM64. Linux used native ARM64 Ubuntu under WSL. Both used Python
3.14 and QEMU x86-64. The Linux archive requires a compatible ARM64 userspace.
Linux x64, macOS, other host architectures and bare-metal TEZZOS have no T10
SDK qualification. The guest target is always `tezzos-x86_64`, TEZX format
and ABI 1.0, services 1.1. The console snapshot keeps its build 97 minimum.
The package rehearsal uses TEZZOS 0.1.39 build 100.

The run used development trees based on `6f114ea6` (TezzNative), `bf2ac5f`
(TEZZC) and `0c03d9f` (TEZZ-OS). Each had local changes. See the results
for exact tool and guest digests. Rebuilding the commits alone does not
recreate these inputs.

## Reproducibility and installation

[The qualification runner](../TEZZ/tests/developer_t10/check.py) compressed
each staged tree twice with normalized archive metadata, compared the two
archives and unpacked a copy outside the checkout. It compared 26 hashes
across Windows and Linux. All matched, including the guest, eleven executable
images, ten source maps, three unsigned TEZ2 payloads and one library archive.
This measures deterministic target outputs. Host compilers, preview keys,
signatures, timings and machine-specific reports are separate. A fresh
staging run can also change host binary build metadata.

| Template | Default bytes | Optimized bytes | Verified in the SDK console |
| --- | ---: | ---: | --- |
| Calculator | 77,880 | 45,112 | Original declines missing desktop. Isolated Calculator evaluates `6*7` to 42 |
| Reminder | 8,279 | 8,279 | Original declines missing service grant. Service entry retries after a full notification slot with simulated time |
| Text Find | 82,423 | 45,559 | Original declines missing desktop. Matcher finds the expected offset on a child thread |
| Worker | 20,495 | 12,303 | Create and join return the expected result |
| Fault | 4,534 | 4,484 | Intentional division by zero maps to line 3 in both modes |
| Static library consumer | 16,961 | Scalar only | Validated and linked `core.providers`, then exited with 42 |

Every project passed formatting and a second formatting check. The project
lock pins the cross-compiler, SDK profile and bindings. Direct project modules
use relative imports. The library uses the T9 static source archive and
digest check. The new `fmt --with-imports` mode parses imported records in
both formatter passes. A standalone library build also needs an SDK marker
and library root, both now staged. Default compilation remains scalar.
Combined mode opts into `--ir-opt=all --tezx-opt=all`.

Each host signed the three drafts with disposable preview keys, checked a
separately supplied public key and identity, and invoked the TEZZOS package
verifier and native store on a new RAM TEZZFS device. Each install survived
remount, reported version 1.0.0 and was absent after removal and remount.
A mismatched inventory pin, foreign target lock, changed binding and three
wrong-publisher attempts were refused per host. The host fixture grants
only those identities under UID 1000 and limits candidates to 256 KiB.
Its trust decisions never modify the signed SSD installation.

### Separate desktop checks in QEMU

The existing private-grant fixtures independently rebuilt and signed
the examples using the Windows T10 compiler. They ran against disposable
sparse SATA disks with two virtual CPUs, 512 MiB RAM and a 1366 × 768
desktop. The preview keys and disks were temporary. The console replay
above does not perform these desktop checks.

- [N8](../TEZZ-OS/scratch/test_tezx_n8.py) passed three boots. Calculator
  returned 42, handled clipboard, focus, resize and close, and launched
  independently from Files and Start. Reminder stayed off without consent,
  acknowledged a notification, restarted and handled logout. After an
  injected blitter stall the software fallback restored all RGB pixels.
  GPT guards and the boot image stayed intact.
- [N9](../TEZZ-OS/scratch/test_tezx_n9.py) passed five boots. Signed Text
  Find ran from installed storage. Closing and forced retirement recovered
  guest memory. The app used 376 KiB per task and 1,164 KiB including
  window costs, down from 380 KiB and 1,168 KiB in the [original run](../TEZZ-OS/docs/tezx/N9.md).
  Classic and preview Notes agreed on selections and rendered results
  across three paired trials with 768 measured inputs per method.

The first run measured 511.355 ms median from typing the Text Find ID to
painted fields, 7.0% above the earlier 477.982 ms. Repeating N9 alone
gave 494.180 ms, 3.4% above that baseline. The run includes input and
painting, with only three launches per configuration. It cannot establish
a compiler regression or a startup improvement. Keep the full launch
breakdown in T11. On the first replay Classic and preview Notes took
23.581 and 23.638 ms at p95, 36.649 and 36.620 ms at p99. The independent
repeat passed all five boots and measured 23.427 and 24.207 ms at p95,
36.107 and 36.075 ms at p99. Both paths exceeded the 16.7 and 33.3 ms
budgets on both runs. Keep Classic selected pending B3.

## Tools and checks

- **Editor.** The compiler and editor use 74 entries generated from the T9
  provider table. Checks cover direct typed entry calls and literal service
  opcodes. Completion filters unavailable operations, hover explains the
  remedy and navigation follows imports. Up to 16 independent target errors
  are shown. A fatal syntax or type error ends that worker. The next edit
  starts a clean check. Dynamic calls, transitive access, focus and authority
  still need runtime checks. Each host passed 18 CLI cases and five LSP
  sessions. Windows also passed a simulated VS Code activation and profile
  change. A live graphical editor remains untested.
- **Debugging.** Six QEMU runs covered both modes, including a three-frame
  recorded stack, source breakpoints and two tasks with a deliberately
  unmatched 96-byte reservation. Breakpoints resolve executable ranges and
  stop recorded replay. Live CPU control remains deferred. The faulting
  frame uses the actual fault address. Caller probes describe entry sites,
  and the optional raw return-address test uses a fixture. Timing, waits,
  allocation and leak reports cover instrumented events only. Unwinding,
  OS context switching and implicit allocations need additional providers.
- **Frames.** Eight image pairs, 16 semantic trees, two slow-worker runs
  and 12 regression checks passed. The offline inspector displays geometry,
  damage, focus, clipping and offscreen timing. Shared output drops text,
  host paths and custom identifiers. Treat maps, raw logs and `--local`
  output as private. Physical display timing remains a Dell measurement.
- **Build cache.** Whole-project hits restore a validated executable and
  map. All 26 cases passed per host, including changed dependencies, flags,
  CPU, compiler, ABI, target, interrupted input and corrupted entries.
  A race found in Windows publication and readback now uses bounded retries
  and verifies an identical winner. Four parallel writers completed 512
  publication and readback checks. Keep caches owner-controlled. Signing
  and authorization are repeated outside the cache.
- **Regression coverage.** The T9 replay passed all nine suites, including
  71 signed lifecycle checks, 378 injected lifecycle faults, ten provider
  guest runs and a clean SDK inventory. The Windows stable core passed 39,
  DX 49, ABI 3, runtime matrix 33 and blocking-process checks 15. Moving
  the Liquid Glass helper under the module root fixed a repository-relative
  import. Eight glass comparisons passed. Library checks passed 129 with
  Arduino, kernel and Raspberry Pi excluded. Native conformance passed 49
  with three skips. The initial wrapper stopped at the DX import error.
  We ran the corrected DX and remaining components separately.
- **Open regression failures.** Of 1,253 Windows regression cases, 1,241
  passed and seven platform or VM cases were skipped. Five failed with
  identical diagnostics on T9 and T10. The CUDA fixture lacks `cuInit`
  in bytecode and IR and `cuMemFree_v2` in native lowering. Two IR cases,
  `nn_d3d12_training` and `dynamic_classification`, require tensor imports.
  These paths stay outside the three-app profile. Compiler and tensor
  maintainers own rerunning those exact cases before any expanded language
  or SDK release. No skipped or failing case counts as a pass.

## Performance decision

In five final trials per mode, warm whole-project builds took 21–23 ms
on Windows and 3–4 ms on Linux. Uncached builds took 43–67 ms and 8–13 ms,
respectively. Cold misses were slower at 79–100 ms and 15–19 ms because
of hashing, validation and publication. These are build-driver timings,
excluding project staging, signing, QEMU and installation. The
[measurement tables](../TEZZ/tests/developer_t10/cache/README.md) include
peak driver and compiler memory, 21-trial pre-fix baselines and the final
lock handling. Short runs showed increases above 5%. An alternating
31-pair Windows comparison per app found clean T9 to T10 changes of
−1.22% for Calculator, −0.22% for Reminder and +1.89% for Text Find.
All 186 images and their maps matched the corresponding baseline.
These results cannot establish faster SSH replies, app startup or SSD I/O.

## Running the tools on TEZZOS

| Step and owner | Required operation | Proof and fallback |
| --- | --- | --- |
| 1. Files and runtime | Scoped workspace directories, Unicode names, atomic replace, stable reads, short I/O, sync, temporary storage, monotonic time, bounded heap, stack and file mappings | Rebuild after relocation, cancellation, quota exhaustion and restart. Keep host builds and disable cache on unsupported storage |
| 2. Compiler team | Cross-build the existing C compiler against a supported libc or port its platform calls. Supply argument passing, diagnostics, compiler subprocesses, pipes, exit status and resource limits. Ship the pinned language libraries | Rebuild these six fixtures and compare images and maps against the host. Keep the last known host compiler |
| 3. Editor and debugger | Connect project grants, text shaping, input, local LSP transport and disposable diagnostic workers. Add opt-in debugger handles with thread stop, register reads, validated stack reads, breakpoint restore and detach | Repeat the UTF-16 and unsaved edit suite. Interrupt only a consenting debug target and recover after detach. Fall back to recorded replay |
| 4. Package team | Port the Python driver and dependencies or reimplement its contracts in TezzNative. Provide an independent verifier, local key storage, explicit consent, publisher policy and recoverable transactions | Compare unsigned drafts and denial cases. Keep signing on the trusted development host until the local workflow is verified |

A cross-built compiler running on TEZZOS would still be written in C.
Self-hosting requires a TezzNative compiler implementation, a trusted
bootstrap, repeated rebuild comparisons and independent conformance tests.
Neither milestone is part of this SDK.

## T11 boundaries and ownership

Each pilot needs success, denial, interruption and provider-unavailable
cases. Recheck the existing pinned packages on the Dell before swapping a
provider. Only enable changes for a consenting test account.

| Owner and phase | Gap and effect | Acceptance test | Rollback |
| --- | --- | --- | --- |
| Performance team, T11 B0–B3 | QEMU cannot verify Dell scheduling, cold startup, SSH latency or physical frame delivery | Repeat the [baseline and Dell checks](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#performance-and-recovery-checks) on one configuration with and without instrumentation | Disable probes and stay on the signed preview |
| Desktop and runtime, T11 B4 | The console provides no desktop, focus or clipboard. Offscreen frames cannot prove delivery | Launch Calculator, enter `6*7`, resize, lose focus, deny paste and repeat after a crash | Keep the resident Calculator selected |
| Services and security, T11 B4 | Simulated readiness, time, sleep, notification backpressure and login cannot exercise a real user session | Run Reminder with login off, then opt in, fill the queue, retry once, log out and verify process cleanup | Disable login, stop the service and leave its grant disabled |
| Editor and storage, T11 B4–B6 | The isolated worker sees synthetic text. File grants, undo and long I/O need integrated tests | Compare Unicode matches and selection, interrupt the worker, preserve unsaved edits and verify save after restart | Retain Classic Notes and its current file paths |
| Media and networking, T11 B7 | Hosted transports, software rendering, device fixtures and simulated queues cannot qualify hardware or live throughput | Repeat [network](TEZX_T6_NETWORKING.md) and [media](TEZX_T8_MEDIA.md) failures and measure physical audio, I/O and graphics under load | Keep existing drivers, codecs and software fallbacks |
| Package and release teams, T11–T12 | Disposable grants cannot establish production publisher trust, compatibility or SSD recovery | Rehearse revoked grants, interrupted upgrade, uninstall and recovery on disposable media first | Keep the prior signed slot and app versions. Never install test grants on a live machine |

To withdraw T10 itself, return to the T9 toolchain and its SDK. Keep
the T10 cache separate. Restore the prior editor configuration and rebuild
from the matching source and lock versions. No OS rollback is needed.

## Maintainer reproduction

Build fresh Release compilers from the current tree with the
[T9 prerequisites](../TEZZ/tests/packages_t9/README.md). Use x64 MSVC
on Windows and native CMake with GCC on Linux. The staging machine also
needs Clang and the companion source trees. On each platform, activate a
Python environment containing `cryptography`, set the compiler path and
the existing N10 console ISO, and choose an unused output directory. The
following paths assume the repository root as the working directory.

```powershell
$cc = (Resolve-Path build/t10/release/TEZZC/tezzc.exe).Path
$vm = (Resolve-Path TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso).Path
python -B TEZZ/tests/developer_t10/check.py --tezzc $cc --guest $vm --out build/replay/windows
```

```sh
python3 -B TEZZ/tests/developer_t10/check.py --tezzc "$CC_TEZZ" --guest TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso --out build/replay/linux
```

Collect the two output directories on one machine. Use the same Windows
compiler for the optional desktop tests. Those tests require the TEZZOS
build dependencies, including xorriso, and create sparse temporary disks.

```powershell
python -B TEZZ/tests/developer_t10/check.py --compare build/replay/windows build/replay/linux
$env:TEZZC = $cc
$env:TEZZ_SDK_ROOT = (Get-Location).Path
$env:TEZZ_SDK_DIR = $env:TEZZ_SDK_ROOT
$env:TEZZ_BUILD_CACHE = '0'
python -B TEZZ-OS/scratch/test_tezx_n8.py --report build/replay/n8.json
python -B TEZZ-OS/scratch/test_tezx_n9.py --report build/replay/n9.json
```

Use the editor, cache and debugging guides above to reproduce their checks.
The release check commands and exclusions are in the results file.
