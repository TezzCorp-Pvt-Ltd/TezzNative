# Reproduce the T8 checks

See the [phase report](../../../docs/TEZX_T8_MEDIA.md) for the tested
profile, measurements and outstanding physical work. Run from the repository
root on Windows with Python assertions enabled. Give every runner a fresh
output directory. Each writes a local `report.json`. Synthetic fixtures require
no customer files, SSH sessions or raw disk access.

## Inputs

Use the [T6 build setup](../network_t6/README.md#build-test-inputs) for the
x64 compiler, Windows DLL, Linux x64 library and unchanged TEZX SDK ISO.
The portable matrix also needs WSL with Linux x64 execution and QEMU.
The additional runners have separate dependencies.

- [Audio](audio/README.md) uses the local TEZZ-OS streaming worktree,
  including its existing `scratch/test_audio_stream.c` and C headers,
  Clang, FLAC and LAME. The host tests replay to a memory sink.
- [Video](video/README.md) uses NumPy and FFmpeg. Pass `--ffmpeg PATH` if
  the `imageio_ffmpeg` Python package is unavailable.
- [Graphics](graphics/README.md) uses a Python reference. For hardware
  readback, provide LLVM-MinGW `clang++`, the Windows D3D11, DXGI and
  D3DCompiler development files, and hardware supporting feature level 11.
  The software-only run needs none of these graphics dependencies.
- [Systems](system/README.md) needs x86-64 and AArch64 QEMU system
  emulators and both Linux cross toolchains in WSL.

## Commands

```powershell
$cc = (Resolve-Path "build/t6/compiler/TEZZC/tezzc.exe").Path
$rt = (Resolve-Path "build/t6/rt").Path
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
$tests = "TEZZ/tests/media_t8"
$out = "build/t8/repro"
python -B "$tests/check.py" --tezzc $cc --runtime-dir $rt --guest $vm --out "$out/matrix" --full
python -B "$tests/audio_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/audio"
python -B "$tests/video_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/video"
python -B "$tests/graphics_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/software" --software-only
python -B "$tests/graphics_host/check.py" --tezzc $cc --runtime-dir $rt --out "$out/graphics" --require-gpu
python -B "$tests/system_host/check.py" --tezzc $cc --out "$out/firmware"
python -B TEZZ/tests/core_t3/inventory.py --tezzc $cc --out "$out/inventory"
python -B TEZZ/tests/gui_t7/check.py --tezzc $cc --runtime-dir $rt --guest $vm --out "$out/gui"
```

Check each command's exit status. The [portable runner](check.py) checks the
module indexes and lock pins before calling the T2 differential harness.
All ten programs must exit 42 without output. A complete qualification
includes `--full` for individual optimization passes and `--guest` to
boot the default and combined TEZX images. Select a subset for debugging
with repeated `--case`, for example `--case graphics_playback`.

Windows and Linux use ten builds per program. TEZX adds two backend
configurations. The guest counts are separate from the TEZX probes.
The hardware and software graphics reports explicitly distinguish a
matched GPU from unavailable or skipped hardware. Preserve those statuses
when comparing results between machines.
