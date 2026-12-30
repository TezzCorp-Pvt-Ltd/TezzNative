# R13 · Native edit semantics and visible frame timing

Windows 11 on the ARM64 workstation ran the x64 probes with the R13 local SDK. The [recorded trials](../benchmarks/gui/window_latency_r13.json) include source and runtime hashes, actual presentation modes, timings for every frame and a sampled button pixel. These results apply to this workstation and the three-control fixture. Dell TEZZOS and native Intel performance remain unmeasured here.

## Windows accessibility

Both external tests passed again using the extracted R13 SDK with the automatic damage path in Gallery. The archive SHA-256 was `c8032042787483bd08652e41224d78f9c5a0ee07413ba6a6258e0c81ee721e9f`.

The [TezzKit bridge](../TEZZ/lib/gui/kitaccess.tn) maps fields to `TZ_ROLE_EDIT` (19). The Windows provider maps this to MSAA text and the ATK provider to Entry. Existing role numbers stay unchanged. Package the matching runtime with the library. Older providers reject the additional role.

An external MSAA client found the focusable editor by its public name. The [test fixture](../TEZZ/tests/gui_t7/text_host/kitaccess.tn) contained a nonempty synthetic draft. Name, description and value checks confirmed that the draft stayed out of the published properties. The fixture accepted focus, rejected a press, and rejected the old field's focus request after opening a modal. The client confirmed background controls disappeared, then cancelled.

The [external UI Automation listener](../TEZZ/tests/gui/uia_notification.c) independently found exactly one Edit named “Playlist name” with keyboard focus capability in Gallery. It received the simulated play and pause notifications and the separate fixture's review announcement. The test uses no audio. Speech, braille, real foreground focus changes and Linux AT-SPI behavior still need direct verification. This field role does not provide value editing, caret, selection or composition patterns.

## Visible frame timings

The [Windows driver](../benchmarks/gui/window_latency.py) starts its own [TezzNative window](../benchmarks/gui/window_latency.tn) hidden, verifies the process ID and shows it without activation. It addresses F8 messages only to that window. Each key toggles a button in a Liquid Glass pane. The caption changes after synchronous painting and committing the frame. The driver checks visibility, minimization and cloaking, then waits for the expected caption before the next key. Repeated or missing button changes and unmeasured paints fail the run.

Each row covers one launch with four warmups and 24 measured frames. Automatic damage uses `gui.kitpaint.damage` against the previous frame. Only the 98 × 40 button changes after initialization. Both retained states matched full software redraws pixel for pixel during warmup. All six launches recorded 28 timed paints each. The host used software glass drawing in every run. Hardware mode accelerates presentation.

| Logical pixels | Invalidation | Presentation | Draw p95 ms | Present p95 ms | Key to acknowledgement p50 ms | Key to acknowledgement p95 ms |
|---|---|---|---:|---:|---:|---:|
| 352 × 192 | Full | Hardware | 5.94 | 0.37 | 6.76 | 7.07 |
| 352 × 192 | Automatic | Hardware | 1.95 | 0.37 | 2.68 | 3.20 |
| 352 × 192 | Automatic | GDI | 2.25 | 0.17 | 2.66 | 3.21 |
| 1366 × 768 | Full | Hardware | 73.87 | 0.79 | 73.54 | 75.39 |
| 1366 × 768 | Automatic | Hardware | 1.36 | 0.38 | 2.05 | 2.70 |
| 1366 × 768 | Automatic | GDI | 1.93 | 0.14 | 1.86 | 2.50 |

The host clock starts before posting a synthetic key and ends when polling sees the caption change. This includes message delivery, rendering, submission and observer overhead. Each percentile is independent. The raw observer-side DWM flush records pacing only. It cannot establish when the child frame reached the monitor. The test does not detect occlusion, physical input delays, continuous animation throughput or scanout. Large full invalidations remain expensive.

## Reproduce

Use an interactive Windows desktop, Python 3 and an x64 MSVC developer PowerShell in the repository root. Set `TEZZ_SDK_ROOT` to an extracted Windows SDK. The output directory must be new. Rebuild the listener so that the gallery edit check runs.

~~~powershell
$kit = $env:TEZZ_SDK_ROOT
$out = 'build/r13-window-check'
New-Item -ItemType Directory -Path $out -ErrorAction Stop
Copy-Item "$kit/bin/tnrt.dll" $out
cl /nologo /O2 /MT /std:c17 TEZZ/tests/gui/uia_notification.c /Fo:$out/uia.obj /Fe:$out/uia.exe /link ole32.lib oleaut32.lib user32.lib uuid.lib
if ($LASTEXITCODE) { throw 'UI Automation observer build failed' }
foreach ($mode in @('-KitAccess','-KitGallery')) {
    powershell.exe -NoProfile -File TEZZ/tests/gui/semantics_windows.ps1 $mode -Compiler "$kit/bin/tezzc.exe" -Output $out -SdkRoot $kit -NotificationProbe "$out/uia.exe"
    if ($LASTEXITCODE) { throw "Accessibility check failed in $mode" }
}
foreach ($trial in @('large-full','large','large-gdi','small-full','small','small-gdi')) {
    $flags = @()
    if ($trial -like 'large*') { $flags += '--large' }
    if ($trial -like '*-full') { $flags += '--full' }
    if ($trial -like '*-gdi') { $flags += '--gdi' }
    python benchmarks/gui/window_latency.py --sdk $kit --out "$out/$trial.json" @flags
    if ($LASTEXITCODE) { throw "Presentation check failed in $trial" }
}
~~~

## TEZZOS integration checklist

1. Keep control IDs stable across presented frames. Give the accessibility service only the public label and enabled actions. Provide explicit policy for exposing ordinary text and for withholding secure fields. Reject stale actions and commands behind modal dialogs.
2. Route edit focus through the owning app. Test keyboard traversal, denial of stale focus, selection, IME updates, reading order, live announcements and cancellation with an actual screen reader.
3. Before replacing cached paint items, combine changed control bounds with backdrop and material damage. Force full redraw on initialization, resize, theme or scale change, lost backing pixels or uncertain validity. Verify both resulting pixels and the area sent to the compositor.
4. Repeat on native Intel and Dell with actual Files, Settings and Browser interactions. Track input dequeue, rendering, compositor submission, missed frames and audio interruptions under load. Use compositor feedback or external display measurement before claiming end-to-end latency.
