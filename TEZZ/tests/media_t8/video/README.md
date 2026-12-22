# T8 video

The [software video module](../../../lib/media/video.tn) reads and writes
a bounded YUV4MPEG2 profile. [Timeline and subtitle operations](../../../lib/media/videotime.tn)
also accept externally timed frames. They run in the caller's process
without file handles, heap allocation, interrupts or OS video services.

## Format matrix

| Container or interface | Codec and profile | Dimensions or timing | Read | Write |
| --- | --- | --- | --- | --- |
| YUV4MPEG2 | Progressive 8-bit planar Y, Cb, Cr, 4:2:0, BT.601 limited | Even 2 × 2 through 3840 × 2160, fixed rate | Header, packet location, decode, seek | Header and independent frame packets |
| Raw I420 | Same color profile | Even 2 × 2 through 3840 × 2160 | XRGB32 output, nearest chroma | XRGB32 input, 2 × 2 chroma averaging |
| Timestamped provider frames | Caller-owned tokens with PTS and duration | Variable intervals, reorder depth 0–7 | Audio-clock scheduling | No variable-rate container mux |
| Timed UTF-8 cues | Up to 8 tracks, 16 cues per page | Up to 191 bytes per cue | Track selection and lookup | No subtitle file serializer |
| YUV4MPEG2 extensions | Interlaced, non-square pixels, non-JPEG chroma siting, high bit depth or frame tags | Any | Unsupported | Unsupported |
| MP4, WebM, MKV, AVI, transport streams | AVC, HEVC, VP8, VP9, AV1, MPEG-2, MJPEG | Any | Unsupported | Unsupported |
| Hardware codecs, DRM, physical scanout, SRT and WebVTT parsing | All | Any | Unsupported | Unsupported |

**Evidence.** The hosted fixture tests both directions at 64 × 36,
640 × 360, 1920 × 1080 and 3840 × 2160. The portable fixtures test
4 × 2 conversion, row padding, export, malformed headers, short buffers,
overlap, frame corruption and timeline behavior. Other sizes within the
profile are accepted by the dimension checks. Resolution acceptance alone
does not establish playback speed.

## Ownership, framing and limits

