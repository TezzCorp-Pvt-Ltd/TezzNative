# T10 source debugging, profiling and GUI inspection

[The trace tool](../../../../tools/tezx_trace.py) works offline. It uses the
private SDK image reader and `.tezdbg` validator. Keep the compiler's
`--tezdbg` output with its exact `.tezx` image. The image SHA-256 and build
ID must match the map. The guest event must match that build ID. Use traces
from a trusted run and trusted symbols. These checks identify the build
and cannot authenticate the origin of a recording.

## Capture the test cases

From the repository root on Windows, use a freshly built compiler, the
[T6 test runtime directory](../../network_t6/README.md#build-test-inputs),
Python with Pillow and assertions enabled, and QEMU x86-64. Use new output
directories. The [T7 capture](../../gui_t7/host/check.py) checks its images
against the reviewed references. The [T10 suite](check.py) needs only the
resulting `report.json` from that step. The inspection commands themselves
use the standard Python library and the SDK modules.

```powershell
$cc = "build/t10/compiler/TEZZC/tezzc.exe"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
$gui = "build/t10/replay-gui"
$out = "build/t10/replay-trace"
python -B TEZZ/tests/gui_t7/host/check.py --tezzc $cc --runtime-dir build/t6/rt --out $gui
python -B TEZZ/tests/developer_t10/trace/check.py --tezzc $cc --guest $vm --frames "$gui/report.json" --out $out
```

A passing run writes `$out/report.json`, `$out/inspector.html` and
`default` and `combined` folders for three guest workloads. The combined
build enables both `--ir-opt=all` and `--tezx-opt=all`. The suite also
tests mismatched symbols, invalid return addresses, incorrect build IDs,
out-of-order task clocks, truncated events, bad frame nesting, unpaired
allocation IDs, bad coordinates, privacy and overwrite refusal.

## Diagnose a fault

```powershell
$tool = "tools/tezx_trace.py"
$case = "$out/combined/fault"
python -B $tool fault --image "$case/app.tezx" --guest-result "$case/guest.json" --local
python -B $tool breakpoints --image "$case/app.tezx" --site lib/math/calc.tn:3 --local
$case = "$out/combined/nested"
python -B $tool fault --image "$case/app.tezx" --guest-result "$case/guest.json" --recorded --local
```

The `fault` input is the JSON result from `tezsdk.guest.run`. The
uninstrumented [division fixture](../../../../TEZZ-OS/scratch/test_tezx_n6_symbols.py)
traps on line 3 of `lib/math/calc.tn` in `quotient`. Its scalar map has
one executable range for that line. The optimized map has two because of
inlining. The tool returns every range for a breakpoint request and checks
the actual fault RVA against the matching half-open range. Startup and
alignment gaps have null source fields. Removed source lines have no
breakpoint. The console VM supplies a single fault PC. When an external
debugger also recorded `return_rvas`, list up to 63 of them in innermost
caller order. The resolver uses the final byte of each call to identify
its caller. The test exercises this optional input with a simulated
debugger capture.

The [nested workload](nested.tn) records real guest frame entries.
`--recorded` resolves the fault to `divide` line 7, then `run_job` line 10
and `app_main` line 15. Caller lines are the entry probes. Their machine
RVAs remain null. An ambiguous active task or disagreement between the
innermost probe and the machine fault fails the command. The console VM
does not support hardware breakpoints or live stepping.

## Inspect recorded tasks

```powershell
$case = "$out/combined/profile"
python -B $tool profile --image "$case/app.tezx" --guest-result "$case/guest.json" --local
python -B $tool profile --image "$case/app.tezx" --guest-result "$case/guest.json" --stop-at 8 --local
```

The [workload](workload.tn) uses the guest's real thread create and join
calls. Replay pauses at the first recorded entry on the selected line in
`main.tn`. The line 8 breakpoint shows `allocate` inside `app_main`.
Each of the two tasks allocates 96 bytes from an arena. The parent records
a reset. The worker deliberately omits a release. The expected report has
192 bytes allocated, a peak of 96 and one unmatched 96-byte reservation.
This demonstrates the tracking contract. The worker's stack storage is
reclaimed on exit. An unmatched event is a potential leak in the recorded
ownership protocol. A trace ending in a fault or stopped at a breakpoint
shows outstanding records and leaves `leak_bytes` null.

To instrument another developer console program, copy [probe.tn](probe.tn)
beside `main.tn` and import `"./probe"`. The SDK also carries `tools/probe.tn`.
Use only in a private debug build with services 1.1 and a valid console
grant. Check the boolean result of every `probe.record`. Stop on a failed
write. The probe owns the output stream. Do not mix ordinary logging into
it. Each record holds six little-endian 64-bit integers. Up to 85 complete
records fit the 4,096-byte stream. The record fields are magic `0x315A54`,
monotonic nanoseconds, task ID, event kind, local ID and byte count.

| Event | Local ID | Byte count |
| --- | --- | --- |
| `TRACE_ENTER`, `TRACE_EXIT` | Source line of the entry probe in `main.tn` for both events | 0 |
| `TRACE_ALLOC` | Positive ID unique among live reservations of that task | Positive size |
| `TRACE_FREE` | Same ID in the same task | 0 |
| `TRACE_WAIT`, `TRACE_RESUME` | 0 | 0 |

Keep the entry line synchronized when editing the file. Use one allocation
ID per live reservation. Log release only after the allocator succeeds.
Mark waits immediately around blocking work. The timeline shows observed
probe order with task IDs replaced by ordinals and time relative to the
first event. Time between probes contributes to the active top frame's
`self_ns` and each active frame's `inclusive_ns`, except explicit wait
intervals. These are instrumented wall-clock durations. They include
measurement overhead and can count preemption. Two probes can share one
guest clock tick. Kernel context switches, unrelated tasks and unmarked
allocations are outside the observation boundary.

## Inspect a GUI capture

```powershell
python -B $tool frames --report "$gui/report.json" --budget-ns 16666667 --html "$out/custom.html"
```

Open the generated file locally. Expand a frame for its bounds diagram,
node table, focus state, damaged area, input-to-submit and
submit-to-offscreen times. The inspector flags clipped or empty bounds and
frames exceeding the supplied total time budget. The T7 report covers
16 trees across four views, two steps and two compiler modes. These are
offscreen timings. Physical presentation needs a separate measurement.
The HTML contains no scripts or external resources and requires a new path.

## Share results carefully

Default CLI output preserves build IDs, line numbers, relative addresses,
numeric measurements and standard entry names. Other symbols are replaced
with aliases. The inspector strips account labels, text, host paths, view
names and custom identifiers. Keep raw guest JSON, maps, captures and
`--local` output private. They can contain application data and credentials.
Review the redacted result for sensitive numeric fields before sharing.
