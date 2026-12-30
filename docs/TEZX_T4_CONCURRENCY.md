# T4 · Concurrency and async runtime

**21 December 2026 · Verified for the bounded x86-64 TEZX profile**

TEZX applications can now submit, suspend and join language tasks. A single
owner schedules continuations cooperatively. Hosted applications can run
workers simultaneously. The SDK guest has a separate kernel worker interface
with a one-child limit. These are three different execution models.

## Choosing an interface

| Need | Interface | Contract |
| --- | --- | --- |
| Suspend a TEZX call and resume it later | [Language tasks](../TEZZC/docs/LANGUAGE_CONCURRENCY.md) | One owner, eight slots, ready tasks rotate at suspension points |
| Collect related jobs in one scope | [core.task_group](../TEZZ/lib/core/task_group.tn) | One batch of up to eight integer jobs, cancellation on failure, automatic join on scope exit |
| Bound the work done during a UI tick | [core.concurrency](../TEZZ/tests/concurrency_t4/portable/README.md) | The caller advances explicit steps and owns the clock and GUI identity |
| Restart a failed step | [core.supervisor](ACTOR_RUNTIME.md) | A stable logical ID, fresh tickets and a finite retry budget |
| Exchange a shared integer | [core.atomic](../TEZZ/lib/core/atomic.tn) | Sequentially consistent 64-bit load, store, fetch-add, compare-exchange and fence |
| Run blocking work in parallel | [Hosted workers](../TEZZ/tests/concurrency_t4/hosted/README.md) | Requires a threaded host. TEZX rejects blocking offload |
| Exercise the SDK worker service | [Guest fixtures](../TEZZ/tests/concurrency_t4/guest/README.md) | One unjoined child, eight creations per process, no language scheduler in the same image |

### Scheduling and ownership

The compiler embeds [the provider](../TEZZC/runtime/tezx_tasks.tn) and links it
on demand. [Timer-only applications](TEZX_CLOCK_RECLAIM.md) avoid the full
pool when `sleep_ms` is their sole scheduler import. With cooperative tasks,
each of eight slots has a 64 KiB stack with alignment space and
a 4 KiB typed frame. Stacks and frames reserve 557,184 bytes of zero-initialized
storage in total, plus scheduler metadata. The compiler checks the task stack
on function entry. The stack-limit fixture expects the guest to stop with
status −1. This is a fatal limit and does not run application cleanup.

Submission copies value arguments. A pointer, including one inside a copied
value, still borrows its target. Join before that storage expires. The compiler
rejects transferring scoped owners and references into scoped storage.
Shared read-only data must stay alive and unchanged. Shared atomic words need
eight-byte alignment, writable storage and exclusively atomic access until
all participants finish.

* The owner dispatches at yield, wait, join, sleep and drain points. A CPU
  loop that never cooperates can stall every task on this owner. Timers use
  the monotonic clock and sleep until the next deadline when no work is ready.
* An observer can time out without consuming a result. A join claims it once.
  Cycles and stale tickets fail. Finished, uncollected tasks occupy slots on
  TEZX. The 64-cycle guest test checks fresh identities across slot reuse.
* Cancelling queued work skips its body. Running tasks must check cancellation
  and return normally to execute deferred and scoped cleanup. A parent waiting
  for a child stays suspended until the child unwinds. Raw cancellation returns
  −125. Typed cancellation returns `Err(-125)`. Invalid tickets return −1
  or the corresponding typed error.
* Shutdown closes admission and drains work. Cancellation shutdown requests
  cancellation first. Normal return from main also drains outstanding work
  and preserves main's result. This does not extend the lifetime of its locals.
* The compiler validates intrinsic signatures and reserves `__tz4_`. It rejects
  an async entry point and combining kernel worker creation with language
  scheduling, including scheduler calls in emitted root helpers. Kernel workers
  can still use standalone atomics.

### L3 scoped task groups

