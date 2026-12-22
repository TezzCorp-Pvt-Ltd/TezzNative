# T11 · TEZZOS private desktop integration

**22 December 2026 · Opt-in preview · Physical qualification on hold**

The Dell remained on its installed Build 100. Its warm directory reads passed. SSH still missed its latency targets, including with the client timing marker removed. Keep the existing desktop as the default. B3, B8, N10 and D7 remain open.

The [language plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t11-tezzos-integration-and-app-migration) defines this stage. This report separates the installed Dell, the isolated desktop guests and a disposable EFI system. They use different builds and devices.

## Trying the private desktop

Use **Settings → Desktop → T11 preview** on a build containing these changes. The switch starts off, expires at logout and resets on reboot. Turning it off restores the original native window tab, closes Video, bypasses Music EQ and returns Files to its earlier open behavior. Files preferences and explicitly saved EQ values remain in the profile. Installation, removal, grants and the disk layout are independent of the switch.

- **Running apps.** Start a signed Calculator from Start or Files. Click its center button to minimize and restore, or press Alt+T and use the arrow keys and Enter. A lock or active file picker takes priority. The running desktop can show one native package window. Grouped and overflow cases use fixtures. See [running apps and clipboard](../TEZZ-OS/docs/T11_RUNNING_APPS.md).
- **Files.** Choose a file and select **Open with**. Use the registered reader once, choose **Preview**, choose **Always preview** for that format, or select **Reset**. The preference belongs to the current profile. It can only reduce the action to preview. The first 256 bytes select a handler. The handler must validate the stream. Unknown binary files get a bounded hexadecimal preview. Local HTML opens as source. Double-clicking an uninstalled bundle directs the user to the explicit Install action. Copying a file does not require a decoder.
- **Music.** Select EQ and choose a preset or a band. Type a gain between −12 and +12 dB and press Enter. Save to retain the settings. Ten 48 kHz stereo filters, a preamp, a 20 ms crossfade and a linked limiter run on music playback. Bypass preserves the samples. Export and system sounds stay outside that effect.
- **Video.** Start → Video opens the user's Videos folder. Open a progressive 8-bit 4:2:0 Y4M file from Files. Space toggles playback, Left and Right step a frame, Home seeks to the beginning and the speed button switches between 1× and 2×. Open an SRT file in Files to attach captions, then press C to clear them. Minimize pauses playback. Closing or locking releases the stream. Video reuses the Photos window and supports one silent software stream up to 1280 × 720. The reader takes up to 64 KiB per read and converts at most 32 rows per turn. SRT limits are 64 KiB, 256 ordered cues and 191 UTF-8 bytes per cue. The display fits two lines and shortens longer text.

## Physical baseline

The owner confirmed Build 100, the host fingerprint, AC power and an idle Wi-Fi session. The temporary, owner-only SSH session read performance counters and measured metadata and echoes. All sessions closed, the private key was deleted and the owner confirmed revocation and SSH shutdown. No remote test file, update, reinstall or partition change was needed.

| Workload | Evidence | Decision |
| --- | --- | --- |
| Home, Documents, Downloads | 24 / 28 / 28 KiB per warm lookup in all three trials. Zero lookup writes, flushes or disk errors | Pass for the three measured folders |
| Interactive SSH, pipe and concurrent SFTP stat | 1,000 scheduled echoes per scenario per trial, three trials, 15 ms spacing. 6,430 replies, 2,570 skipped deadlines, 229 replies over 100 ms. Worst reply 1,515.127 ms | All nine p99 results missed their budget |
| Interactive SSH without timing markers | Three trials. 2,097 replies, 903 skipped deadlines, 91 above 100 ms. Trial p99 129.922–131.964 ms | The marker alone cannot explain the delay |

