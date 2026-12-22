# T4 guest worker tests

Run from the repository root with Python 3.10 or newer, assertions enabled,
QEMU x86-64 on PATH, a current compiler, the TEZZ-OS checkout and its trusted
[private SDK VM](../../../../TEZZ-OS/docs/tezx/N10-sdk.md). Use a fresh
output directory.

```powershell
python -B TEZZ/tests/concurrency_t4/guest/run.py --tezzc build/t4/ms/TEZZC/tezzc.exe --guest TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso --out build/t4/workers/current
```

The runner stages the [private bindings](../../../../TEZZ-OS/sdk/v1/os)
beside each entry point and builds for `tezzos-x86_64` with verification,
reproducible output and debug symbols. Each default and combined
(`--ir-opt=all --tezx-opt=all`) image runs in a new offline QEMU machine
with 1, 2 and 4 vCPUs. The default matrix contains 18 images and 54 boots.
Use repeatable `--case`, `--cpus` and `--seed` options to narrow or expand
the run. For example, `--case interleave --seed 91 --cpus 2` runs two boots.

| Fixture | Required observations |
| --- | --- |
| [Atomics](atomics.tn) | In eight rounds the parent and child hand off a 64-bit payload using atomic loads, stores and compare-exchange. Both increment the same counter by different amounts and check its old value. The child also exercises a fence and a failed compare-exchange. |
| [Lifecycle](lifecycle.tn) | Distinct TIDs, child restrictions, TLS isolation and reset, invalid deadlines, zero and timed join timeouts, wake, low-byte return, explicit finish, hard cancellation, stale IDs and eight create/join cycles. A second unjoined child returns `OS_AGAIN` and a ninth creation returns `OS_LIMIT`. |
| [Unavailable](unavailable.tn) | The SDK reports `OS_UNSUPPORTED` without a worker entry. The caller runs the computation inline. This tests a missing adapter on a VM with service table 1.1. |
| [Owners](owners.tn) | Each of eight children wraps a real console request in a local scoped handle, sleeps, then returns a cooperative cancellation error on wake. The drop callback discards the request once. The stale ID cannot be collected. |
| [Requests](requests.tn) | Output is copied on submit and delivered FIFO. Two uncollected requests fill the queue. A sibling collects the second first. Stale ID, cancel, short write and backpressure after 4,096 bytes are checked against the exact output. |
| [Shutdown](shutdown.tn) | Process exit drains a sleeping child and two uncollected requests. The kernel emits the result only after [resource accounting](../../../../TEZZ-OS/kernel/tezx_sdk.h) succeeds. |
| [Fault](fault.tn) | Integer division by zero in the worker terminates the process. The exception vector must be zero and the debug record must identify the worker division. |
| [Interleavings](interleave.tn) | Seeds 1729 and 65537 vary parent and child yields in eight rounds each. The trace must have one parent letter and its matching child letter in either order before each post-join dot. |

Every successful non-fault case exits with 42. The runner checks the guest
build ID and the existing [N4/N5 boot checks](../../../../TEZZ-OS/scratch/test_tezx_n4.py).
Each run retains images, symbols, serial logs and `report.json` under
`--out`. The report records digests, topology, results and observed traces.

## Scope

The [SDK launch](../../../../TEZZ-OS/kernel/tasks.c) runs on the boot CPU
before [secondary CPU startup](../../../../TEZZ-OS/kernel/main.tn).
The runner checks that ordering and waits for confirmation of the requested
online CPU count. On 2 and 4 vCPUs the kernel's later embedded tests exercise
secondary CPUs. The supplied app still has one execution CPU and at most
one child. Simultaneous application workers and multicore scaling remain
unverified.

[Service table 1.1](../../../../TEZZ-OS/docs/tezx/N5.md) offers asynchronous
console output only. The request fixture observes actual backpressure.
Blocking reads and device waits remain unavailable. The hard-cancel
and fault fixtures hold no user-owned resources requiring unwind.
Only cooperative exits exercise language-level cleanup.
