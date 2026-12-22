# Portable cooperative pool

[core.concurrency](../../../lib/core/concurrency.tn) runs bounded, explicit
continuations on one event-loop owner. It needs no allocator, clock service
or thread support. The five programs here each exit with 42 and no output.

```tn
import "core.concurrency"

fn double(f:WorkFrame) -> WorkStep:
  if f.pc == 0: ret WorkStep{op:STEP_YIELD,pc:1,value:f.input}
  ret WorkStep{op:STEP_RETURN,value:f.value * 2}

fn main() -> int:
  let opened = core.concurrency.open_pool(1,0)
  if result_is_err(opened): ret 1
  let pool = result_value(move(opened))
  let id = pool.submit(LANE_BACKGROUND,0,21,double)
  if id <= 0: ret 2
  if pool.run_one() != id || pool.run_one() != id: ret 3
  let result = pool.join(id)
  if result_is_err(result): ret 4
  ret result_value(result)
```

## Owner and scheduling

Pass a positive GUI owner ID and zero native threads to `open_pool`.
Requesting threads returns `POOL_NO_THREADS`. Keep all calls on one owner,
including provider notifications. The host adapter must verify the caller's
identity before passing it to `dispatch_gui`. The pool can compare IDs but
cannot establish OS thread identity. These tests run without a window.

`submit(lane, group, input, step)` copies an integer input. The positive ID
identifies the future within this pool. Keep IDs with the pool that issued
them. All eight slots can be occupied by ready, waiting or finished work.
On `POOL_FULL` the caller retains responsibility for the rejected input.
Join completed tasks to make room. IDs increase without wrapping.

`run_one()` dispatches the oldest ready input, network, audio or background
task. Only `dispatch_gui(caller)` dispatches GUI work. Both return the task ID,
zero when idle or a negative error. Each callback receives a copied frame
with `id`, `input`, `pc`, `value` and `signal`. The last three start at zero.
Return a step with the next `pc` and `value`. Each ready continuation goes to
the tail, even after immediate lock acquisition or a pre-signalled event.

| Operation | Effect |
| --- | --- |
| `STEP_YIELD` | Resume on a later turn. |
| `STEP_WAIT` | Wait for manual-reset event `key` in 1–4. The next frame gets the signalled integer in `signal`. |
| `STEP_LOCK` | Acquire a positive lock key. Each task may hold one lock. Waiters receive it in FIFO order. |
| `STEP_UNLOCK` | Release the indicated lock. Wrong ownership or nested acquisition fails with `POOL_INVALID`. |
| `STEP_RETURN` | Complete with the integer `value`. |
| `STEP_FAIL` | Complete with a positive application error in `value`. Negative codes are reserved for the pool. |

Call `advance(now)` with nondecreasing ticks from the owner, starting at zero.
For event and lock operations, `timeout` of -1 waits indefinitely, 0 polls,
and a positive value sets a relative deadline. Overflow is rejected.
Advancing to a deadline completes the wait with `POOL_TIMEOUT`, including
when a held lock is released on the same advance. `signal(key,value)` wakes
all current waiters and latches the value for future waits. `reset(key)`
clears the latch. Already woken frames keep their copy.

## Completion and ownership

- `status(id)` observes the phase. `join(id)` returns `Err(POOL_PENDING)` while
  work remains. A terminal join consumes the success or error once.
  An unknown or consumed ID returns `POOL_INVALID`.
- Supply a nonnegative group to `submit`. `group_pending(group)` counts
  unfinished members. `cancel_group(group)` cancels them together. Each
  result still has its own join.
- Between turns, `cancel(id)` cancels a task. `interrupt(id,error)` accepts
  a positive provider error, `POOL_WORKER_LOST`, `POOL_TIMEOUT` or
  `POOL_CANCELLED`. Either call returns 1 on transition or 0 if finished.
  `shutdown()` closes admission, cancels unfinished tasks and preserves
  terminal results for joining. Dropping the scoped pool invokes shutdown.
- `submit_with_cleanup(lane,group,input,step,cleanup)` calls
  `cleanup(frame,error)` once on each accepted task's terminal transition,
  after lock release. Zero indicates success. Use owner-local records keyed
  by integers for resources. Never encode pointers or borrows as inputs.
  Keep callbacks bounded and synchronous. Mutating calls during a callback
  return `POOL_BUSY`. Blocking calls stall the owner. Traps that abort the
  process cannot run cleanup.

`metrics(lane)` snapshots the current and peak ready queue depth, turn
count, last task ID, longest ready-to-dispatch delay, longest completed
lock hold, and current and peak bytes in occupied slots. Time is in owner
ticks. Bytes include unjoined results and exclude fixed pool overhead and
application storage. The pool itself occupies `sizeof(WorkPool)` bytes.

## Supervised workers

[core.supervisor](../../../lib/core/supervisor.tn) adds a single-owner
supervisor with its own pool. Open it with `open_supervisor(gui_owner)`.
Call `start(spec)` with a `WorkerSpec` containing the lane, group, copied
input, restart policy, restart limit, step function and cleanup function.
The initial ticket is the worker's stable logical ID. Pump `manager.pool`
as usual and use `manager.poll(id)` to collect a `WorkerNotice`. Leave joins
of managed futures to the supervisor.

The policy numbers match [actor.mark_failed](../../../lib/actor.tn).
`RESTART_NEVER` and `RESTART_TEMPORARY` stop on failure.
`RESTART_PERMANENT` and `RESTART_TRANSIENT` retry failures up to
`max_restarts`. A negative limit counts as zero. A successful task and an
explicit cancellation both finish supervision. This adapter has no mailbox.

- A pending notice identifies the current ticket. Use that ticket to report
  provider loss through `manager.pool.interrupt(ticket,POOL_WORKER_LOST)`.
- On restart, the supervisor joins the failed attempt before resubmission.
  The replacement starts from the initial input with cleared continuation
  state. The notice retains the logical ID and failure, increments the restart
  count and supplies a fresh ticket. Each attempt has its own cleanup.
- A success, stop or escalation notice consumes the logical ID. Exhaustion
  or failed readmission escalates the original error to the caller and stops
  the other managed workers in that group. `stop(id)` and `stop_group(group)`
  explicitly cancel and join workers, discarding any completed results.

## Coverage

| Program | Checks |
| --- | --- |
| [lifecycle.tn](lifecycle.tn) | Threadless fallback, saturation, fairness, 64 reuse cycles, groups, errors, interrupted cleanup and owner drop |
| [waits.tn](waits.tn) | Deadline ties, lock handoff, provider loss, blocked reads, event broadcast, cancellation and overflow |
| [lanes.tn](lanes.tn) | Exact independent lane counters, GUI owner checks and progress during a network wait |
| [interleavings.tn](interleavings.tn) | Seeds 1–24, eight tasks and 48 randomized actions per trial, checking mutual exclusion, outcomes, cleanup and final counters |
| [supervision.tn](supervision.tn) | Actor policy compatibility, retry at capacity, stable identity, escalation, group cleanup and independent progress |

The owner simulates device readiness and worker loss through event and
interrupt calls. These fixtures exercise cooperative scheduling. Native
parallelism, provider threads and real device I/O require separate tests.
