# Network Meter v1.0.0

Network Meter is a 148 × 30 topmost overlay that shows live upload and download rates. Drag it by its body. On Windows, choose **Exit** from its notification-area or overlay menu. On Linux, right-click the overlay to exit.

Windows and Linux are built from the same [TezzNative application](../TEZZ/examples/dx/network_meter.tn). The native runtime provides the platform window and interface-counter APIs.

## Liquid glass

Apple’s Liquid Glass uses a clear interior, lensing, and changing specular highlights. Windows Acrylic creates a frosted surface by blurring fine background detail. Network Meter uses a clear center and bends pixels from narrow strips around the capsule’s curved rim. The highlights shift as you drag it. [Apple Liquid Glass](https://developer.apple.com/videos/play/wwdc2025/219/) · [Windows Acrylic](https://learn.microsoft.com/en-us/windows/apps/develop/ui/system-backdrops)

Windows follows the system’s app light or dark mode and honors transparency and high-contrast settings. On Linux, Network Meter uses native Wayland on compositors that expose layer shell and viewporter. X11 or XWayland is available when the desktop provides it. Native Wayland and XWayland use a translucent tint and reflective rim. X11 needs a compositing manager for the transparent center and can refract nearby desktop pixels. Native Wayland follows the desktop appearance portal when available. Linux also honors `GTK_THEME`.

On X11 with RandR, Network Meter scales as you drag it between monitors with different pixel densities. XWayland follows the compositor’s scaling. On native Wayland, the overlay follows its output’s scale and can be dragged within that output with a mouse or touchscreen.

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

On Debian or Ubuntu, build TEZZC with `libssl-dev`. For Wayland, install `libwayland-dev`, `libwayland-bin`, `wayland-protocols`, and `libxkbcommon-dev`. For X11, install `libx11-dev`, `libxext-dev`, and `libxrender-dev`, with `libxrandr-dev` for per-monitor DPI. Install `libfontconfig-dev` and `libfreetype-dev` for Network Meter's styled text. `libpango1.0-dev`, `libglib2.0-dev`, and `libatk-bridge2.0-dev` enable text shaping, portal integration, and accessibility. Use `binutils` and `dpkg-dev` for package creation. The build uses the runtime in `TN_NATIVE_DIR` and writes to `application/linux/`.

Cross-builds can use `TN_METER_HOSTED_C=1` with `TEZZC` set to the host compiler, `CC` set to the target C compiler, and `TN_NATIVE_DIR` set to the target runtime's `bin` directory. The i386 package always uses hosted C and requires a compiler that accepts `-m32`. Install the target linker dependencies and configure `pkg-config` to find their metadata.

```sh
TN_NATIVE_DIR=/path/to/sdk/bin sh application/build_linux.sh
```
