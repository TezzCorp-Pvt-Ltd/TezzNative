# Desktop and speech checks

## Desktop

On 14 December 2026 the desktop contract runner executed seven fixtures
three times each on Windows ARM64, Linux ARM64 with Xvfb and Linux ARM64
with headless Weston. All 63 process runs passed. The Linux sessions used
WSL. The initial Linux build lacked the Wayland development files and
failed before the first frame. Reconfiguring with the Wayland scanner,
protocols, client, cursor and keyboard development files enabled the backend.

- The fixtures exercise viewport resizing, retained input and composition,
  focus transfer, retained widgets, inspection, PDF output, cancellation,
  component compilation, timeout recovery and state restoration.
- External UI Automation checks passed on Windows in native and bytecode
  modes. External AT-SPI checks passed on X11 and Wayland for the table,
  tree, split pane, range control, editor and live form messages.
- Fcitx5 and Mozc on X11 passed composition, cancellation, commit,
  replacement and undo. The Weston IME probe checked UTF-8 selection,
  preedit, undo, focus transfer and password privacy. The frame probe
  checked resize, minimize, maximize and close.
- The print test exports a range, checks the PDF envelope and verifies
  that cancellation and a failed page preserve an existing document.
  These runs do not exercise a physical printer.

Run `python benchmarks/gui/desktop_contracts.py SDK report.json` with an
extracted SDK. On Linux, prefix the command with
`sh TEZZ/tests/gui/desktop-session.sh x11` or use `weston`.
The report measures entire processes, including setup and teardown.

### Workspace rendering

Three launches per mode scrolled 320 frames each. The first frame in each
launch was excluded, leaving 957 timings per row. The Windows scene was
1,610 by 1,104 physical pixels at 168 DPI, with retained controls and 100,000
records. Linux ran the default editor scene at 920 by 650. The Windows GPU
and software rows share a scene. The Linux rows have a different pixel
count and presentation path.

| Path | Median ms | p95 ms | Peak host MiB | Working set change in MiB, frames 32?320 |
| --- | ---: | ---: | ---: | ---: |
| Windows software | 22.142 | 23.812 | 41.695 | +0.059 to +0.118 |
| Windows GPU | 2.844 | 5.131 | 151.062 | +2.012 to +6.089 |
| X11 | 3.611 | 4.241 | 46.926 | +2.000 |
| Wayland | 3.260 | 3.618 | 50.867 | +2.027 to +2.028 |

These figures include application presentation. They exclude physical
scanout and dedicated GPU memory. A short working-set increase can include
caches. This run cannot establish long-term memory stability.
Use [the rendering harness](../benchmarks/gui/README.md) with
`--runs 3 --frames 320 --trace` and add `--compare-retained` on Windows.

## Speech

**The listening check failed.** The listener at the ARM64 PC reported the
default TezzVoice sample was unclear and unintelligible. The Windows API
returned success on all three plays. Audible output alone cannot establish
pronunciation quality.

The [rate probe](../benchmarks/speech/rates.tn) synthesized the same nine
words in mono at 22,050 Hz. These single-run times include writing a WAV.
The first run also includes cold-start work.

| Rate | Samples | Seconds | Synthesis and file write |
| --- | ---: | ---: | ---: |
| 0.75 | 104,587 | 4.74 | 9.02 ms |
| 1.00 | 78,440 | 3.56 | 5.50 ms |
| 1.50 | 52,293 | 2.37 | 3.78 ms |

The default voice recorded 24 word edits across 73 reference words in
nine English sentences using a local whisper.cpp base.en transcription
probe. This is an external intelligibility estimate. Four rate and pitch
pairs and three filtering variants were compared on the same sentences.
The lowest result was 21 edits at rate 0.91 and pitch 1.12. This was a
tuning set, so the default voice remains unchanged. The listening
failure takes precedence over automated transcription of the same phrase.

### Native recognition

The [digit benchmark](../benchmarks/speech/digits.tn) uses the
[Free Spoken Digit Dataset v1.0.10](https://github.com/Jakobovski/free-spoken-digit-dataset/tree/d6938f9bf1545aa66d8489fc9f1385a7abd64282).
Keep the dataset outside source control. The code maps zero through nine
to CTC characters a through j, trains on takes 5?49, saves and reloads
the model, then checks takes 0?4 from the same six speakers. A match
requires exactly one correct character.

| Training | Correct out of 300 | Empty | Training time | Test time |
| --- | ---: | ---: | ---: | ---: |
| One pass | 63 (21.0%) | 214 | 25.87 s | 3.17 s |
| Five passes | 155 (51.7%) | 43 | 70.52 s | 2.08 s |

The five-pass run averaged 6.92 ms per clip including file reading and
feature extraction on Windows ARM64. These runs occurred under different
background loads. They measure a small, closed vocabulary with overlapping
speakers. General dictation, unseen speakers and real microphone quality
remain unverified. Do not rely on recognition for critical commands.

### Device behavior

Linux opens the default ALSA mono PCM device when requested. The optional
system library is `libasound.so.2`. Playback and capture return a failure
if the library or device cannot be opened. Windows retains its native audio
path. The [isolated Linux test](../benchmarks/speech/linux_audio.sh) routes
playback and capture through an ALSA file device and then selects a missing
device. It checks clipping and a partial final block without live recording.
Linux ARM64 and x64 passed native, bytecode and IR tests. Intel WSL needed
the distribution ALSA runtime staged in the test directory.

Run in a scratch directory with paths to the checkout and dataset.

```sh
tezzc run --native "$repo/benchmarks/speech/rates.tn"
tezzc run --native "$repo/benchmarks/speech/digits.tn" -- "$dataset/recordings" digits.tns
sh "$repo/benchmarks/speech/linux_audio.sh" "$(command -v tezzc)"
```

Pass `-- --play` to the rate probe only when ready to listen.
