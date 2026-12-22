# T9 Libraries, packages and services

**Verified for the private SDK on 21 December 2026.** All nine suites
passed. Calculator, Reminder and Text Find rebuilt from the current
sources, cleared their private grants and completed disposable lifecycle
tests. Keep static TEZX images and proceed to T10 developer tooling.

[Implementation plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t9-libraries-packages-and-services) ·
[Run the checks](../TEZZ/tests/packages_t9/README.md) ·
[Provider catalog](../TEZZ/tests/packages_t9/providers/contract.csv) ·
[Package trust](PACKAGE_TRUST.md)

## Tested configuration

| Input | Value |
| --- | --- |
| Source | TezzNative `6f114ea6`, TEZZC `bf2ac5f`, companion TEZZ-OS `0c03d9f`, each with local development changes. The base commits alone cannot reproduce this checkout. |
| Compiler | Staged x64 Release from current TEZZC sources with Visual Studio 2026. SHA-256 `c28e19d84753bd2d7a52b706f30724f7aa29fcc14fa918fe5abd53ac83ba5787` |
| Guest | Unchanged N10 SDK console ISO, SHA-256 `1afdf35760fc0fd852bbd12c8ae7d29944635f0c8b5a0f691e98d1d020cb78f1` |
| Target | SDK 1.0.0, `tezzos-x86_64`, TEZX format and ABI 1.0, services 1.1, minimum TEZZOS 0.1.39 and build 97. Private lifecycle policy used build 100 and UID 1000. |
| Host | Windows ARM64 with Windows x64 and WSL Linux x64 execution, Clang 21.1.8, CPython 3.14.6 x64 and QEMU x86-64 |
| Local evidence | `build/t9/qualify/report.json` records the nine child report digests and elapsed times. Their durations totaled 86.239 seconds on this host. `providers/contract.json` in the run directory records the resolved binding signatures, policy constants and versions. |

## Static libraries and provider checks

The [compiler](../TEZZC/src/main.c) can list explicit imports before
resolving them. Header and ABI inspection accept a library with no entry
point. Executable builds still require one. The [private packer](../tools/tezx_static.py)
verifies every dependency and the normalized source and exported ABI of
each module. A consumer pins the entire archive separately. This is a
source library compiled into one TEZX image at link time. The host C
bridge separately builds an object archive.

- [Static library](../TEZZ/tests/packages_t9/static/check.py). Five modules
  produced the same 52,411-byte archive under two roots and newline styles.
  Audio, delivery and service consumers linked identically twice. All three
  returned 42 in QEMU. Fifteen negative tests included a renumbered service
  constant, type drift, malformed bindings and incompatible SDK versions.
- [OS services](../TEZZ/tests/packages_t9/providers/README.md). All 74 public
  bindings across 15 modules map to 39 operation numbers, nine selectors
  and local helpers. The catalog records caller state, limits, ownership,
  cancellation, error mapping and absent providers. The three programs passed
  30 Windows x64, 30 Linux x64 and 36 TEZX differential checks. Ten QEMU
  runs and two hosted kernel dispatcher tests passed. The console guest
  can exercise absent-provider behavior. Kernel fixtures supply the private
  desktop paths.
- [Media delivery](../TEZZ/lib/media/delivery.tn). Media, surface completion
  and DMA handback each have their own 1.0 contract. A failed version or
  missing grant filters only dependent paths. The mixed test kept copy
  enabled, routed video to software and verified silence on a disconnected
  audio sink. A capability query cannot authorize a device submission.
- [Hosted bridges](../TEZZ/tests/packages_t9/bridges/README.md). The ARM64
  C caller used a reproducible 3,708-byte static library and a 48-byte
  session record. C and Python agreed on 43 operation values. Python
  wrapped eight scalar functions and reported two unsupported record-based
  functions. Neither runtime ships inside TEZX.
- [Library inventory](../TEZZ/tests/core_t3/inventory.py). All 74 dependency
  pins verified. Of 360 imports, 354 built and six produced the expected
  restricted or retired diagnostics. All 13 call probes matched. Refreshing
  local package metadata also corrected stale NN component checksums and
  the tzgpu pin. This did not publish a registry or change those algorithms.
- [T8 portable regression](../TEZZ/tests/media_t8/README.md). With the final
  media index, ten programs passed all 320 differential checks and 20 QEMU
  executions. The separate run is in `build/t9/media-final/report.json`.

## Cross-build and size decision

[The SDK build](../TEZZ/tests/packages_t9/packages/check.py) compared the raw
images and unsigned TEZ2 drafts from independent roots. For each identity
the 1.0.1 upgrade keeps the code, bumps the version and adds `release.txt`.
Only temporary P-256 preview keys signed the six fixtures. The keys were
outside the output tree and discarded. Signed bytes vary across runs.

