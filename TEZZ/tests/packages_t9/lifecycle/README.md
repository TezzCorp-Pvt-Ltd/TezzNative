# T9 signed package lifecycle

Run with the current TezzNative and companion TEZZ-OS development worktrees.
The nested TEZZ-OS base commit lacks several local inputs, including the
native store, supervisor, kernel package headers and N7/N8 scratch fixtures.
The tests compile those sources into disposable hosted executables. Use
Python with assertions enabled, the SDK's Python dependencies, Clang and
the same tezzc binary for both commands. Each output directory must be new.

```powershell
$cc = (Resolve-Path build/t9/compiler/TEZZC/tezzc.exe).Path
python -B TEZZ/tests/packages_t9/packages/check.py --tezzc $cc --out build/t9/cross
python -B TEZZ/tests/packages_t9/lifecycle/check.py --tezzc $cc --packages build/t9/cross/packages --out build/t9/lifecycle
```

If the cross-build already succeeded, run only the second command with its
existing packages directory. Keep all generated binaries in the disposable
build directory. The [runner](check.py) copies six signed fixtures, two
public keys and the policy into an empty test folder. It needs no private
keys or network connections. Its `report.json` records input digests,
per-test wall time, verification requests, task admissions and interruption
counts. The private fixtures fit in a 256 KiB staging buffer. The separate
[package checks](../packages/check.py) exercise the 32 MiB package limit.

## Boundaries

[The signed sequence](signed.tn) exercises the real TezzNative
[store](../../../../TEZZ-OS/lib/native_store.tn),
[supervisor](../../../../TEZZ-OS/lib/service_supervisor.tn), process
identities, VFS and TEZZFS on a private 2 MiB RAM block device. It renders
the exact Build 100 test grants through
[the policy generator](../../../../TEZZ-OS/tools/tezx_policy.py).
[The host bridge](bridge.c) compiles the
[kernel package entry point](../../../../TEZZ-OS/kernel/tezx_package.h)
with that generated header, the real TEZ2 verifier, BearSSL and the TEZX
image reader. The task adapter records the validated descriptor and
simulates task events and window closure. It never executes package bytes.
These checks establish eligibility for launch. User-mode execution, display
and scheduler timing on a real desktop remain separate acceptance tests.

| Case | Expected and observed result |
| --- | --- |
| UID 1001 presented each package | No matching grant. No selector published. Remount denied while this second session was active. |
| Calculator and Text Find under UID 1000 | Install 1.0.0, upgrade to 1.0.1, remount, explicitly select 1.0.0, remount, explicitly reselect 1.0.1 and remove. Duplicate and older installs refused. |
| Altered image or resource | Candidate rejected. Damaging the active Calculator resource blocked launch. Replacing the previous generation with a different valid signed generation blocked rollback. Both selectors survived unchanged. |
| Reminder under UID 1000 | Manual start and stop leave login off. Opt-in survives a remount. Upgrade retires the old task and consent. Rollback requires fresh consent. Disable and removal stop the job. |
| Failure handling | Startup timeout after 10 seconds, retries after 1 and 4 seconds, then failed. READY does not reset the budget. No automatic downgrade. |

The signed run observed 71 kernel inspection requests, including denied
requests, and 14 separate task admissions. Calculator and Text Find each
accounted for three. Reminder accounted for eight.

## Recovery and consent

The [interruption test](../../../../TEZZ-OS/scratch/test_tezx_n7_store.tn)
uses the same storage code with synthetic verifier records. It interrupts
each block write and flush, modeling both retained and lost cache contents.
Across 182 install, 88 upgrade, 24 rollback and 84 removal interruptions,
the remounted selector always named the old or the fully published new
state. An absent entry is valid before initial publication or after removal.
The test also checks staged revalidation, policy denial, full media,
cross-profile isolation, document preservation and writer cleanup.

The [supervisor regression](../../../../TEZZ-OS/scratch/test_tezx_n8_supervisor.tn)
uses synthetic verifier records and a deterministic task clock to test
owner authority, logout, cancellation, malformed consent records, revocation
and restart limits. It also runs the Reminder source against a simulated
notification service.

Automatic TEZZFS recovery chooses a committed snapshot after interrupted
publication. The supervisor can restart the selected service within its
budget. Neither operation authorizes a package downgrade. Only explicit
owner rollback through store operation 12 revalidates the previous package
and swaps the two selectors. No OS boot-slot update or rollback is involved.

## Future storefront boundaries

D7 should issue per-profile grants scoped to the verified publisher,
package ID, role, allowed rights, version floor and optional window or
endpoint. Reject unknown or revoked publishers and require a separate,
explicit owner choice for service login on every newly selected generation.
The build's three private grants are the only tested authorization set.

D8 should deliver verified catalog metadata and immutable signed packages.
Stage downloads outside protected storage, check the whole artifact and
current grants, and call the same installer that reopens the staged copy
before publication. A catalog entry conveys no launch authority. Preserve
the previous verified generation and user documents through interruption,
and keep rollback and removal available to the owner under current policy.
No public grant, remote catalog or publisher enrollment is enabled here.