1. For [YUV4MPEG2](https://manpages.ubuntu.com/manpages/resolute/man5/yuv4mpeg.5.html)
   read up to 256 bytes of the stream prefix. Pass the available prefix
   bytes and actual total file length to `media.video.demux`. Require
   `W`, `H`, `F` and `Ip`. Accept `A1:1` or unknown `A0:0`, and `C420jpeg`
   or `C420`. Absent chroma uses JPEG siting. The only accepted extension
   tags are `XYSCSS=420JPEG` and `XCOLORRANGE=LIMITED`. Supply limited
   range BT.601 input when metadata is absent. Color primaries, full range
   and transfer functions are never inferred from resolution.
2. Locate a packet with `offset` and read exactly `packet_size` bytes into
   a caller-owned buffer. A packet starts with the five characters `FRAME`
   followed by LF. Each `decode_frame` checks the marker before touching
   output. The profile excludes frame metadata so every packet is the same
   length. Header validation checks length and count. It cannot detect a
   damaged payload with a valid size. Validate each fetched packet.
3. Supply 4-byte aligned, pitched XRGB32 rows. Byte capacities must cover
   the full pitch of each row. Storage for metadata, source and destination
   must stay live and disjoint. `decode420` writes `0x00RRGGBB`. `encode420`
   ignores the upper byte. Each returns zero or a negative status. The
   [BT.601 transform](https://registry.khronos.org/DataFormat/specs/1.4/dataformat.1.4.pdf#page=218)
   uses integer coefficients. A round trip through 4:2:0 is lossy.
   At 3840 × 2160 a tight XRGB surface and one tagged packet require
   33,177,600 and 12,441,606 bytes respectively. The host can reuse the
   input packet buffer for export after decoding. TEZX memory and stream
   providers still govern feasible sizes on a particular device.
4. For cooperative decoding, call `decode420_rows` with the same full
   image buffers, a zero-based starting row and a positive row count.
   Adjacent calls may split a chroma pair. Each call checks the complete
   spans and preserves all other rows. Keep input immutable, discard
   partial output on cancellation and present only after the worker
   finishes. See the [worker example](../graphics/playback.tn).
5. For export write `export_header` once, then append the positive byte
   count returned by each `export_frame` in presentation order. Check each
   write and publish only after all packets succeed. No partial packet
   should be published after cancellation or a failed write.
6. `time_us` computes each frame boundary from the exact rational rate.
   `seek` finds the containing interval by binary search. The format accepts
   1–240 fps, denominator 1–10,000, at most 1,000,000,000 frames. The
   [long-file test](y4m.tn) checks 64-bit offsets and timestamps for a
   logical 18,000,000,045-byte file without allocating a file of that size.

## Audio synchronization

Use one zero-initialized `VideoTimeline` per decoder. Call `reset` for
start, seek or output-route change. Pass the resulting epoch to `push`,
`poll` and `finish`. A new epoch invalidates pending tokens. The caller
owns and releases the underlying buffers. Resetting or cancelling must
also stop the upstream decoder. The eight entries hold metadata only.

Queue positive tokens with nonoverlapping half-open presentation spans,
in decode order. A full queue returns `VIDEO_CAPACITY`. Set the required
reorder depth up front. After `finish`, remaining frames can drain below
that depth. Poll with the monotonically increasing count of PCM sample
frames already heard since the last reset. Exclude queued output latency.
The clock accepts 8–384 kHz and an origin in microseconds.

- `VIDEO_WAIT` with a positive delay means the next frame is early.
  A zero delay requests more data or an end-of-input notification.
- `VIDEO_DISPLAY` consumes one due token. `VIDEO_DROP` returns one expired
  token for release. Poll again at the same sample count to catch up.
- `VIDEO_END` means the finished queue has drained. Negative validation or
  epoch errors carry no token.

Use `audio_index` on both ends of each time span to select contiguous PCM
frames. The [clock fixture](clock.tn) checks reordering, unequal intervals,
expiry, backpressure, a rate change on seek and stale callbacks.
`add_cue` copies validated UTF-8 into a bounded subtitle page. Track zero
disables subtitles. Select the active cue with `cue_at` at the heard audio
time. Reload the page on seek. Same-track cue overlap is rejected.

## Reproduce the independent host check

From the repository root, use a fresh output directory and the Windows x64
compiler and runtime from the T7 setup. The test uses Python with NumPy
and a local FFmpeg executable. Pass `--ffmpeg PATH` or use the executable
from an installed `imageio_ffmpeg` package. No network or user media is
required.

```powershell
python -B TEZZ/tests/media_t8/video_host/check.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --runtime-dir build/t6/rt --out build/t8/video-replay
```

The [host checker](../video_host/check.py) invokes FFmpeg to multiplex
synthetic planar bytes and unpack TezzNative exports. NumPy separately
compares every converted channel, including vertical and horizontal chroma
averages. The [host program](../video_host/probe.tn) also seeks in reverse
frame order and reassembles 48 kHz stereo PCM slices. A Python rational
clock independently predicts every byte. Audio is a separate synthetic
track. The Y4M profile carries video alone.

**Measured on the Windows development host.** Both default and combined IR
builds matched 11,075,328 pixels and 19,221 stereo PCM sample frames each
using NumPy 2.5.3 and FFmpeg 9.0.2. The maximum discrepancy against a
floating-point BT.601 decode was under 0.771 channel levels. Both directions
matched the integer models exactly. The following single-run averages
include conversion and packet handling, excluding allocation, disk I/O,
FFmpeg, scheduling and display.

| Dimensions | Frames | Default decode / encode ms | All IR passes decode / encode ms |
| --- | ---: | ---: | ---: |
| 64 × 36 | 7 | 0.073 / 0.068 | 0.087 / 0.069 |
| 640 × 360 | 3 | 1.539 / 2.464 | 2.123 / 2.607 |
| 1920 × 1080 | 1 | 16.160 / 22.008 | 21.809 / 23.409 |
| 3840 × 2160 | 1 | 64.478 / 98.406 | 87.327 / 93.435 |

The first default implementation took 64.643 ms to decode the 1080p
sample. Sharing chroma terms across paired pixels and using an 832-byte
local saturation table reduced that sample to 16.160 ms. All output
digests stayed identical. The 4K software sample still exceeds the
33.3 ms budget for 30 fps. Actual playback also needs scheduling and
presentation time.
The implementation adds no external runtime codecs. NumPy,
`imageio_ffmpeg` and the locally installed FFmpeg build are test tools only.
No binaries from those projects are included or linked into the SDK.
Check the exact FFmpeg build's license and enabled libraries before any
future distribution decision.
