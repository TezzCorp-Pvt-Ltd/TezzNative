# T9 provider contracts

[The catalog](contract.csv) maps 74 public functions across the 15
[private SDK modules](../../../../TEZZ-OS/sdk/v1/os) to 39 service
numbers, nine capability selectors and local helpers. Every row describes
its inputs, permissions, output ownership, cancellation, possible errors
and behavior when the provider is missing. The runner writes a
`contract.json` containing this table, all binding signatures, error and
rights values, the target profile and the SDK extension masks.

## Using the portable checks

[core.providers](../../../lib/core/providers.tn) is a side-effect-free
preflight layer. It makes no system calls and cannot grant access. The
kernel remains responsible for publisher verification, profile ownership,
session state, live handles, page mappings, content validation and quotas.
A package must independently clear the OS version, build and policy checks
before these operations can run.

1. On a known TEZX launch, pass `os.process.services()` to `negotiate`.
   A missing probe (`OS_UNSUPPORTED`) implies only the 1.0 baseline. A
   successful 1.1 reply does not imply package or desktop services.
   The major version must be one. Check optional calls for errors even
   after negotiating the minor version.
2. Populate `ProviderSession` with the current host capabilities and
   session snapshot. The extension bits are SDK preflight inputs. They
   are separate from the signed TEZ2 rights and the version reply.
   The tested console exposes threads and async only. Use the validated
   launch token to indicate its console write permission. A private
   desktop supplies the other extensions subject to its own policy.
3. Call `preflight` with the desired operation to test availability,
   grants and caller state. `validate` also checks the three raw 64-bit
   arguments, including sizes, reserved zero words and address arithmetic.
   Success returns zero. Only dispatch through the actual SDK wrapper.
   Recheck on each use after a focus, login, window or role change.
4. Use `status` only after validation and a successful capability check.
   A valid TLS get with slot 0–7 carries all 64 bits as data. A capability
   probe result of zero selects software. Positive write counts can be
   short. Use `pending` to recognize retryable wait/poll outcomes and
   retain outstanding request IDs. Cancellation cannot undo delivered
   bytes.

### Reading the catalog

Numeric entries use the trap number, with `40:N` specifying selector N.
`dispatch` delegates to the selected operation. `local` stays inside the
caller. `absent` currently applies to `fs.read`, which preserves the
destination. Bindings omit the common `os.` prefix. Blank requirements
are written as `-`. Error names have the `OS_` prefix removed.

| Caller | Required state |
| --- | --- |
| `any`, `main`, `child` | Either thread, initial thread or child respectively |
| `service` | Package role 2 |
| `fixed_url` | Network right and exactly one configured HTTPS URL |
| `main_window` | Initial app thread, grant for this window, no open window yet |
| `main_open` | Same owner with the window already open |
| `main_unlocked`, `main_active` | Open window with unlocked desktop, plus focus for active |
| `main_ready_service` | Initial service thread after readiness. A locked session delays delivery. |

The errors describe valid wrapper calls and expected rejections.
Malformed raw traps can also fail with `OS_INVALID`. An absent optional
provider returns `OS_UNSUPPORTED`. Preflight can reject a bad caller
earlier than the kernel. The `gui.time_ms` convenience wrapper divides
the raw clock value and loses a negative error during truncation. Use
`process.monotonic_ns` for checked time and convert only after success.

| Code | SDK name | Handling |
| ---: | --- | --- |
| −1 | INVALID | Correct arguments or call order |
| −2 | FAULT | Replace the invalid span |
| −3 | HANDLE | Resolve a fresh handle |
| −4 | DENIED | Respect the missing grant or caller restriction |
| −5 | LIMIT | Check size or resource quota |
| −6 | AGAIN | Defer until ready. For a failed network read restart the request. |
| −7 | UNSUPPORTED | Skip the operation or use an available fallback |
| −8 | PENDING | Keep the operation live |
| −9 | TIMEOUT | Join or wait again with the original ID |
| −10 | CANCELLED | Release local state after collection |

## Media and device contracts

[media.delivery](../../../lib/media/delivery.tn) takes a host-supplied
`DeliveryOffer` and a separately verified path mask. Each version is
`major * 65536 + minor`. Require major 1 and at least the listed minor
for each path. Zero indicates absence. These versions describe local
adapters, independent of the OS service number or hardware query. Only
the host can attest that a real device and provider are granted.

| Contract | Required by | Ownership, limits and behavior |
| --- | --- | --- |
| Media 1.0 | PCM output and video | [Audio](../../../lib/media/audio.tn) takes a live sink token and 1–2,048 output frames. A disconnected route writes silence, preserves the queue and reports `AUDIO_OFFLINE`. Stale tokens fail before output. Video uses the software path if this contract is unavailable. |
| Surface completion 1.0 | Copy, cursor, 3D and video | [Fences](../../../lib/media/fences.tn) reserve up to four distinct resources with 1–10,000,000 µs deadlines. A decline before acceptance permits software. Completion returns ownership once. On timeout, quarantine until provider drain. |
| DMA handback 1.0 | Each bit marked in `dma_paths` | [DMA](../../../lib/core/dma.tn) validates mapped byte spans and line sizes. Complete or cancel against the current generation. Cancellation requires quiescence before acquisition. A provider failure retains the mapping until safe handback. |

Bits 1, 2, 4 and 8 identify copy, cursor, 3D and video. Bit 16
represents PCM. Incompatibility filters only the dependent paths.
An invalid mask disables all accelerated paths. Renegotiate after
draining in-flight work. The [delivery test](delivery.tn) submits
two independent fence reservations and checks disconnected PCM output
with simulated offers. No test submits work to a physical device.

## Reproduction

Use the [T6 runtime setup](../../network_t6/README.md#build-test-inputs),
T9 compiler, Clang, WSL and QEMU. Run from the repository root with
assertions enabled and a fresh output path.

```powershell
$cc = "build/t9/compiler/TEZZC/tezzc.exe"
$rt = "build/t6/rt"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
python -B TEZZ/tests/packages_t9/providers/check.py --tezzc $cc --runtime-dir $rt --guest $vm --out build/t9/repro/providers --full
```

The [runner](check.py) checks coverage against binding names and literal
operation numbers, including indirect SDK wrappers, and validates the
module's version, extension and rights tables using generated TezzNative
assertions. [Portable checks](portable.tn) cover missing extensions,
reserved operations, thread and role restrictions, limits, stale handles
and error lifetimes. With the delivery test the full run covers 30 Windows
x64, 30 Linux x64 and 36 TEZX differential checks.

Ten default and combined guest runs cover those three programs, the
[console probe](console.tn) and the existing
[N6 bindings exercise](../../../../TEZZ-OS/scratch/tezx/n6/bindings.tn).
The console probe confirms that missing services 20–41 fail without
changing output. The existing [package](../../../../TEZZ-OS/scratch/test_tezx_n7_services.c)
and [GUI](../../../../TEZZ-OS/scratch/test_tezx_n8_gui.c) C harnesses
exercise the real kernel dispatchers with disposable tasks and simulated
devices, time and networking. These checks leave installed devices untouched.
See also the [host bridges](../bridges/README.md).
