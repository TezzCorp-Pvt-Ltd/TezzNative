# Workspace rendering benchmark

## Glass and retained backgrounds

On Windows use a matching x64 compiler and runtime. The [gallery runner](gallery.py) stages the working library in its own directory. Set `$bin` to the extracted development kit’s bin directory.

~~~powershell
python -B benchmarks/gui/gallery.py --tezzc "$bin/tezzc.exe" --runtime-dir "$bin"
python -B benchmarks/gui/gallery.py --tezzc "$bin/tezzc.exe" --runtime-dir "$bin" --glass --uncached
python -B benchmarks/gui/gallery.py --tezzc "$bin/tezzc.exe" --runtime-dir "$bin" --glass
~~~

Each run checks all five 312 × 272 frames and saves raw pixels, PNGs, compiler hash, explicit buffer sizes and 13 conflict redraw samples. The last two runs must agree pixel for pixel. The first pins the older opaque rendering path. Timing includes composition, glyph preparation, tile paint and submission to memory. The cached measurement starts after preparation of the fixed background. Rebuild the cache when changing that background. These measurements exclude window presentation, input and display timing.

## TEZX guest material budget

Use an extracted SDK with QEMU on PATH. The [96 × 48 program](guest_glass.tn) crosses a 64-pixel tile boundary. It compares full and partial redraws, checks the untouched tile, rejects overlapping memory, and exercises opaque and high-contrast modes.

~~~powershell
python -B benchmarks/gui/guest_glass.py --sdk "$sdk" --out build/guest-material --repeat 3 --stress
~~~

The default suite launches each unoptimized pass separately, followed by both passes together with all IR and TEZX optimizations. The additional `--stress` launch runs both unoptimized passes in one guest. Each requested mode must return normally with exit code zero and empty output. Expiration fails the run even when the numeric value happens to be zero. The new directory under the output path contains source, executable and a JSON record per run. The combined unoptimized stress case expired in all three r8 trials. The final r9 kit passed eight trials per mode at the same deadline.

### Control edge comparison

[glass_edges.tn](glass_edges.tn) renders 160 controls at different radii, odd and even sizes, clipped and full tile boundaries, and different interaction states. Run in a fresh scratch directory per SDK and optimization mode. With the chosen kit as `TEZZ_SDK_ROOT` and `TEZZ_SDK_DIR`, copy the fixture and the kit's `bin/tnrt.dll` there and use the following commands.

~~~powershell
& "$env:TEZZ_SDK_ROOT/bin/tezzc.exe" buildexe glass_edges.tn edges.exe --target x86_64 --verify --repro
if ($LASTEXITCODE) { throw 'Edge fixture build failed' }
& .\edges.exe
if ($LASTEXITCODE) { throw 'Edge fixture execution failed' }
Get-FileHash edges.xrgb
~~~

Repeat with `--ir-opt=all`. All four Windows x64 runs with r8 and r9 produced the same 2,072,960 bytes with SHA-256 `8a82a4bcb7969c2e8d2a986b2da0310573d4208536811c379716dbc6f2dbd76c`.

### Moving light behind a glass tray

Run `python -B benchmarks/gui/moving_glass.py --sdk "$sdk" --out build/glass-motion` with the extracted r10 kit on Windows. Open the printed output directory's `index.html` to inspect the native frames. The slider chooses a recorded image. It does no rendering or interpolation.

The [TezzNative workload](moving_glass.tn) moves a light across a 352 × 192 background. Each frame uses both full preparation and the incremental cache, alternating execution order. The test compares every prepared pixel and every final composited pixel before saving a frame. It requires 26 distinct outputs. Medians exclude the first pair, light generation, comparisons and disk I/O. The measured work includes preparing the tray and drawing controls. This test does not include scanout or GPU presentation.

## Reactive update comparison

Run `python -B benchmarks/gui/scene_updates.py --tezzc COMPILER --sdk SDK_ROOT --out build/scene-pairs` on Windows with a matching x64 compiler, library and runtime. Use a fresh output directory. Each variant commits 10,000 changes to ten fields, of which only one is displayed. Both variants assert 1,000 visible updates and check selection on each submitted frame. The forced variant submits 10,000 frames. The reactive variant submits 1,000. Timings include process startup and display-list generation. No pixel rendering or display hardware is involved. The runner alternates launch order and excludes a warmup pair.