| Identity | Image SHA-256 prefix | Current file bytes | File bytes saved vs N10 | Rights |
| --- | --- | ---: | ---: | --- |
| `local.calculator` | `ca404910311e48a3` | 77,880 | 4,096 | Clipboard, separate window grant |
| `local.reminder` | `e26a898d6a1ece24` | 8,279 | 12,288 | Console, autostart eligible with owner consent |
| `local.textfind` | `c4bd2de41802e890` | 82,423 | 4,096 | Clipboard, separate window grant |

[The archived compiler comparison](../TEZZ/tests/packages_t9/baseline/README.md)
reproduced all three original N10 hashes after validating the 63 archive
files. With the same inputs, the current compiler omitted 30 unused imported
functions. The difference accounts for 13,762 executable bytes and 20,480
bytes each of aggregate file size and mapped span. T9 records the effect of
existing compiler work. The measurements establish no startup speedup.

**Retain static linking.** Across 147,505 executable bytes, 16 SDK functions
appeared in multiple images. Grouping debug ranges by source hash, file and
function and retaining the largest instance gives 22,321 repeated bytes.
Only 7,593 bytes were exact repeats when comparing the linked ranges within
each group. Neither number measures reclaimable physical pages. An SDK code
fix currently requires rebuilding the affected packages. The measured
overlap alone does not justify a new shared loader or runtime dependency.
Revisit with a larger app set, update traffic and resident memory data.

## Boundary and lifecycle evidence

| Test | Result |
| --- | --- |
| [Compiler, SDK and loader](../TEZZ/tests/packages_t9/readers/README.md) | All 26 SDK, 59 N1, 12 new boundary and three app cases agreed. 17 accepted mappings and 83 refusals before allocation. Some corpora repeat images. |
| Size limits | Accepted an 8 MiB file with a 16 MiB mapped span. Rejected one extra file byte and one extra mapped page. SDK and kernel accepted an exactly 32 MiB signed TEZ2 envelope and rejected one extra byte. |
| Stacks | Hosted page-table checks found 34 writable, non-executable 64 KiB stacks with 4 KiB unmapped guards. Two QEMU runs kept concurrent 60 KiB locals intact. A 64 KiB local plus frame overhead failed compilation. No live guard fault was induced. |
| [Offline policy](../tools/tezx_packages.py) | 29 expected denials across policy, version, SDK, binding, digest, signing and resource checks. A newer build could not compensate for an old OS version or vice versa. The Reminder envelope also passed 11 kernel comparisons including unknown publisher, content tampering and size boundaries. |
| [Lifecycle](../TEZZ/tests/packages_t9/lifecycle/README.md) | Real verification, store and supervisor code made 71 inspection requests and 14 simulated task admissions. UID 1001, stale consent, altered content and implicit downgrades were refused. Tested install, upgrade, remount, explicit rollback and removal for all three. |
| Reminder | Manual start and stop leave login off. Owner opt-in survived remount. Upgrade and rollback retired old consent. Startup timeout was 10 seconds with retries after 1 and 4 seconds, then failure. Readiness did not refill the restart budget. |
| Storage recovery | All 378 modeled write or flush interruptions recovered a valid selector. Counts were 182 installs, 88 upgrades, 24 rollbacks and 84 removals. |

**Owner rollback** uses store operation 12 to revalidate and select the
previous generation. **Automatic recovery** selects a committed TEZZFS
snapshot after interrupted publication. A service restart retries the
selected generation. Neither recovery path authorizes a package downgrade.
These are separate from OS A/B boot recovery.

## Limits and rollback

The tests used RAM-backed TEZZFS, simulated task and device events, hosted
kernel readers and a console VM. The signed app images were inspected and
admitted without running their full desktop sessions. Physical display,
device access, crash timing, real SSD durability and login remain T11–T12
work. For checked time use `process.monotonic_ns` before conversion. The
existing SDK `gui.time_ms` wrapper can truncate a negative result.

No installed compiler, laptop, system slot, production key or public feed
was changed. To withdraw T9, keep the original N10 SDK and signed examples,
stop using the new tools and remove only the T9 compiler edits, modules,
imports and tests. Run `python -B tools/resolve_hashes.py --metadata-only`
to regenerate local pins and rerun the inventory and media checks. Preserve unrelated
development changes in all three trees.

## T10 handoff

Use the [replay guide](../TEZZ/tests/packages_t9/README.md) to build a
clean SDK workflow for Windows and Linux. Preserve the independent policy,
explicit library pins and diagnostics for unavailable providers. Include
the real app, service and worker sources, a library example and fault
diagnosis. The archived comparison currently requires Windows. Track
[future D7 grants and D8 distribution](../TEZZ/tests/packages_t9/lifecycle/README.md#future-storefront-boundaries)
separately. The Build 100 release remains on hold.
