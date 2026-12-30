# Windows offscreen rendering checks

The original `run.py` exercises opaque tiles and rectangle compositing. The
glass check runs the actual x86-64 TezzNative optics and TezzKit routines
from an extracted Windows SDK and compares their pixels with a hardware
D3D11 compute provider. The provider belongs to this benchmark. Applications
shipped with the kit do not automatically use it.

Run from the repository with a fresh output path. CMake and Visual Studio
with the Windows SDK build the x64 provider. Use `--provider path/to/parity.exe`
to run an already verified build on another PC. Use `--archive kit.zip
--sha256 HASH` in place of `--sdk` to test a pinned, relocated ZIP.

```powershell
python -I -B benchmarks/gui/acceleration/glass.py --sdk C:\Tezz\TEZZOS-SDK --material --out glass-result.json
```

| Mode | Verification |
| --- | --- |
| Default | Compare `gui.optics.raster` with a D3D11 full-window lens. Missing hardware is recorded as unavailable. Use `--require-gpu` for a mandatory check. |
| `--finish` | Also persist the two validated GPU surfaces. A second TezzNative executable copies the readback to its target, calls `gui.kitbatch.finish_glass` and compares every pixel against `prepare_glass`. Requires hardware. |
| `--material` | Includes both preceding checks and compares a single GPU pass that also draws the TezzKit reflections with the complete CPU reference. Requires hardware. |

The HLSL variant is specialized for an origin-aligned full-window tray,
28 px corner radius, 7 px blur, 6 px bend and horizontal light position
52. The dark case uses the kit's aurora artwork and the bright case uses
high-frequency input. These cases exercise both the 1366 × 768 partial
workgroups and a full HD surface. The shader uses one 30 × 30 source
block per 16 × 16 workgroup. Horizontal sums stay unrounded until the
vertical pass, so the 225-sample average matches the CPU integer filter.
The lens and final tray use different coverage rounding at the corners.

The runner compares all 14 frames in each pass and records the last
12 timings after warming both cases. GPU timing begins before uploading
the full backdrop. It includes input and parameter transfer, compute,
copy to staging and waiting for the mapped result. CPU byte comparisons,
file I/O, initialization and shader compilation are outside these timings.
The hybrid path reports the memory copy and CPU finish separately.
The CPU lens benchmark includes initializing the backdrop outside the
rounded corner arcs. The full TezzKit timings use its tile provider.

There is no swap chain, visible presentation, text, foreground control
drawing or measurement of input latency in this test. A driver reset,
incorrect pixels or an incomplete run must prevent a passing result.
Any production path would need to verify compatible capabilities and
fall back to native preparation when unavailable.
