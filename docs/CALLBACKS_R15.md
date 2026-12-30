# TezzNative r15 · Worker boundaries and callback dispatch

## What changed

The compiler rejects five previously accepted task shapes. Each was compiled against r14 first. Direct calls continue to enforce the original synchronous borrow contracts.

| Case under TEZZ/tests/concurrency_t4/hosted | What the check protects |
|---|---|
| [Indirect argument](../TEZZ/tests/concurrency_t4/hosted/isolated_indirect_argument.tn) | A plain callback signature erases its target's pointer lifetime |
| [Indirect result](../TEZZ/tests/concurrency_t4/hosted/isolated_indirect_result.tn) | A callback cannot publish a pointer-bearing result through offload |
| [Captured request](../TEZZ/tests/concurrency_t4/hosted/isolated_indirect_capture.tn) | The hidden environment is also a worker argument |
| [Forwarded task input](../TEZZ/tests/concurrency_t4/hosted/isolated_indirect_forward.tn) | A direct task cannot send caller-owned pointer data through a helper to an unknown callback |
| [Virtual override](../TEZZ/tests/concurrency_t4/hosted/isolated_indirect_virtual.tn) | A base worker dispatch checks methods overriding the selected slot |

Use a [value snapshot](../TEZZ/tests/concurrency_t4/hosted/indirect_snapshot.tn) for erased callbacks. This conservative rule also rejects some safe targets when their pointer contract cannot be established. The compiler distinguishes built-in operations from a dynamically dispatched function. It does not verify foreign retention, forged raw pointers or every effect on shared global state. Use [isolated functions](../TEZZC/docs/LANGUAGE_CONCURRENCY.md) for pure background work.

## Dispatch optimization

A local non-owning closure produced by `bind` can take a direct call route when all uses invoke that exact binding. A later mutation in the loop or taking its address clears the proof for earlier calls too. The [portable guard](../TEZZ/tests/concurrency_t4/portable/bound_calls.tn) verifies lexical shadowing, value snapshots, reassignment after a call and mutation through a pointer. The two mutable targets keep indirect dispatch.

The [scalar workload](../benchmarks/swift_parity/callbacks.tn) inlines its callback. The [virtual-list workload](../benchmarks/gui/row_layout/layout.tn) calls its aggregate callback directly and avoids the caller's extra 24-byte copy for each of 640,000 row calculations. The callee still receives its own by-value capture. These observations describe the IR. Compare end-to-end timing separately with the [matched benchmark](SWIFT_BENCHMARK.md).

## Focused checks

From the repository root on Windows with a matching x64 kit, run the following commands. Use fresh output directories.

~~~powershell
python -B benchmarks/swift_parity/check_callbacks.py --sdk $kit
python -B TEZZ/tests/concurrency_t4/hosted/check.py --tezzc "$kit/bin/tezzc.exe" --runtime-dir "$kit/bin" --pin-cpus --out build/r15-hosted
python -B TEZZ/tests/concurrency_t4/check.py --tezzc "$kit/bin/tezzc.exe" --runtime-dir $runtimePair --guest "$kit/bin/sdk.iso" --out build/r15-guest
~~~

The cross-target harness also needs the Linux x64 runtime beside the Windows DLL in `$runtimePair`. The isolated compiler run verified 80 guest compiler rejections, 11 cross-target checks and two actual guest launches for the portable guard. A separate Windows run checked the five rejection fixtures, the snapshot and the reactor suspension regression with 12 successful executions and 10 expected rejections. Both the virtual offload and closure-lifetime regression programs passed with IR optimizations disabled and enabled. The [dispatch harness](../benchmarks/swift_parity/check_callbacks.py) passed three IR inspections and nine Windows executions. An initial full guest run expired on the glass provider case. Both modes passed an isolated rerun at the original timeout.