## Layout comparison

For a smaller compiler workload independent of the renderer, run the
[row layout comparison](row_layout/run.py) with a compiler supporting
associated type bounds and a matching SDK. Use a fresh output directory.

~~~powershell
python -B benchmarks/gui/row_layout/run.py --tezzc $env:TEZZC --out build/row-layout
~~~

The runner discovers `swiftc` on PATH or accepts `--swiftc PATH`. It
builds matching [TezzNative](row_layout/layout.tn) and [Swift](row_layout/layout.swift)
programs for a virtual list with 20,000 scroll positions and 32 visible
rows per position. An independent Python calculation checks every result.
The report includes executable architecture, compiler identity, build time,
binary size and end-to-end process timings. It skips Swift when unavailable
and refuses mixed architectures. It excludes one warmup per executable and
alternates launch order. These times include startup and output and cannot
establish GUI frame rates.

For a machine without TEZZC, copy a trusted layout executable and the runner
to that machine. Include `layout.swift` beside the runner if it has Swift.
Use `--prebuilt .\tezznative.exe` in place of `--tezzc`. Match the binary
SHA-256 to the original build report. The new report marks the executable
as prebuilt and omits its source, compiler and build timing fields.

## Full workspace rendering

Run the benchmark from the checkout with a matching native SDK.

~~~powershell
python benchmarks/gui/render_profile.py <sdk> build/workspace-profile --compare-retained --width 920 --height 650 --frames 192 --runs 4 --trace
~~~

The Windows retained comparison runs one native executable in alternating
software and GPU pairs. Both modes render the same 100,000-row Workspace
scene. The benchmark substitutes retained labels for the search and name
editors. It scrolls the records grid, updates a visible record and repaints
the grid, then resizes the Collections split pane. The first measurement
for each operation in each launch is omitted from the summaries.

`render_profile.json` records the actual framebuffer dimensions and DPI,
startup time to the first application frame, process CPU time, peak host
working set, and median and p95 operation timings. The trace measures each
operation through application presentation. Physical scanout and GPU
memory are outside these measurements. A GPU frame count requires both
retained GPU drawing and active hardware presentation.

The original scroll benchmark keeps the native editors. Use
`--present software` or `--present hardware` to request a Windows
presenter and read `active_present` for the mode that ran.

The harness samples the process working set every 32 scroll frames.
Each launch reports the samples in MiB and the difference between the
last and first sample. The difference is null with fewer than two samples.
Use at least 64 frames and repeat launches to distinguish startup effects
from a persistent trend. GPU memory is outside this measurement.

Run `python benchmarks/gui/desktop_contracts.py SDK report.json` to repeat
the viewport, retained input, focus, widget rendering, inspection, printing
and component preview tests. See [the measurements](../../docs/DESKTOP_SPEECH_CHECKS.md).

For the portable TezzKit scroll workload, see [virtual lists for TEZZOS](../../docs/TEZZKIT_VIRTUAL_LISTS.md).
The paired benchmark covers retained tree construction, validation, damage
and input routing for 8, 32 and 128 visible rows.

## Windows device startup

Run `python -B benchmarks/gui/glass_startup.py --sdk <extracted-SDK> --out <new.json>`
on a hardware D3D11 host. Each of nine pairs starts fresh processes in
alternating order. The experiment forces both paths even on the large
surface where the gallery policy declines parallel startup. It checks every
pixel of two frames against CPU output and requires a hardware second frame.
The clock starts after filling the background. Process launch, presentation,
input handling and the reference computation are outside the frame times.
Driver caches can persist between launches. See [r14](../../docs/L14_R14.md).

Use `--window` to include procedural TezzKit Aurora generation for
1366×768 and 1920×1080. This mode starts with cold application state in
both arms. The serial arm creates its device after the image is generated.
The overlapping arm first dispatches a worker with two dimensions, makes
the same image on the owning thread, then joins before the first GPU
resolve. Both frames must use hardware and match the CPU reference.
The reported median array contains start through first backdrop, start
through first stats query, and duration of the second backdrop in ms.
The raw second column records the completion of background generation.
This workload includes content preparation and is separate from r14's
ready-made image test. See [r15](../../docs/L14_R15.md).
