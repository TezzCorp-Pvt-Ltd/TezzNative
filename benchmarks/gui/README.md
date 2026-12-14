# Workspace rendering benchmark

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
