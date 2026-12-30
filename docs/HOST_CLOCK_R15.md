# Hosted scheduler r15 · Timer waits and page reclamation

30 December 2026 · Windows x64 and Linux ARM64 host runtime · TEZZOS adoption pending

## What changed

- The [host runtime](../TEZZC/src/tnrt.c) computes signed, saturating deadlines in monotonic nanoseconds and verifies the deadline again after each scheduler wake. Windows reads QueryPerformanceCounter. Linux reads CLOCK_MONOTONIC. The public sleep unit remains milliseconds.
- Windows foreground waits pump bounded batches of messages and use a high-resolution waitable timer when supported. The timer-only reactor waits for either a deadline or a scheduler notification, including cancellation and newly admitted work. No machine-wide timer period changes. A mixed Windows socket and timer batch still uses WSAPoll to preserve readiness semantics. Its timeout rounds up to milliseconds. The fallback also applies when high-resolution timers cannot be created.
- Linux timer and socket batches share ppoll with a relative timespec derived from the absolute deadline. Interrupted direct sleeps recalculate the remaining interval. Non-coroutine Linux joins still use a real-time condition variable. A future pass must change the condition variable and both wait sites together before relying on that path across wall-clock adjustments.
- Hosted typed frames of at least 65,536 payload bytes try a private mapping. Windows uses VirtualAlloc and VirtualFree with MEM_RELEASE. Linux uses anonymous mmap and munmap. The last reference releases the mapping after result transfer or failed submission. A completed task with a live ticket retains its result until collection. Small frames and mapping failures use the normal heap. Coroutine stacks already have separate owner-side destruction.

## Isolated observations

The [raw data and runtime hashes](../benchmarks/gui/clock_r15.json) compare r14 with the isolated r15 runtime candidate. The Windows x64 DLL ran on an ARM64 Windows workstation. Linux ARM64 ran under WSL. Each row contains 32 samples per runtime with one warm-up task before measurement. Task timing includes scheduling and collection. Processes were run sequentially without a fixed CPU frequency or controlled background load. Results are indicative rather than latency guarantees.

| Host and path | Requested | r14 median | r15 median | r15 p95 |
|---|---:|---:|---:|---:|
| Windows caller | 1 ms | 16.563 ms | 1.324 ms | 1.582 ms |
| Windows task | 1 ms | 16.565 ms | 1.485 ms | 1.698 ms |
| Windows caller | 4 ms | 16.553 ms | 4.249 ms | 4.537 ms |
| Windows task | 4 ms | 16.546 ms | 4.462 ms | 4.677 ms |
| WSL caller | 1 ms | 1.127 ms | 1.080 ms | 1.122 ms |
| WSL task | 1 ms | 1.818 ms | 1.735 ms | 1.845 ms |
| WSL caller | 4 ms | 4.141 ms | 4.105 ms | 4.206 ms |
| WSL task | 4 ms | 4.825 ms | 4.783 ms | 5.003 ms |

The Linux baseline returned early four times across its 64 task samples. Neither candidate returned early in the measured groups. Both passed eight rounds of interrupting a long wait with a shorter one followed by cancellation. A Windows x64 run using the r14 compiler and r15 candidate runtime passed 64 focused hosted executions and two expected rejections, including reactor suspension, UDP readiness and interleaving. The [generated 64 KiB task](../TEZZ/tests/concurrency_t4/support/host_frame_64k.tn) also passed the two x64 build modes with this pairing.

The [frame test](../TEZZ/tests/concurrency_t4/host_clock.py) writes all bytes of 64 KiB, 64 KiB plus one byte and 1 MiB payloads. Half of the cases simulate failed task admission. The rest verify that results survive completion until the first join, then reject a second join. VirtualQuery observed free address ranges at both ends of 24 of 24 released Windows frames, up from 8 of 24. Linux /proc/self/maps observed both ends unmapped in 24 of 24 cases, up from zero. A heap can keep a region mapped while reusing its memory. These counts demonstrate returned mappings rather than total system RAM, a fixed RSS reduction or a leak in the earlier allocator.

## Repeat

Run one fresh process per runtime with assertions enabled. Add the baseline flag only for an older comparison runtime. Use a distinct output file each time. The script invokes the runtime ABI directly and supports Windows x64 and Linux ARM64. The Linux x64 runtime uses a different calling convention from Python ctypes.

~~~powershell
python -B TEZZ/tests/concurrency_t4/host_clock.py "$env:TEZZ_SDK_ROOT/bin/tnrt.dll" build/host-clock-r15.json
~~~

~~~sh
python3 -B TEZZ/tests/concurrency_t4/host_clock.py /path/to/libtnrt-native.so build/host-clock-linux-r15.json
~~~

## TEZZOS integration work

The [portable TEZX timer](TEZX_CLOCK_RECLAIM.md) still receives service 3 timestamps and can request only whole milliseconds from service 9. The guest typed frame limit remains 4 KiB. Neither a hosted timer nor a hosted virtual memory API can release the static TEZX application stack pool. Measure native clock resolution, dispatch delay and committed pages on the Dell separately. Before adding a page-return service, define mapping ownership, guard pages and owner-side release after switching off a completed stack. Preserve the existing fixed pool until the new contract passes cancellation, shutdown and low-memory tests.
