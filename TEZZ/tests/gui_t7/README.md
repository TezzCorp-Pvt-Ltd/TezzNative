# Reproduce the T7 GUI checks

Run from the repository root on Windows with Python 3 assertions enabled.
Use a new output directory for each command. Each runner stages the SDK
and writes a `report.json` with the inputs and results. See the
[phase report](../../../docs/TEZX_T7_GUI.md) for the scope and measurements.

## Inputs

Use the [T6 compiler and runtime setup](../network_t6/README.md#build-test-inputs)
for the x64 compiler, Windows DLL, headless Linux x64 library and unchanged
TEZX SDK ISO. The full matrix needs WSL with Linux x64 execution support
and QEMU. No TLS fixture or external network is needed. The two hosted
runners only need the Windows compiler and DLL. Install Pillow for the RGB
comparisons and make sure Consolas and Nirmala UI are available to Windows
for the text tests.

## Run

Use the paths from your build. These are the inputs used for the T7 run.

```powershell
$cc = (Resolve-Path "build/t6/compiler/TEZZC/tezzc.exe").Path
$rt = (Resolve-Path "build/t6/rt").Path
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
$tests = "TEZZ/tests/gui_t7"
$out = "build/t7/repro"
python -B "$tests/check.py" --tezzc $cc --runtime-dir $rt --guest $vm --out "$out/matrix" --full
python -B "$tests/host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/render"
python -B "$tests/text_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/text"
python -B "$tests/liquid_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/glass" --window
python -B TEZZ/tests/core_t3/inventory.py --tezzc $cc --out "$out/inventory"
```

For a quick check, pass `--case replay_panel` to the portable runner.
Omitting `--full` skips the individual optimization passes. Omitting
`--guest` skips QEMU. A full verification includes both.

## Liquid glass and fonts

The [T7 extension report](../../../docs/TEZX_T7_GLASS.md) explains the API,
measurements and TEZZOS handoff. The [glass runner](liquid_host/check.py)
builds the [interactive example](../../examples/dx/liquid_glass.tn) and
the shared scene. It compares initial and cached rendering to the four
reviewed [reference images](liquid_host/reference). On a Windows desktop
`--window` additionally resizes the example window and sends navigation
keys only to the newly launched process. Omit that switch for headless use.

To try the example after running the commands above, open
`build/t7/repro/glass/default/liquid_glass.exe` alongside its generated
`tnrt.dll`. Tab moves focus, Space toggles a preference and Escape closes
the window. The [font guide](face/README.md) covers independent mask
verification and rebuilding from the pinned typefaces.

## What the checks cover

- [Portable runner](check.py) checks the package and lock pins, then runs
  the [session and collection](session/README.md), [text](typography/README.md),
  [frame](frames/README.md), [scaling](viewport/scaling.tn) and
  [panel](replay/panel.tn) fixtures across the three targets.
- The portable runner also covers the [glass material](glass/README.md),
  [input feedback](glassux/README.md), [font rasterizer](face/coverage.tn)
  and [integrated controls](liquid/controls.tn).
- [Shared scenario](scenario.tn) supplies the input sequence for both the
  portable panel and [hosted replay](host/replay.tn). The [host runner](host/check.py)
  independently computes the expected bounds and accessible tree. It checks
  the edited dirty render against a fresh full render and the RGB pixels
  in the [reference images](host/reference). Inspect the generated PPMs
  and `output.txt` in the mode directory if a comparison fails. Review
  intentional layout changes at all four sizes before replacing any PNG.
  The runner never rewrites the references.
- [Worker](host/worker.tn) stalls a T6 download on an in-memory transport
  and exercises event dispatch, successful publication and window close.
- [Text provider](text_host/check.py) checks the HD window binding, Windows fallback faces,
  actual shaping, bidirectional editing and retained input separately from
  the deterministic bitmap references.
