# TEZZOS GUI boot and driver integration

TEZZ KERNAL, the x64 kernel in [TEZZOS](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS),
mounts TezzNative widgets in the framebuffer supplied by the TEZZOS UEFI loader
or the [TEZZOS BIOS loader](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/blob/main/boot/bios.s). Its `desktop` command uses the kernel allocator, timer,
i8042 and USB HID input, and the kernel VFS. Notes can persist across boots
when TEZZFS is mounted at `/home`.
[TEZZOS integration guide](https://github.com/TezzCorp-Pvt-Ltd/TEZZ-OS/blob/main/docs/tezz_desktop.md).

The TEZZOS framebuffer compositor opens Notes and System in separate surfaces.
Use F2 or the taskbar to open System, Alt+Tab to switch windows, and drag a
title bar to move a window. Esc closes System or returns from Notes to the
shell. [Download the TEZZOS x64 ISO](https://tezznative.org/download/tezzos/0.1.0/tezzos-x64.iso) or the
[owner-enrolled UEFI Secure Boot ISO](https://tezznative.org/download/tezzos/0.1.0/tezzos-x64-secure.iso).

USB 2 boot keyboards and mice can be unplugged and reconnected during a TEZZOS
session. Disconnect clears held keys and pointer buttons, so text entry and
window dragging resume when devices reconnect.

Drag the lower-right handle to resize a TEZZOS window. The compositor shows
the proposed bounds during the drag and reflows the controls on release.
Escape cancels the resize.

Use the title-bar buttons or Alt+F9 and Alt+F10 to minimize and maximize.
Select the taskbar entry to bring a minimized window back. Restoring a
maximized view returns it to its previous size and position.

The [reference desktop](../TEZZ/examples/tezzos/desktop.tn) uses the same
TezzNative widgets, layout, focus, and editing API as hosted apps. It runs
without a C runtime, desktop libraries, or an installed operating system.
The compiler lowers the TezzNative program to C IR, and the builder links
the target hardware adapter into a relocatable PE EFI application.

| Target | Firmware mode | Post-firmware QEMU target |
| --- | --- | --- |
| x64 | GOP, UEFI keyboard, pointer protocols or USB boot mouse | Q35 mapped framebuffer and i8042 PS/2 keyboard and mouse |
| ARM64 | GOP, UEFI keyboard, pointer protocols or USB boot mouse | QEMU virt RAM framebuffer and VirtIO MMIO keyboard and mouse |

Firmware mode publishes dirty rectangles and restores the cursor's previous
background after movement. It accepts UTF-16 console text, assembles surrogate
pairs, and normalizes keyboard and pointer state into `GuiEvent` records.
Firmware waits wake for timers or input. The USB boot-mouse path uses a
bounded interrupt read with timed polling and restores the previous USB
protocol on exit.

Handoff validates the QEMU platform, obtains the current memory map, calls
`ExitBootServices`, and starts the native input driver. It writes a mapped
framebuffer directly through `runtime/gui_scanout.c`. That provider validates
the mapping, stride, source allocation, color masks, and write bounds.
The raw seat driver handles button transitions, wheel input where available,
modifier state, and a US keyboard layout. The reference holds its inherited
memory mappings and polls input with interrupts masked.

## Build and verify

Run these commands from a TezzNative source checkout with `tezzc`, Python 3,
Clang, LLD, QEMU, and EDK II firmware. Use the matching firmware code and
variable-store images supplied by your QEMU distribution.

```sh
python tools/tezz_hw.py uefi-gui --arch x64 --compiler /path/to/tezzc --out build/tezzos/firmware-x64
python tools/tezz_hw.py uefi-gui --arch arm64 --compiler /path/to/tezzc --out build/tezzos/firmware-arm64
python tools/tezz_hw.py uefi-gui --arch x64 --compiler /path/to/tezzc --out build/tezzos/kernel-x64 --handoff
python tools/tezz_hw.py uefi-gui --arch arm64 --compiler /path/to/tezzc --out build/tezzos/kernel-arm64 --handoff
```

Windows Python accepts a Windows compiler path such as
`TEZZC/bin/tezzc.exe`. Each output has an `EFI/BOOT/BOOTX64.EFI` or
`EFI/BOOT/BOOTAA64.EFI` application, plus the build report and image SHA-256.
Pass `--source path/to/main.tn` to build a different freestanding GUI using
the same adapter and application entry point.

```sh
python tools/tezz_hw.py verify-uefi-gui --arch x64 --out build/tezzos/kernel-x64 --firmware /path/to/OVMF_CODE.fd --vars /path/to/OVMF_VARS.fd
```

Run the verifier for the reference source with either architecture and either
build mode. It launches an isolated QEMU guest, captures the framebuffer, and
injects keyboard and mouse events through QMP. The checks cover first paint,
a timer wakeup, typing, Backspace, Tab and Enter, cursor movement, click
activation, and exit. Firmware mode returns to the boot manager. Handoff mode
stops the guest application and leaves a completion pixel in the framebuffer.

## Verified virtual boards

Each row passed on QEMU 10.2.0 with 384 MiB RAM and networking disabled.
The x64 reference runs on Q35. The ARM64 reference uses the virt board
with a Cortex-A57 CPU. The ARM64 row covers the reference desktop only.

| Target | Execution | Display | Input |
| --- | --- | --- | --- |
| x64 | UEFI | GOP, 1280 ? 800 | xHCI USB keyboard and mouse with i8042 disabled |
| x64 | After handoff | Mapped framebuffer, 1280 ? 800 | i8042 PS/2 keyboard and mouse |
| ARM64 | UEFI | VirtIO GPU PCI via GOP, 1280 ? 800 | xHCI USB keyboard and mouse |
| ARM64 | After handoff | RAM framebuffer, 800 ? 600 | VirtIO MMIO keyboard and mouse |

The linker sets the PE timestamp to zero. Two builds of each image with
the same source and toolchain produced identical SHA-256 hashes. The
verifier checks image identity before boot. It checks the first paint,
timer, three separate edits, exact restoration of the previous field
after Backspace, Tab and Enter, pointer movement, click and exit. A
mismatched image failed before launch and invalidated the old run report.

The output directory contains `uefi-run.json` after success. It records
the emulator version, virtual hardware, firmware and variable-template
hashes, image digest, display dimensions and checks. Rebuild and verify
in separate output directories for the two execution modes.

## Kernel integration boundary

The SDK includes the scanout code, event records, driver sources, and the
reference application. Call `app_open_surface` with a mapped XRGB drawing
buffer, deliver normalized seat events on the GUI thread, and publish the
damage rectangles to the scanout provider.

TEZZOS provides the x64 kernel integration. The firmware reference continues to
exercise ARM64 and x64 in QEMU. Native ARM64 TEZZOS boot, physical device
verification, and vendor display drivers remain open. The Windows and Linux
desktop suites exercise their respective GPU and host input drivers.

[UEFI console protocols](https://uefi.org/specs/UEFI/2.11/12_Protocols_Console_Support.html) ·
[UEFI boot services](https://uefi.org/specs/UEFI/2.11/07_Services_Boot_Services.html) ·
[VirtIO transport and input](https://docs.oasis-open.org/virtio/virtio/v1.3/virtio-v1.3.html)
