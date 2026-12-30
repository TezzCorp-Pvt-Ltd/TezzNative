# L13 · Presentation and offscreen acceleration

## r17 prepared full windows

The [r17 comparison](L14_R17.md) separates control damage, background changes and presentation. Use `gui.hostglass.prepare_frame` when controls repaint more often than the material. Feed the returned damage to the paint and present calls. The [desktop observer](../benchmarks/gui/window_feedback.py) verifies the changed marker after the compositor advances.

## r13 runtime integration

The [Windows gallery](../TEZZ/examples/dx/gallery_window.tn) uses the [host adapter](../TEZZ/lib/gui/hostglass.tn) for large backdrop refreshes and the portable tile renderer for local movement. The [driver contract](../TEZZC/docs/HOSTED_GLASS.md) covers buffer ownership, readback and teardown. The [r13 report](L14_R13.md) separates cold device startup, warm material preparation and key-to-paint acknowledgement. The [porting checklist](TEZZOS_PORTING.md) describes the TEZX work. Earlier standalone shader measurements below use a separate test harness.

## Portable presentation

[gui.acceleration](../TEZZ/lib/gui/acceleration.tn) keeps the UI model, backing pixels and device handles with the caller. Configure a presenter with the actual XRGB pitch, byte budget, hardware availability and extra provider allocation. Retain its returned generation. Present completed frames with increasing serial numbers and the same generation. A resize or device reprobe requires configuring again.

The synchronous callback receives the requested hardware mode, dimensions, timing sample and caller context. Return 1 for hardware completion, 0 for completed software presentation, or a negative error if presentation failed. A failed hardware submission triggers one software retry against the same caller-owned pixels. If the callback already completed in software, the presenter avoids a duplicate submission. The provider owns device cleanup. Use `inspect` for the counters and reported upload and submit times in microseconds.

## Hardware pixel check

[run.py](../benchmarks/gui/acceleration/run.py) builds a TezzNative x64 [CPU reference](../benchmarks/gui/acceleration/reference.tn) from the checkout's SDK libraries and an independent [Direct3D 11 benchmark](../benchmarks/gui/acceleration/d3d11.cpp). On Windows, use Python 3, an x64 TEZZC and matching tnrt.dll, CMake and Visual Studio with C++ and the Windows SDK. From the repository root, adjust the compiler and runtime paths to your build.

```powershell
python -B benchmarks/gui/acceleration/run.py --tezzc build/lang-scene/TEZZC/tezzc.exe --runtime-dir build/lang-scene --require-gpu
```

Use `--cpu-only` to check the software renderer and frame hash without CMake or a GPU. With neither switch, an unavailable hardware adapter is recorded separately. The D3D11 test requires feature level 11.0 and excludes software adapters. Compile, render and comparison errors fail the run. A fresh directory under `build/lang-acceleration` contains `report.json`, raw frame data and executables.

Both implementations render a 1366 × 768 XRGB frame containing three overlapping and clipped rectangles across tile boundaries. The CPU runs the real 64 × 64 tile renderer. The GPU uploads a 96-byte scene and blends each pixel in a compute shader with identical integer rounding. One warmup precedes twelve timed frames. The runner checks the CPU frame hash and compares all 1,049,088 pixels of each GPU frame to that reference.

| Windows ARM64, x64 processes, Qualcomm Adreno X1-85 | Median wall time in one run | Explicit buffer payload |
| --- | ---: | ---: |
| TezzNative CPU configure, render and submit | 24.404 ms | 4,214,920 bytes |
| D3D11 scene upload, dispatch, copy and synchronous read map | 1.528 ms | 8,392,800 bytes |

CPU payload includes the frame and tile surface. GPU payload includes output, staging and scene buffers. These counts exclude runtime and driver overhead, allocation padding and the comparison copy. Adapter memory fields in the report describe device capacity. Timing excludes initialization, compilation, file I/O and comparisons.

This is a fixed offscreen workload under Windows x64 emulation. The host shader is an independent comparison and does not implement a live window backend for the portable presenter. Physical display latency, OS compositing, physical device loss, Dell performance and TEZZOS GPU drivers remain unmeasured.

The [gallery window](../TEZZ/examples/dx/gallery_window.tn) uses the existing hosted framebuffer backend for real presentation. Its extra byte allowance estimates two XRGB buffers. The provider budget is an admission check on declared payload, and excludes opaque driver allocations. The [batch regression](../TEZZ/tests/regression/libraries/gallery_batch.tn) reuses the same padded framebuffer after a simulated device failure. The [presenter test](../TEZZ/tests/regression/libraries/acceleration.tn) checks rejection of stale submissions, low memory, missing devices, reentrancy, failed software retry and focus retention.
