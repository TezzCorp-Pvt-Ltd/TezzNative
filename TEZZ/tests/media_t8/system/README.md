# T8 systems verification

Use the [T6 build inputs](../../network_t6/README.md#build-test-inputs) and a fresh
output directory. Run from the repository root with Python assertions enabled.
The firmware checks require host QEMU system emulators for x86_64 and AArch64.
On Windows, install GCC, objcopy and objdump in WSL with the prefixes
`x86_64-linux-gnu-` and `aarch64-linux-gnu-`. The portable checks also need the
unchanged TEZX SDK VM.

```powershell
$cc = "build/t6/compiler/TEZZC/tezzc.exe"
$rt = "build/t6/rt"
$vm = "TEZZ-OS/build/tezx-n10/sdk/bin/sdk.iso"
$tests = "TEZZ/tests/media_t8"
$out = "build/t8/repro"
python -B "$tests/check.py" --case system_layout --case system_ownership --tezzc $cc --runtime-dir $rt --guest $vm --full --out "$out/system"
python -B "$tests/system_host/check.py" --tezzc $cc --out "$out/firmware"
```

## What passed

| Scope | Evidence | Limit |
| --- | --- | --- |
| [Layout](layout.tn) and [ownership](ownership.tn) | 20 Windows x64, 20 Linux x64 and 24 TEZX differential checks, plus four TEZX guest runs. Each exits 42 with no output. | Single-owner sequences. No multicore contention measurement. |
| Freestanding C reference | A 32-byte little-endian descriptor aligned to eight bytes with offsets 0, 1, 2, 4, 8 and 16. C checks the fields and writes a payload value read back by TezzNative. | Specific descriptor only. Use the hardware ABI's 64-bit argument slots across this boundary. |
| PC QEMU | Timer IRQ0 entered the existing assembly handler and returned via `iretq`. No ticks accrued during the masked check. After re-enabling IRQs, the counter advanced by at least eight during a 12 ms delay. | Single virtual CPU. The [test loader](../system_host/qemu_pc.S) adapts QEMU's Multiboot 1 entry to an empty Multiboot 2 information list. GRUB and installation remain separate checks. |
| Pi 3B QEMU | Eight alternating writes and readbacks on GPIO 17 through volatile MMIO. The HAL rejected a reserved pin and a write to an input. IRQ mask transitions passed. | No IRQ delivery test on Pi. No physical pin or electrical timing measurements. |
| Ordering | Portable atomic store, fence, compare-exchange, add and load. The C probe uses release/acquire publication, a sequentially consistent fence and handoff barriers (`mfence` or `dmb sy`). The Pi HAL uses `dsb`. | The C probe simulates a device with a synchronous CPU operation. Physical DMA, cache coherence and IOMMU operation need a real provider. |
| SIMD and intrinsics | Both guests passed byte swap, scalar and SIMD saturated addition with an offset of one byte, a 53-byte length and two guard bytes. SSE2 and NEON instructions appear in disassembly. | Scalar selected explicitly with compiler auto-vectorization off. Three 16-byte vector blocks plus five scalar bytes, or 53 scalar bytes. Pi stages blocks in aligned scratch memory. No throughput claim. |

The [firmware runner](../system_host/check.py) generates freestanding C IR and
links the [C reference](../system_host/probe.c) with the existing
[hardware runtimes](../../../../TEZZC/runtime/hardware/README.md). It records
commands, hashes, toolchains and timing in `report.json`. Each target also
retains `instructions.txt`, `serial.log` and `qemu.log`. Both reported
`TEZZ_HW_EXIT=0` with GCC 15.2.0. One run took 0.220 s for PC (30,744-byte
`pc.elf`) and 0.082 s for Pi (18,669-byte `kernel8.img`). Wall time includes
emulator startup and teardown, excluding compilation.

Pi's MMU is off. An initial boot raised an alignment fault during a compiler
generated vector load from an eight-byte-aligned descriptor. The runner
requires `-mstrict-align` in the shared [Pi profile](../../../../tools/hardware/profiles.py)
to prevent regression. The scoped assembly, volatile operations and SIMD
intrinsics stay in the firmware and C boundary. No general TezzNative
inline assembly or volatile qualifier is introduced. AVR and RISC-V retain
their existing profile limits and were outside these runs.

## Using core.dma

[The helper](../../../lib/core/dma.tn) tracks one provider-owned mapping
without allocating memory. The caller serializes all access, keeps one
zero-initialized `DmaMapping{}` and preserves the borrowed context and
callback until `unbind` succeeds. Never copy or reset a live descriptor.

1. Bind an existing mapping. Coherent mappings use a line size of one.
   Noncoherent mappings need a power-of-two line size from 2 to 4096 bytes,
   an aligned base and a whole number of private lines.
2. Call `prepare` with a nonempty byte span. The callback receives
   `(context, action, first, length)` and returns zero on success. Cache
   operations cover the outward-rounded span. Transmit cleans, receive or
   bidirectional cleans and invalidates, then release orders the submission.
   Submit only the original span and only with a positive token.
3. Leave the entire mapping to the device. Call `complete` only after the
   device reports completion. For an aborted submission or timeout, call
   `cancel`. The provider must first acknowledge quiescence.
4. Handback requires acquire and, for noncoherent device writes, invalidation.
   Failed handback keeps the mapping unavailable. Retry with the same token.
   Unbinding preserves the generation so stale completions cannot reclaim
   a newly bound mapping. `cpu_owned` indicates when reuse is permitted.

The provider must implement the hardware-specific cache and ordering actions.
The portable test traces their order and injects failures. A CPU atomic fence
alone cannot perform cache maintenance. The toolchains and emulators are
test dependencies. Review runtime and linked support-library licenses before
distributing firmware. No firmware binaries are bundled here.
