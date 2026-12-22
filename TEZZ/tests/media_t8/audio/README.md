# T8 audio

[media.audio](../../../lib/media/audio.tn) consumes decoded, interleaved
signed PCM16. [media.audio_wave](../../../lib/media/audio_wave.tn) reads and
writes a bounded RIFF PCM16 profile. Both modules run without a hosted
decoder, playback device or heap. The supplied [host driver](../audio_host/render.tn)
demonstrates feeding decoded blocks, refilling a sink, and keeping an export
independent of playback effects.

## Ownership and units

1. One owner serializes operations on a zero-initialized `AudioStream`.
   Call `open` with source rate and channels, route, sink rate and channels,
   and queue capacity in frames. The accepted rates are 8,000 through
   96,000 Hz. Input and output independently support mono or stereo.
   Queue capacity is 13–2,048 frames. Thirteen accommodates the worst rate
   ratio and fractional lookahead. The object always reserves its full
   8,384 bytes on x64.
2. Keep the positive source ticket returned by `open`. Check `status` for
   the sink ticket, room and playhead. `push` copies a whole block or
   rejects it without partial consumption. Mark the final block, or push
   zero frames with `final=true` to finish. A final short interval
   extends the last sample when interpolating and averages only the
   remaining valid samples when reducing the rate.
3. Supply aligned, disjoint buffers with the indicated lengths throughout
   each call. Capacities in the PCM API count individual samples. Positions,
   block counts and the return value of `refill` count frames. One
   stereo frame occupies two samples or four bytes. `refill` accepts
   1–2,048 frames. Its return value counts rendered frames before padding.
   The unused tail becomes silence on underflow or end of stream. A
   disconnected route writes silence and returns `AUDIO_OFFLINE` while
   preserving queued samples. Insufficient capacity or a stale sink returns
   an error before writing. Check the return status before submitting a buffer.
4. Replace a device with `route` and the current sink ticket. Its new
   sink ticket invalidates late callbacks. Unread PCM and source position
   remain in the stream. The phase converts to the new rate with less than
   one new phase unit of rounding. `seek` resets the ring and filter history
   and invalidates both tickets. Position the actual decoder at the requested
   frame before sending data with the returned source ticket. `cancel`
   stops the stream and rejects late work. Do not re-zero the object while
   tickets can still be in circulation.
5. `preset` provides flat, bass, speech and bright settings. `equalize`
   takes three linear gains between 0 and 2,048, with 1,024 at unity.
   The crossover filters use Q16 arithmetic. Internal Q26 gains preserve
   fractional steps throughout a five-millisecond ramp from the current
   gains. Output saturates to PCM16.
   `dry` copies pre-effect samples for export. `waveform` returns one
   minimum and maximum across all channels for each output bin. Both process
   at most 4,096 samples per call.

The real-time operation is `refill`. Keep codec, I/O, queue management and
file publication on the owner or producer side. A concurrent host needs its
own handoff mechanism. The core does not synchronize simultaneous mutation.
The software resampler uses rational phase with linear interpolation on
expansion and interval averaging on reduction. Use a separately qualified
band-limited provider for mastering.

## Tested formats and limits

| Source | Decode and playback tested | Export tested |
| --- | --- | --- |
| WAV PCM16 little-endian | Native RIFF parser, frame-range reader and stream. Existing C player also exercised. | Native canonical WAV header and PCM16 blocks. The C player also exported WAV and FLAC. |
| FLAC stereo 44.1 kHz, 16-bit | Existing TEZZOS C decoder, then a PCM16 handoff to the native stream | C WAV and FLAC, native WAV from decoded PCM |
| MP3 stereo 44.1 kHz, LAME V3 | Existing TEZZOS C decoder and player, then native PCM playback including padding | C WAV and FLAC, native WAV from decoded PCM. MP3 encoding is outside this profile. |

The native RIFF parser requires a complete borrowed span matching the RIFF
length. It allows up to 256 padded chunks and requires one PCM format chunk
before the single data chunk. `read` decodes at most 2,048 frames per request.
`header` takes the exact frame count and checks the 32-bit RIFF limit.
`write` accepts at most 4,096 samples per call. Keep the source span immutable
for the parsed metadata's lifetime. RF64, compressed WAV, multichannel surround
and direct portable FLAC or MP3 bitstream codecs remain outside this profile.

## Verification

The [matrix runner](../check.py) includes [stream](stream.tn),
[filter](filter.tn) and [wave](wave.tn). These exercise rejected short buffers,
missing output devices, route replacement, cancellation, positions above
2³² frames, wrapping and packet boundaries, gain ramps through all 480
frames at 96 kHz, saturation, waveform bins, dry output, malformed and
out-of-order chunks, odd padding, unaligned source bytes and truncation.

Run the additional [host checks](../audio_host/check.py) from the repository
root on Windows with Python assertions enabled, the unchanged TEZZ-OS
streaming worktree, Clang, FLAC and LAME on PATH and fresh output.
The existing `scratch/test_audio_stream.c` and stream headers are local
TEZZ-OS inputs. A clean checkout of its base commit alone lacks these
files. The runner checks availability and records provider digests.

```powershell
python -B TEZZ/tests/media_t8/audio_host/check.py --tezzc build/t6/compiler/TEZZC/tezzc.exe --runtime-dir build/t6/rt --out build/t8/audio-repro
```

The host test generates a stereo tone and a partial final block. Python PCM
matches both WAV and FLAC playback exactly. The MP3 fixture passes the
existing decoder's spectral check at 440 Hz. A separate FLAC tool decodes
each C export for comparison. The hosted native driver reads the resulting
WAV, renders 257-frame input blocks to a memory sink and exports a dry copy
while bass EQ is active. The test compares every dry sample and checks
48 kHz output against direct timestamp interpolation in Python. The process
uses a two MiB fixture buffer. That limit applies to the host driver only.

The IR audit follows every call reachable from `refill`. It accepts only
bounded scalar operations, stack temporaries, bounds checks and calls to
four local helpers. It rejects indirect calls and external allocators.
This is evidence at the compiler IR boundary. Actual hardware callbacks,
device interrupts and physical audio timing still require T11 tests.

A Windows x64 default-build sample measured these wall times around refill
alone, including silence padding to 622 frames per call. The numbers exclude
file I/O, waveform generation, decoder time and physical presentation.
See the generated `report.json` for optimized runs and peak call times.

| Decoded source | Frames | Flat playback | 48 kHz resampling |
| --- | ---: | ---: | ---: |
| WAV | 264,703 | 18.07 ms | 23.25 ms |
| FLAC | 264,703 | 17.67 ms | 22.94 ms |
| MP3 | 266,112 | 17.76 ms | 23.01 ms |

## Dependencies

The portable code adds no external library. The hosted tests use the
unchanged [stream harness](../../../../TEZZ-OS/scratch/test_audio_stream.c),
[MP3 harness](../../../../TEZZ-OS/scratch/test_mp3_decode.c) and
[decoder](../../../../TEZZ-OS/drivers/mp3_decode.c). Clang 21.1.8,
FLAC 1.5.0 and LAME 3.100 were invoked as local test tools. No codec
binaries or generated media are distributed with the SDK. A release
bundling separate tools or codecs needs its own license review.
