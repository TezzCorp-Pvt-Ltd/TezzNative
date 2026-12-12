# Windows desktop comparison

The fixtures draw the same 24 visible rows in a 640 × 480 client area at
the current Windows DPI. Each wheel message changes the starting row.
Each left press toggles a selection marker. The runner sends messages to
the fixture window and samples both markers with the same `PrintWindow`
capture path. Reported latency includes capture overhead. Each run uses
30 wheel messages and 20 pointer messages per second, four warm-up
events per pass, and a separate idle measurement.

Build `tezznative.tn` with an x64 SDK. The executable defaults to
software. Pass `--hardware` to require Direct3D 11 for its initial frame.
Launch `qt.qml` with the Qt Quick `qmlscene.exe` from an x64 Qt SDK.
Compile `wpf.cs` as an optimized x64 Windows executable with .NET Framework
`csc.exe` and references to PresentationFramework, PresentationCore,
WindowsBase, and System.Xaml.

For Flutter, generate a Windows project and copy `flutter.dart` to its
`lib/main.dart`. Name the window `Frame compare - Flutter` in the generated
runner and use an initial window size near 656 × 518. Build it with
`flutter build windows --release`. The comparison runner normalizes the
client area after the first frame.

Install `psutil` in the Python environment used for the comparison.
Supply a JSON file mapping each label to its window title and absolute
executable command. Each command runs with its executable directory as
the working directory.

```json
{
  "TezzNative software": {
    "title": "Frame compare - TezzNative",
    "command": ["C:/comparison/tezz-compare.exe"]
  }
}
```

```powershell
python benchmarks/gui/desktop_compare.py commands.json results.json --runs 3 --samples 40
```

Run from an interactive Windows desktop. The report records elapsed time
to the first captured frame, idle working set and private bytes, idle CPU
as a percentage of one core, p95 input response, and variation in the
intervals between consecutive captured scroll updates.

## Snapdragon X Elite results

Measured on December 12, 2026 with a Snapdragon X Elite X1E78100
running Windows on ARM. All four frameworks used their x64 builds at
175% display scaling and 1,120 × 840 client pixels. The table reports the
median of three runs with 40 measured samples per interaction. Scroll
cadence is the p95 gap between captured updates at a 33.3 ms input
interval. Idle CPU was below the reporting resolution for every fixture
during the three-second samples.

| Fixture | First captured frame, ms | Idle working set, MiB | Wheel p95, ms | Pointer p95, ms | Scroll cadence p95, ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| TezzNative software | 53.2 | 24.9 | 8.8 | 8.9 | 34.2 |
| TezzNative Direct3D 11 | 87.5 | 47.1 | 8.9 | 8.8 | 34.2 |
| Qt Quick 6.8.3 | 336.4 | 105.0 | 26.2 | 17.3 | 41.5 |
| Windows WPF, .NET Framework 4.8.1 | 406.4 | 202.7 | 18.0 | 17.3 | 42.4 |
| Flutter 3.44.9 | 146.3 | 102.4 | 25.1 | 25.1 | 50.1 |

The results describe this small window with custom-rendered rows. Startup
includes framework initialization, and input timings include Win32
message delivery and capture. The fixture leaves GPU-heavy scenes and
physical input-to-photon latency for separate measurements.
