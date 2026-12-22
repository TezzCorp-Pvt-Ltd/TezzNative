# T8 Media, graphics and systems programming

**Verified for the bounded SDK profile on 21 December 2026.** The
[implementation plan](TEZZNATIVE_TEZX_IMPLEMENTATION_PLAN.md#t8-media-graphics-and-systems-programming)
places physical TEZZOS integration in T11. T8 adds six portable
[media modules](../TEZZ/lib/media.tn), [core.dma](../TEZZ/lib/core/dma.tn),
a Raspberry Pi 3B build correction and independent test fixtures.
The installed OS, application packages, C drivers and release channel
are unchanged. Build 100 remains on hold.

[Run the checks](../TEZZ/tests/media_t8/README.md) ·
[Audio](../TEZZ/tests/media_t8/audio/README.md) ·
[Video](../TEZZ/tests/media_t8/video/README.md) ·
[Graphics](../TEZZ/tests/media_t8/graphics/README.md) ·
[Systems](../TEZZ/tests/media_t8/system/README.md)

## Support matrix

| Input or capability | Qualified operation | Tested boundary and fallback |
| --- | --- | --- |
| PCM16 mono and stereo | Bounded streaming, rational resampling, waveform bins, seek, cancel, route replacement, three-band EQ and dry export | 8–96 kHz. One owner, up to 2,048 queued frames, 8,384 bytes of state on x64. An offline route produces silence and preserves queued audio. |
| RIFF WAV PCM16 | Native parse, range read, header and sample write | One complete borrowed span with a format chunk before data. Malformed ordering, short buffers, truncation and bad lengths fail. No RF64 or compressed WAV. |
| FLAC 16-bit and MP3 VBR | Existing TEZZOS C decoders to PCM16, then native playback and WAV export. Existing C FLAC export verified | Stereo 44.1 kHz. No standalone portable FLAC or MP3 bitstream decoder and no MP3 encoder. |
| Progressive YUV4MPEG2 and I420 | Native demux, frame lookup, seek, BT.601 limited-range conversion in both directions and export | Even dimensions from 2 × 2 to 3840 × 2160. [Matrix by codec, resolution and direction](../TEZZ/tests/media_t8/video/README.md#format-matrix). No MP4, WebM, Matroska, AVC, HEVC, AV1 or hardware codec. |
| External frame and cue metadata | PCM clock, variable intervals, reordering, dropping late frames, seek epochs and UTF-8 subtitle selection | Eight frame tokens and up to eight tracks with 16 cues per page. Pre-parsed cues only. Y4M itself carries fixed-rate video alone. |
| T7 surface | Overlap-safe copy, clipped ARGB cursor, two-sided depth-tested triangles and video conversion | Software, caller-owned pitched XRGB32. Separate Windows device readbacks below. No hardware cursor plane or physical presentation test. |
| Queue and DMA | Bounded fences, provider refusal, timeout, quiescence, reset and cache-line ownership | Four in-flight resources, independently qualified paths and software recovery. Device loss and noncoherent cache callbacks simulated. |

### Audio and video evidence

- WAV and FLAC each matched all 264,703 synthetic PCM frames. The MP3
  playback fixture returned 266,112 frames including padding. Its spectral
  probe found the expected 440 Hz tone. All three passed dry and flat
  comparisons, bass EQ and independent 48 kHz interpolation in two compiler
  modes. The default WAV run spent 18.07 ms across 1,030 flat refills and
  23.25 ms with resampling. These totals exclude decoding, file I/O and
  device presentation.
- The refill IR audit followed all five reachable functions and found
  no allocation, indirect call or external provider. The 96 kHz regression
  verifies each of 480 samples during a five-millisecond gain transition.
  Simulated route changes invalidate stale sink tickets.
- FFmpeg supplied and consumed Y4M. Independent integer models matched
  11,075,328 pixels and 19,221 stereo sample frames per compiler mode.
  Maximum decode error against floating-point BT.601 was below 0.771
  channel levels with a tolerance of one. The long-stream test used a
  logical length of 18,000,000,045 bytes to check the last of a billion
  frames. It did not read an 18 GB file from storage.
- The default 1080p sample went from 64.643 to 16.160 ms per conversion
  after sharing chroma terms and replacing per-channel clipping calls with
  a local table. All frame hashes matched the earlier implementation.
  The 4K sample went from 268.784 to 64.478 ms and still exceeded a
  33.3 ms frame budget. Each large resolution used a single frame.
  These measurements cannot establish sustained playback speed.
- [The integration fixture](../TEZZ/tests/media_t8/graphics/playback.tn)
  combines a PCM clock, T4 cooperative worker, T7 presentation, DMA and
  a lost video fence. A provider initially refuses to stop. The worker
  resumes only after quiescence, drops a cancelled partial conversion
  and services input between eight-row batches. Only the complete retry
  reaches the simulated display.

## Graphics costs

The Windows host ran the x64 software replay and a separate D3D11 hardware
fixture on Qualcomm Adreno X1-85, feature level 11.0. Every row matched
the Python reference across the full 128 × 96 image with **zero differing
bytes**. Both default and all-IR builds also passed with the hardware
fixture skipped. Times are microseconds from the default replay.

| Operation | Software mean with GPU disabled | First refusal plus software work | Software mean after refusal | GPU submission through readback |
| --- | ---: | ---: | ---: | ---: |
| 112 × 73 texture copy | 10.65 | 69.40 | 10.50 | 491.10 |
| 16 × 16 cursor blend | 4.57 | 5.90 | 4.13 | 5966.60 |
| Two overlapping depth-tested triangles | 2592.61 | 2634.20 | 2612.87 | 4802.80 |
| I420 conversion | 82.30 | 83.20 | 82.13 | 4063.70 |

Software means cover ten warm iterations from reservation through drawing.
The refusal column includes one simulated pre-submission decline. The GPU
column covers a single command, staging copy, flush, event and map. Its
different timing boundary and cold device costs preclude a speedup claim.
The test requires hardware when invoked with `--require-gpu`. No provider
capability is enabled in TEZZOS by these results.

The queue rejects duplicate resource leases, overflow, time reversal and
stale callbacks. A timeout quarantines outstanding buffers until the
provider stops writing. A one-plane arena test forces depth allocation to
fail and checks that a copy of the previous scene remains possible.

## Systems evidence

The [firmware tests](../TEZZ/tests/media_t8/system/README.md) compare a
32-byte descriptor with C, verify ordering and handoff barriers, and
compare scalar with SSE2 and NEON saturated addition including an unaligned
offset, tail and guard bytes. The portable suite also covers atomics,
mapping reuse and failed handback.

| QEMU target | Observed | Unverified |
| --- | --- | --- |
| PC x86-64 | Actual virtual PIT IRQ0 entry, return, masking and resumed ticks. Exit 0 in 0.212 s. | Physical interrupt latency and multicore contention |
| Raspberry Pi 3B | Volatile GPIO write/read pairs and IRQ mask transitions. Exit 0 in 0.077 s. | Pi IRQ delivery, physical pins and timing |

The first Pi boot faulted on a compiler-generated wide load with the MMU
off. The [profile](../tools/hardware/profiles.py) now requests
`-mstrict-align`. The test checks the shared flag and boots the result.
Architecture-specific instructions stay inside the C and assembly boundary.
Physical DMA, cache coherence, reset and IOMMU behavior remain T11 work.

## Reproduction and results

Source bases were TezzNative `6f114ea6`, TEZZC `bf2ac5f` and TEZZ-OS
`0c03d9f` with the existing development worktrees. Tests ran on Windows
ARM64 with x64 hosting, Linux x64 through WSL, the unchanged TEZX SDK
guest, and separate freestanding emulators. Local package checksums are
`219487BB` for core and `61B4FB0B` for media. The runner saves full hashes
for the compiler, runtime libraries, SDK sources, fixtures and guest ISO.

| Portable group | Programs | Windows x64 | Linux x64 | TEZX probes | TEZX guest executions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Audio | 3 | 30 | 30 | 36 | 6 |
| Graphics and playback | 3 | 30 | 30 | 36 | 6 |
| Video | 2 | 20 | 20 | 24 | 4 |
| Systems | 2 | 20 | 20 | 24 | 4 |
| **All passed** | **10** | **100** | **100** | **120** | **20** |

Every portable program returned 42 with empty output. The largest default
guest image was the integrated playback test at 245,880 bytes, or 123,000
bytes with combined optimizations. T7 regression passed 187 differential
checks and 34 guest executions. The SDK inventory checked 358 imports
with 352 builds, six expected rejections and 13 focused call probes.

Local `build/t8/` report directories for this run are `proof`,
`audio-proof`, `video-fast`, `gpu-proof`, `cpu-proof`, `firmware-proof`,
`gui-proof` and `imports-proof`. Each holds a `report.json`. The original
video baseline is under `video-agent/host`. Use the
[reproduction commands](../TEZZ/tests/media_t8/README.md#commands) to
generate new reports without reusing build directories.

## Dependencies and rollback

The portable SDK adds no third-party runtime or binary assets. The hosted
audio runner requires the existing TEZZ-OS streaming worktree, including
`scratch/test_audio_stream.c`. That fixture is untracked in the nested
checkout. Its SHA-256 starts with `5aab7c9e1d943a93`. The audio report
records the exact C inputs. Preserve them when reproducing this run.

FLAC, LAME, FFmpeg, NumPy, Clang, GCC, QEMU and the Windows graphics
libraries are local testing dependencies. The hardware probe compiles its
own shaders. No tool, codec binary, generated firmware or media payload is
included in the SDK. Any future distribution of those components requires
review of the exact builds, linked libraries and licenses. The hosted
results grant no permission to ship a new codec or replace a driver.

To withdraw T8, remove the new imports and modules together, restore the
pre-T8 core index and project dependency pins, and rerun the inventory
and T7 suite. Retain strict Pi alignment until another build passes the
fault reproduction. No disk migration or Settings update is needed.

## T9 handoff

Proceed with the private SDK and package checks. Version the provider
contracts for media, surface completion and DMA handback separately.
Keep capability negotiation independent for each path. A caller must
retain the software option on a host without device access. The physical
Dell, codec replacements and native device-provider rollout remain gated
on T11 evidence.
