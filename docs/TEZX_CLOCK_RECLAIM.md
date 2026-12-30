# TEZX scheduler · Timer precision and memory reuse

30 December 2026 · L3 and L4 follow-up · Isolated r14 compiler tests

## What changed

1. The [shared clock](../TEZZC/runtime/tezx_clock.tn) retains absolute nanoseconds from service 3. Deadline addition saturates at the largest signed timestamp. Only the final service 9 sleep rounds up to integer milliseconds. Requests are capped at one second per wake. The owner compares absolute deadlines again after returning, so early kernel wakes do not complete a sleep prematurely.
2. The [link step](../TEZZC/src/main.c) selects the [timer-only profile](../TEZZC/runtime/tezx_sleep.tn) when every scheduler call emitted by the program resolves to `sleep_ms`. The single-owner entry rule remains in effect. Unused task helpers that survive lowering can still require the full pool.
3. The [task runtime](../TEZZC/runtime/tezx_tasks.tn) releases slot metadata and clears the occupied words of the typed frame after successful collection or completion of detached work. The owner handles cancellation of queued detached work at the same release point. Completion alone preserves an uncollected result. Each admission gets a fresh ticket. A stale ticket cannot refer to the next occupant.

The full provider still reserves eight 64 KiB stacks plus alignment and eight 4 KiB frames. Tracking frame length costs eight bytes per slot including the owner, 72 bytes in total. Reuse does not return physical pages to the kernel or scrub the entire continuation stack. Earlier [r13 timer observations](L14_R13.md) remain relevant to platforms with coarse clocks.

## Isolated measurements

The values below are TEZX virtual image spans in bytes from the SDK image reader, including page alignment. The r13 compiler came from the final private ZIP. The candidate used the same test sources, r13 library and offline VM. Default and combined modes used the same target and verification flags. Combined enables both IR and TEZX optimizations.

| Program | r13 default | r14 default | r13 combined | r14 combined |
|---|---:|---:|---:|---:|
| [Clock only](../TEZZ/tests/concurrency_t4/tasks/clock_only.tn) | 589,824 | 8,192 | 577,536 | 8,192 |
| [Task timer](../TEZZ/tests/concurrency_t4/tasks/timer.tn) | 593,920 | 598,016 | 577,536 | 577,536 |
| [Frame reuse](../TEZZ/tests/concurrency_t4/tasks/reclaim.tn) | 593,920 | 598,016 | 577,536 | 581,632 |

Clock-only writable data fell from 558,232 bytes to eight bytes. Code growth in some full-provider programs crossed a 4 KiB boundary. Neither column measures process RSS.

The isolated test run covered 26 workloads in two compiler modes. All 52 VM launches passed. The reuse fixture alternates 24 generations of wide typed results, queued cancellation and raw detached work. The [synthetic clock](../TEZZ/tests/concurrency_t4/support/provider_clock.tn) exercises an interval crossing a millisecond boundary by one nanosecond, exact expiration, ceiling conversion, a long interval and overflow saturation. Its inputs substitute for the clock service. The other guest tests use the real provider.

Ten default and ten combined repeats of the timer case returned 42. Ten additional combined diagnostic launches omitted the explicit initial yield and also returned 42. In five clock probes, all 40 sampled wake timestamps were multiples of one millisecond. This does not establish a high-resolution hardware clock, a strict one-millisecond scheduling guarantee or a production latency percentile.

## How to repeat

Use a freshly built compiler and the offline guest. Keep the output directory new. The standard T4 gate includes these cases. For a focused check run the following in PowerShell.

~~~powershell
$kit = $env:TEZZ_SDK_ROOT
python -B TEZZ/tests/concurrency_t4/check.py --tezzc "$kit/bin/tezzc.exe" --guest "$kit/bin/sdk.iso" --out build/clock-repeat --guest-task clock_only --guest-task provider_clock --guest-task timer --guest-task wait_chain --guest-task reclaim --guest-task slots --guest-task detach --guest-task cancel --guest-task stale_wait
~~~

For each `tasks/<name>/<mode>.tezx`, run `python TEZZ-OS/tools/tezsdk/image.py <path>` and compare `image_bytes`. The isolated measurement files are in `build/lang-timers14/` under `size.json`, `focused/report.json` and `repeats.json`.

## TEZZOS work still open

- Measure service 3 resolution on the Dell and in each production timer mode. Record requested interval, actual elapsed time, dispatch delay, p95 and worst wake under CPU, I/O and media load. A coarse source still hides fractions of a tick. Consider an absolute high-resolution sleep service if measurements justify it.
- Verify termination and cancellation of real apps with blocked providers. Track reserved versus committed pages, memory returned at process exit and peak stack use. Test repeated large results alongside multiwindow activity.
- Profile task-only images before changing the full pool. Any demand-backed stack design needs guard pages, bounded admission, safe deferred cleanup and an owner-controlled release after the final switch. Retain mixed worker rejection until a multi-owner ABI is proven.
