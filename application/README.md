# Network Meter v1.0.0

Network Meter is a 148 × 30 topmost overlay that shows live upload and download rates. Drag it by its body. On Windows, choose **Exit** from its notification-area or overlay menu. On Linux, right-click the overlay to exit.

Windows and Linux are built from the same [TezzNative application](../TEZZ/examples/dx/network_meter.tn). The native runtime provides the platform window and interface-counter APIs.

## Liquid glass

Apple’s Liquid Glass uses a clear interior, lensing, and changing specular highlights. Windows Acrylic creates a frosted surface by blurring fine background detail. Network Meter uses a clear center and bends pixels from narrow strips around the capsule’s curved rim. The highlights shift as you drag it. [Apple Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/) · [Windows Acrylic](https://learn.microsoft.com/en-us/windows/apps/develop/ui/system-backdrops)

Windows follows the system’s app light or dark mode and honors transparency and high-contrast settings. The Linux installer supports X11 and XWayland. X11 needs a compositing manager for the transparent center. XWayland displays the tint and rounded highlights and does not sample the surrounding desktop. Linux follows GNOME’s light or dark setting when available and honors `GTK_THEME`.

On X11 with RandR, Network Meter scales as you drag it between monitors with different pixel densities. XWayland follows the compositor’s scaling.

## Packages

| Processor | Windows installer | Linux installer |
| --- | --- | --- |
| ARM64 | [MSI](https://tezznative.org/download/network-meter/network-meter-1.0.0-windows-arm64.msi) | [DEB](https://tezznative.org/download/network-meter/network-meter-1.0.0-linux-arm64.deb) |
| x64 | [MSI](https://tezznative.org/download/network-meter/network-meter-1.0.0-windows-x64.msi) | [DEB](https://tezznative.org/download/network-meter/network-meter-1.0.0-linux-amd64.deb) |
| x86 (32-bit) | [MSI](https://tezznative.org/download/network-meter/network-meter-1.0.0-windows-x86.msi) | [DEB](https://tezznative.org/download/network-meter/network-meter-1.0.0-linux-i386.deb) |

On Windows, open the MSI and launch **Network Meter** from Start. The installer includes the matching `tnrt.dll` and the console-free executable. On a Debian-based system with glibc 2.43 or newer, run `sudo apt install ./network-meter-1.0.0-linux-amd64.deb`, substituting your architecture, then open **Network Meter** or run `tezz-network-meter`. Each download has a companion `.sha256` file.

## Build from source

On Windows, supply a directory containing `tezzc.exe` and `tnrt.dll` built from the same TEZZC revision for your target. The build uses WiX 3.14 and writes to `application/windows/`.

```powershell
.\application\build_windows.ps1 -Architecture arm64 -NativeDir C:\path\to\sdk\bin
```

On Debian or Ubuntu, build TEZZC with `libssl-dev`, `libx11-dev`, `libxext-dev`, and `libxrender-dev`, then pass the installed runtime's `bin` directory as `TN_NATIVE_DIR`. Optional build packages include `libxrandr-dev` for per-monitor DPI, `libfontconfig-dev` and `libfreetype-dev` for styled fonts, `libpango1.0-dev` for text shaping, `libglib2.0-dev` for portal dialogs, and `libatk-bridge2.0-dev` for accessibility. Use `binutils` and `dpkg-dev` for package creation. The build writes to `application/linux/`. When building for i386 from x64, set `TEZZC` to the host compiler and `TN_NATIVE_DIR` to the directory containing the i386 runtime. Use a `CC` that accepts `-m32`, install the target linker dependencies, and configure `pkg-config` to find the target libraries.

```sh
TN_NATIVE_DIR=/path/to/sdk/bin sh application/build_linux.sh
```