The [per-trial record](../TEZZ-OS/docs/PRE_D7_PERFORMANCE.md) distinguishes skipped sends from lost replies. Twelve retained slow replies reached the NIC queue in 39–44 µs and showed no TCP retries. Seven retained replies above 500 ms included retries. That sample cannot identify the cause of the recurring 130 ms delay. [New owner telemetry](../TEZZ-OS/docs/D6_SSH.md#t11-probe-attribution) records radio completion status and timing by probe. It needs a later Dell run. Authentication and retransmission policy are unchanged.

## App migration record

| Area | Status | Evidence and remaining dependency |
| --- | --- | --- |
| Calculator | Private TEZ2 preview | Signed app produced 42, replaced a clipboard sentinel and pasted 42, resized, closed and recovered after a simulated blitter stall. The resident Calculator remains available. A new grant is never implied by opening Start. |
| Reminder | Private service | Consent, notification, background operation, logout, failure limits and retirement passed in guests or hosted tests. Keep login opt-in. Repeat on the owner session with a full queue. |
| Text Find and Notes | Private worker and retained editor | The five-boot guest checked first, second, wrapped and missing matches, forced retirement and reopening. Classic remains available. Broader Unicode editing, physical input latency and save recovery still need qualification. |
| Files | Resident with private routing | The chooser, default, reset, media paths and user preferences ran through Settings and Files in a guest. The desktop fixture covered shortcuts, Trash, cold remount, restore, pins and copies. Physical USB removal, low-space recovery and the large-file matrix still need the combined build. |
| Music | Resident with private EQ | 150 stereo response cases, worst error 0.1369 dB. Hosted tests include PCM bypass, ramps, HDA and a simulated Bluetooth sink. Repeat real speaker, jack and Bluetooth playback with concurrent export. |
| Video and Photos | Private Video, retained Photos | Guest Y4M decode and presentation, SRT attachment, seeking and shutdown. A sparse simulated source exercised 64-bit offsets, short reads, unplug, allocation failure and cancellation. Common compressed containers, audio synchronization, hardware decoding and sustained playback remain open. |
| Browser | Retained, migration deferred | Local documents use source view in the pilot. Scoped live HTTPS, CSS, JavaScript and isolated browser worker qualification remain separate. |
| Terminal and SSH client | Retained, migration deferred | Hosted PTY input, resize, cancel, host verification, SFTP and rekey checks passed. Physical tail latency is unresolved. |
| Settings and Task Manager | Retained, new session switch | Hosted process ownership, CPU accounting, stale IDs, cancellation and protected jobs passed. The preview adds no remote toggle. Full desktop scaling, accessibility and process-view qualification remain open. |
| Setup, Update, Logs, Devices and SDK tools | Retained, migration deferred | No boot, storage format, TEZX ABI or publisher-grant migration. Repeat private update recovery before distribution. On-device SDK build and debug remain unqualified. |

## Desktop performance

The [five-boot test](../TEZZ-OS/scratch/test_t11_desktop.py) enables the preview before measurement. [Comparison](../TEZZ-OS/scratch/test_t11_performance.py) checks the original N9 fixture, compiler, CPU count, memory, dimensions, frame hashes, text selections, task exits and GPT guards. T10 and T11 use QEMU with two virtual CPUs, 512 MiB and a 1366 × 768 display. The clock starts at Enter dispatch and ends at desktop presentation. It excludes physical input arrival and display scanout.

| Notes engine | Boot | T10 p95 ms | T11 p50 ms | T11 p95 ms | T11 p99 ms | T11 maximum ms |
| --- | --- | --- | --- | --- | --- | --- |
| Classic | 3 | 22.706 | 10.931 | 11.195 | 11.546 | 24.672 |
| Preview | 3 | 24.709 | 10.947 | 11.457 | 16.766 | 24.761 |
| Preview | 4 | 22.709 | 10.956 | 11.295 | 11.702 | 25.210 |
| Classic | 4 | 22.611 | 10.897 | 11.407 | 24.332 | 24.536 |
| Classic | 5 | 24.397 | 10.919 | 11.473 | 15.451 | 25.629 |
| Preview | 5 | 23.717 | 10.939 | 11.358 | 24.503 | 24.897 |

All six 256-sample trials met the guest p95/p99 budgets of 16.7/33.3 ms. The compositor skips lower layers only under a fully covering opaque client. The freestanding x86-64 runtime uses bounded word copies and fills with byte tails. The original byte path remains for other profiles. These changes apply independently of the preview switch.

Start now submits the installed package ID directly for eligible private launches. It avoids opening Files and looking up the same metadata again. The execution bridge still verifies the entire package, current permissions, identity and 160 selector bytes before task creation. The loader avoids a redundant preflight for installed launches. Denied, changed and revoked packages failed their tests.

| Text Find from Start | T10 ms | T11 ms |
| --- | --- | --- |
| First launch | 594.265 | 348.913 |
| Reopen | 491.150 | 235.429 |
| After forced retirement | 494.180 | 245.123 |

All three exits returned to 428,988 KiB free. The separate Calculator smoke test measured 273.041 ms from Files selection and 325.772 ms from the first search key in an already open Start menu. These are single samples with different start events. Cold launches, 30 warm launches per app per boot and physical first usable input remain unqualified.

## Storage, network and update checks

The disposable EFI installer uses an independent temporary test identity. It installs to a file-backed AHCI device in QEMU. It must never be used as an update on the Dell. The initial Build 96 guest and the combined sequence 101 guest both measured 12 / 16 / 16 KiB per warm lookup. In the combined run the harness sent 2,744 QMP pointer events at 20 Hz with no missed sends. There were 8,970 echo replies, 30 skipped deadlines and zero replies above 100 ms. Guest Ethernet does not exercise the Dell radio.

| Combined guest, 15 ms probe interval | Trial 1 p95 / p99 ms | Trial 2 p95 / p99 ms | Trial 3 p95 / p99 ms |
| --- | --- | --- | --- |
| PTY | 4.980 / 6.080 | 4.754 / 7.251 | 5.049 / 10.165 |
| Pipe | 4.958 / 11.657 | 4.777 / 5.737 | 4.982 / 9.342 |
| Concurrent stat | 4.698 / 8.176 | 4.610 / 11.824 | 4.580 / 6.346 |

The first three 8 MiB downloads passed SHA-256 but completed in about 3.1 seconds, short of the 15-second echo window. Those trials cannot establish loaded latency. Three more downloads at a 2 ms scheduled interval covered the entire window. All hashes matched. The saturated single-outstanding-probe client returned 318, 329 and 330 echoes per 1,000 scheduled. The corresponding p99 values were 10.399, 8.453 and 8.942 ms. Treat the 2,023 skipped sends as a measurement limit.

The hosted [resumable transfer test](../TEZZ-OS/scratch/test_d62_transfer.py) ran in both directions with 8,388,751, 268,435,599 and 2,148,532,367 bytes. Digests, interrupted transfers, changed prefixes, empty files and destination conflicts passed. These are pipe and disposable filesystem tests. The [Files test](../TEZZ-OS/scratch/test_file_copy.py) also verified a fragmented FAT16 copy, remount, removal before publication, cancellation and retry.

The original 6 MiB WAV finished exporting before the last activity check. The revised disposable FAT16 fixture uses 4,095 cycles of 1,024 stereo frames. With codec activity bracketing the measurement, 238 echoes returned and 762 scheduled sends were skipped at a 1 ms interval. This single export run establishes overlap and byte integrity only. The FLAC decoder warned that STREAMINFO omitted the optional MD5. Independent decoding matched **all 4,193,280 stereo frames** byte for byte, and the original USB image hash was unchanged. SSH download and FLAC export ran in separate windows. Simultaneous export and transfer remain part of B3.

### Simultaneous work in a separate guest

The [two-channel test](../TEZZ-OS/scratch/test_d6_export_vm.py) installed the combined image to another disposable SSD. Two interactive SSH channels, an SFTP download, pointer motion and FLAC export overlapped on two virtual CPUs. The run included the commit and both channels survived. The 16 MiB transfer matched SHA-256 and took 6.556 seconds. Independent decoding matched all 1,571,840 stereo frames.

| Observation | Result |
| --- | --- |
| Paired PTY and pipe echo, 78 rounds during transfer | p95 44.16 ms, p99 54.28 ms |
| Pointer to observed motion including capture | p95 25.93 ms, p99 26.58 ms |
| Guest rolling input, 256 samples while exporting | p95 83.079 ms, p99 86.933 ms |
| Guest rolling input after completion | p95 82.800 ms, zero drops |

**The mixed input budget failed.** The 256-sample window includes earlier interactions. The independent frame captures also include observation overhead. Neither is interchangeable with the editor-only measurement. This trial checks integrity and continuity. It cannot qualify 1,000 scheduled mixed echoes, sustained sound or physical input.

A second run retained pointer injection and omitted the repeated screen captures. The 16 MiB download took 6.249 seconds and all decoded frames matched. Guest input reached p95 83.943 ms and p99 86.320 ms during export, then p95 83.847 ms after completion. Both runs recorded zero input drops. The high timing persisted without capture. The next measurement should separate dispatch, painting and submission in the same rolling window.

The update-only link used the existing N9 signed app set. Re-rendering the Build 100 grant header produced a byte-for-byte match with the prior build. The candidate header changed only the OS build number. The kernel measured **5,579,176 bytes** and the standalone EFI measurement **5,611,520 bytes**, both below 6 MiB. This checks size and grant continuity. No release sequence was published, no signed Settings package was distributed and no stored signing secret was needed.

## Reproduction

Run from `TEZZ-OS` with the T10 release compiler in `TEZZC`, the corresponding SDK root in `TEZZ_SDK_ROOT`, Clang and QEMU on PATH. Put reports outside the source tree. The guest tests use disposable disks.

```powershell
python -B scratch/test_t11_registry.py
python -B scratch/test_t11_player.py
python -B scratch/test_music_equalizer.py
python -B scratch/test_music_equalizer_vm.py
python -B scratch/test_tezx_n8.py --report ../build/t11/n8.json
python -B scratch/test_t11_desktop.py --report ../build/t11/desktop.json
python -B scratch/test_t11_performance.py ../build/t10/desktop-n9-solo.json ../build/t11/desktop.json --require-budget
python -B scratch/test_file_copy.py
foreach ($size in 8,256,2049) {
    python -B scratch/test_d62_transfer.py --mib $size
    if ($LASTEXITCODE) { throw "Transfer fixture failed" }
}
```

The [pre-D7 guest runner](../TEZZ-OS/scratch/test_pre_d7_vm.py) takes an isolated signed installer, OVMF code, a variables template and a new report path. Use `--build 101 --trials 3 --probes 1000 --interval-ms 15 --pointer` for the measured combined guest. For the separate hash-verified download use `--bulk-mib 8` with a 2 ms interval. To follow a transfer with an independent FLAC check use `--export-json ../build/t11/export-long.json` and have the FLAC decoder on PATH. The [performance guide](../TEZZ-OS/docs/PRE_D7_PERFORMANCE.md) gives the collector and replay commands.

For simultaneous load, run `scratch/test_d6_export_vm.py` with the same three image and firmware arguments, then `--installer --cpus 2 --load --load-mib 16 --pointer --through-commit`. The [portable video oracle](../TEZZ/tests/media_t8/video_host/check.py) also passed independent 64 × 36, 640 × 360, 1920 × 1080 and 3840 × 2160 fixtures in both compiler modes. The desktop playback limit remains 1280 × 720.

## Remaining hardware checks

1. Before distribution, sign a compatible private Settings candidate using an unused sequence and rehearse install, confirmation and rollback on a disposable copy. Keep the original signed packages and existing boot and storage formats.
2. Repeat the [performance matrix](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#performance-and-recovery-checks) on the same Dell. Compare marked and unmarked probes, check the new timing fields and use wired Ethernet as a control if available. Stop escalation on recurring stalls or any data mismatch.
3. Use synthetic data for USB and SSD copies, interrupted SFTP in both directions and cold-boot verification. Include conflicts, a full volume and cancellation. Verify the pointer and audio through the last flush under concurrent work.
4. Measure frame delivery on the physical panel and first usable input after cold and repeated warm launches. Exercise lock, logout, low memory, clipboard denial, two user profiles and revocation.
5. Repeat speaker, headphone jack and headset tests independently. Qualify software and accelerated presentation separately, then sustained video, audio synchronization and device removal. Keep unsupported codecs and drivers out of advertised capabilities.