Keep a group on the owner of the event loop. Submit plain functions taking an
integer and returning `Result<int,int>`. Only apply their results to UI state
on the owner. The compiler rejects a group parameter on an async function.
The callback signature keeps UI pointers out of ordinary arguments. Code
accessing globals or using unsafe casts still needs a synchronization policy.
For a bounded computation, mark its declaration
[`@isolated`](../TEZZC/docs/LANGUAGE_CONCURRENCY.md#isolated-computations)
to reject both. Groups also accept ordinary callbacks that cooperate with
the scheduler and observe cancellation.

```tn
import "core.task_group"

@isolated
fn twice(value:int) -> Result<int,int>:
  ret Ok<int,int>(value * 2)

fn main() -> int:
  let jobs = core.task_group.open_group()
  let ticket = jobs.submit(twice,21)
  if ticket < 0: ret ticket
  let done = jobs.finish()
  if result_is_err(done): ret result_error(done)
  ret result_value(result_value(jobs.outcome(ticket)))
```

* `submit` returns a one-based ticket within this batch. Check every
  submission. The group has eight entries, and the underlying scheduler may
  have fewer free slots. A full batch returns `GROUP_FULL`. A failed provider
  submission returns `GROUP_UNAVAILABLE`. The group retains earlier jobs.
* The first `poll()` or `finish()` closes admission. Poll collects terminal
  children in ticket order without waiting on unfinished work. It returns
  true when all children are collected. On TEZX the owner must give the
  scheduler time between polls, for example with `task.yield()`. Use
  `finish()` for a blocking join or after the final poll. Repeated calls
  report the same count or error without repeating cleanup.
* The first observed child error requests sibling cancellation and remains
  the group error. When multiple failures are ready together the lowest
  ticket wins. `failed_ticket()` reports that child, or zero for owner
  cancellation and success. Check `outcome(ticket)` after collection for
  each individual result. Its outer `Result` reports invalid tickets,
  uncollected work and scheduler errors. Its inner `Result` preserves the
  callback's value or application error. An application can return `Err(-125)`
  and callers can still distinguish it from actual cancellation.
* Calling `cancel()` requests cancellation of pending work. Returning early
  from the scope also cancels and joins remaining children. The group checks
  for owner cancellation during submission, polling and joining. Running
  callbacks need to check `task.cancelled()` and return normally for cleanup.
  A noncooperative child can delay scope exit indefinitely.

[The guest fixture](../TEZZ/tests/concurrency_t4/tasks/group.tn) runs in
both modes of the integrated T4 suite below. It exercises queued work, a
sleeping child, parent cancellation, admission pressure, error order and
slot reuse. The [hosted test](../TEZZ/tests/concurrency_t4/hosted/group_parallel.tn)
uses a bounded atomic rendezvous without yielding to check distinct workers
when two or four are configured. It also checks disabled admission with
no workers. Both runners stage the current library from source and record
the group module hash. The following focused checks passed six SDK launches,
eight hosted executions and two expected compiler rejections on Windows
with an x64 compiler. Choose fresh output directories for repeat runs.

```powershell
$cc = "build/lang-integrated/TEZZC/tezzc.exe"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $cc --guest $vm --out build/l3-agent/sdk-final --guest-task group --guest-task cancel_join --guest-task stop
python -B TEZZ/tests/concurrency_t4/hosted/check.py --tezzc $cc --out build/l3-agent/hosted-final --case group_parallel --case group_capture --pin-cpus
```

The historical T4 totals below predate the L3 additions.

### Explicit pools and hosted workers

The portable pool provides bounded admission, futures, FIFO locks, latched
events, timeouts, cancellation, group draining and owner-only GUI dispatch.
Input, network, audio, background and GUI lanes track delay and lock hold in
caller ticks. Queue depth, task IDs and occupied storage are inspectable.
The supervisor owns managed joins. On retry exhaustion it reports the failure
and cleans up managed siblings in the same group.

Hosted admission defaults to 4,096 jobs, configurable from 1 to 1,048,576
through `TN_ASYNC_MAX_TASKS`. The worker cap is 256. `TN_ASYNC_DISABLE=1`
exercises a provider without threads. Completed handles still need collection.
Shutdown now joins all workers before releasing any worker queue. The pinned
four-worker reproducer crashed twice in 12 runs before the fix and finished
100 consecutive runs after it.

## Verification

| Gate | Observed result |
| --- | --- |
| Integrated T4 | 320 differential checks across PE, ELF and TEZX, 16 expected compiler rejections, 56 SDK app launches |
| SDK worker suite | 54 boots across 1, 2 and 4 vCPUs. 48 normal exits and six expected worker faults |
| Hosted suite | 562 executions, 30 expected compiler rejections, 23,040 seeded joins |
| Portable scheduling | 24 seeds, 48 ticks each, eight tasks, with deterministic ordering and cleanup fixtures |
| T1 and compiler | Optimizer correctness, backend checks with three trials, debug locations and three CTest checks passed |
| T2 | 1,344 ABI checks, C ABI, 100 expected loader rejections, ten provider checks, ten legacy images and 26 guest launches passed |
| T3 | 1,408 differential checks, 44 guest runs, 324 imports and 13 representative calls passed |

The 56 integrated launches comprise 19 task programs and nine portable cases,
each in two compiler modes. Tests cover aggregation, imported async functions,
cancellation during sleep and join, timeout observers, saturation, stack
exhaustion, detached shutdown and implicit drain. The separate SDK worker
suite includes 96 seeded rounds, atomic handoffs, TLS, worker limits, fault
reporting and console backpressure.

### Hosted stress observations

| Host | Executions | Max dispatch including yields (ms) | Max lock hold (ms) | Peak process bytes |
| --- | ---: | ---: | ---: | ---: |
| Windows ARM64 | 214 | 125.8374 | 36.8356 | 13,418,496 |
| Windows x64 translated | 214 | 31.0267 | 2.7097 | 20,631,552 |
| Linux x64 under QEMU | 134 | 18.744298 | 12.325599 | 21,184,512 |

These maxima include test overhead. Process memory can include the compiler
or emulator. The hosted runs use affinity to restrict execution to 1, 2 and
4 logical CPUs. The Linux runtime is a headless test build. The hosted suite
uses an actual blocked pipe, in-memory GUI surfaces and an isolated process
exit for worker death. The measurements do not establish Dell performance.

In the SDK, the supplied app runs on the boot CPU before secondary CPUs start.
The suite checks the configured CPU count during subsequent kernel tests.
Service table 1.1 supports asynchronous console output only. Application
multicore scaling, recovery inside a faulted process, asynchronous device
reads and physical hardware remain unverified.

## Reproduction and rollback

The working tree includes changes since base revisions `6f114ea6497e`
(TezzNative), `bf2ac5ff8516` (TEZZC) and `0c03d9f39f18` (TEZZ-OS).
The hosted runs preceded the final TEZX-specific compiler changes. The final
integrated and regression runs used these SHA-256 digests.

| Artifact | SHA-256 |
| --- | --- |
| x64 Release compiler | `0fa1aff4c50847b2dd9ba3b8da239f8ecfeac2fe950cea29857b0b5c4335d694` |
| SDK ISO | `1afdf35760fc0fd852bbd12c8ae7d29944635f0c8b5a0f691e98d1d020cb78f1` |

From the repository root, follow the [hosted build and test guide](../TEZZ/tests/concurrency_t4/hosted/README.md)
to stage the x64 compiler and both runtimes. Use the existing private SDK
ISO from the [guest guide](../TEZZ/tests/concurrency_t4/guest/README.md).
Use fresh output directories for repeat runs.

```powershell
$base = "build/t4/hosted/fixed"
$cc = "$base/TEZZC/tezzc.exe"
$rt = "build/t4/repro-rt"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
$env:TEZZ_SDK_ROOT = $PWD.Path
$env:TEZZ_SDK_DIR = $PWD.Path
$env:TEZZ_BUILD_CACHE = "0"
New-Item -ItemType Directory -Force -Path $rt
Copy-Item "$base/TEZZC/bin/tnrt.dll","$base/elf/libtnrt-native.so" -Destination $rt
python -B TEZZ/tests/concurrency_t4/check.py --tezzc $cc --guest $vm --runtime-dir $rt --out build/t4/repro-matrix --full
python -B TEZZ/tests/concurrency_t4/guest/run.py --tezzc $cc --guest $vm --out build/t4/repro-workers
```

Each runner writes a local `report.json`. The original outputs are under
`build/t4/final-matrix`, `build/t4/workers/final` and `build/t4/hosted`.
For regressions use [T1](TEZX_T1_OPTIMIZER.md#reproduction-and-rollback),
[T2](../TEZZ/tests/abi_t2/README.md) and [T3](../TEZZ/tests/core_t3/README.md).
To roll back, restore the T3 compiler, SDK modules, module pins and runtime
libraries together, then rebuild dependent apps. T4 changes no installed
OS image or disk format.

## T5 handoff

Keep one owner for each event loop and join all tasks that borrow buffers
before releasing them. Use the portable pool to inject delayed completions,
short I/O, cancellation and revoked grants. Keep blocking file and process
operations on a provider that explicitly supports them. Preserve the T4
no-thread and guest gates while introducing the T5 file, process and IPC
contracts. The Build 100 release decision remains on hold.
