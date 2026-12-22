# T4 hosted concurrency checks

Run [check.py](check.py) from the checkout with Python 3 and a matching
compiler and runtime. The script stages the SDK in a fresh output folder,
disables compiler caching, and writes hashes, diagnostics, exit codes, timing
and memory samples to `report.json`. Each launch owns its scheduler.

## Reproduce the x64 checks

On Windows ARM64, stage an x64 compiler as in the
[T3 build instructions](../../core_t3/README.md#cross-building-on-windows-arm64).
Use `build/t4/hosted/fixed` as the staging directory in place of
`build/t3/host`. Run the following in PowerShell.

```powershell
$base = "build/t4/hosted/fixed"
$cc = "$base/TEZZC/tezzc.exe"
$tests = "TEZZ/tests/concurrency_t4/hosted"
cmake --build "$base/win" --config Release --target tezzc async_runtime_smoke --parallel 5
ctest --test-dir "$base/win" -C Release -R '^async_' --output-on-failure
python -B "$tests/check.py" --tezzc $cc --out "$base/windows" --pin-cpus --shutdown-repeats 16
wsl.exe -e bash "$tests/build_elf.sh" $base
python -B "$tests/check.py" --tezzc $cc --out "$base/linux" --target linux --native-only --runtime-dir "$base/elf" --pin-cpus --shutdown-repeats 16
```

[build_elf.sh](build_elf.sh) needs the x86-64 GNU cross-compiler. It links
the runtime sources with a restricted export list and headless GUI support
for these tests only. The Windows runner uses WSL, QEMU user mode,
`/usr/x86_64-linux-gnu`, GNU time, timeout and taskset to execute ELF images.
This run does not qualify a complete Linux SDK or a display server.

* With a Windows ARM64 build, run
  `python -B "$tests/check.py" --tezzc build/t4/ms/TEZZC/tezzc.exe --out build/t4/hosted/arm64/reports --target arm64 --pin-cpus --shutdown-repeats 16`.
  The recorded run used a copy of these binaries in `build/t4/hosted/arm64`.
  The default Windows target is `x86_64`. Use `--runtime-dir` if the runtime
  is outside the compiler directory and its `bin` subdirectory.
* Each native case uses the default optimizer and `--ir-opt=all`. Six local
  programs also run in the host compiler's bytecode and IR interpreters.
  `--native-only` omits both interpreters.
* `--case admission` selects a single fixture. `--shutdown-repeats 16` runs its
  four-worker variant 16 times per mode to exercise the shutdown race.
* `--pin-cpus` restricts each run to as many logical CPUs as coroutine workers.
  The disabled-pool probe gets one CPU. The recorded host had 12 logical CPUs.
  This controls process affinity only. It does not establish hardware scaling
  or the capabilities of the TEZX guest.

## Test oracles

| Fixture | Pass condition |
| --- | --- |
| [admission](admission.tn) | One, two or four distinct workers stay occupied without yielding. Exactly eight additional tasks queue. Excess typed, raw and blocking submissions fail. One cancelled callback never runs. Capacity returns after join. The disabled pool starts no jobs. |
| [resume](resume.tn) | Cancellation across yield, sleep, timed child wait and child await preserves task and worker identity. The child closes before its borrow ends. Deferred cleanup and two moved owners produce the exact sequence 231. Task and domain errors remain distinct. |
| [interleave](interleave.tn) | Seeds 7, 20261221 and 2147483646 vary yield counts, lock contention and join order. Each run publishes 256 tickets in batches of 16. Every participant observes its neighbour's ticket, the protected sum is 136 per batch, and task IDs increase in submission order. |
| [atomic edges](atomic_edges.tn) | Null and misaligned operations fail without writes. Compare-exchange returns the previous value, including −1. Addition wraps at the signed limit. [An unsafe call](unsafe_access.tn) outside an unsafe block fails compilation. |
| [blocked](blocked.tn) | A pipe read occupies the sole blocking worker while a coroutine finishes. Running cancellation waits for the first byte. The skipped read leaves the second byte for the next task. |
| [gui](gui.tn) | An in-memory window receives one completed job on its owner loop. Cancelling the other job prevents delivery. Both contexts release once. |
| [worker exit](worker_exit.tn) | A worker exits a disposable process with status 73. The parent sees that status and can start another process. Forced thread termination and in-process recovery from native crashes remain unsupported. |

The runner also checks the existing actor mailbox and handler restart tests,
compiler-generated tasks, futures, recursive waits, local socket readiness,
shutdown cancellation, scoped cleanup, contention and four T3 borrow
diagnostics. CTest separately exercises native concurrent initialization,
drain escalation and a blocked asynchronous file request.

## Hosted limits and measurements

Set `TN_ASYNC_THREADS` to select a worker count up to 256. The default is the
host CPU count up to that cap. `TN_ASYNC_DISABLE=1` disables submission,
including offload. `TN_ASYNC_MAX_TASKS` accepts 1 through 1,048,576 and
defaults to 4,096. An invalid nonempty limit prevents initialization.
The limit includes queued tasks, running jobs, suspended coroutines and
blocking jobs. A job returns its slot before completion wakes its owner.
Completed handles and typed result storage still require their usual join
or detach. A scheduler slot limit is separate from a byte budget.

The [atomic module](../../../lib/core/atomic.tn) provides sequentially
consistent 64-bit operations and a full fence. Keep each shared word alive,
writable, eight-byte aligned and accessed only through atomics until all
participants have joined. Shared immutable inputs must remain live and
unchanged. Pointer arguments remain borrowed. Copying a pointer transfers
no ownership. A positive current ID identifies an admitted task. The worker
index identifies a coroutine worker and is −1 outside that pool.

The stress fixture records maximum delay from submission through injected
yields, time inside the protected section, maximum sampled queue depth and
last task ID. Windows peak working set covers the entire process, including
the compiler for VM runs. The WSL peak RSS includes QEMU. Elapsed times
include startup. Use these observations for regression diagnosis.
