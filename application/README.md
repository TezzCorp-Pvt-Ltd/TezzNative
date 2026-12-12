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

On Debian or Ubuntu, build TEZZC with `libssl-dev`. For Wayland, install `libwayland-dev`, `libwayland-bin`, `wayland-protocols`, and `libxkbcommon-dev`. For X11, install `libx11-dev`, `libxext-dev`, and `libxrender-dev`, with `libxrandr-dev` for per-monitor DPI and `libxi-dev` for XInput 2.2 touch. Install `libfontconfig-dev` and `libfreetype-dev` for Network Meter's styled text. `libpango1.0-dev`, `libglib2.0-dev`, and `libatk-bridge2.0-dev` enable text shaping, portal integration, and accessibility. Use `binutils` and `dpkg-dev` for package creation. The build uses the runtime in `TN_NATIVE_DIR` and writes to `application/linux/`.

Cross-builds can use `TN_METER_HOSTED_C=1` with `TEZZC` set to the host compiler, `CC` set to the target C compiler, and `TN_NATIVE_DIR` set to the target runtime's `bin` directory. The i386 package always uses hosted C and requires a compiler that accepts `-m32`. Install the target linker dependencies and configure `pkg-config` to find their metadata.

```sh
TN_NATIVE_DIR=/path/to/sdk/bin sh application/build_linux.sh
```

## Package a desktop project

Use a stable lowercase app ID and increase the three-part application version
for each release. The Windows builder adds a Start menu shortcut. The Linux
builder installs a desktop entry and a command with the app ID. Both launch
the program with its own installation directory as the working directory.
Bundle read-only files under `assets/` and store user data in per-user storage.

Windows on the target architecture, using WiX 3.14.1 and matching SDK binaries
in `-NativeDir`:

```powershell
./application/build_windows.ps1 -Architecture x64 -NativeDir "$env:TEZZ_SDK_ROOT/bin" `
  -Source C:/projects/notes/src/main.tn -Assets C:/projects/notes/assets `
  -AppId acme-notes -DisplayName "Acme Notes" -AppVersion 1.2.0
```

Use `arm64`, `x64`, or `x86` with matching native binaries.
The builder checks the executable subsystem, PE architecture, and DLL hashes.
It writes the MSI and SHA-256 sidecar to `application/windows/`. Override
that destination with `-OutputDir`. Use a distinct app ID when distributing
independently installed variants. The MSI uses an app-ID-based upgrade code.

The builder defaults to `-InstallScope AllUsers`. Add
`-InstallScope CurrentUser` to build a `-user.msi` for accounts without
administrator privileges. It installs under `%LOCALAPPDATA%\<app-id>` and
adds a shortcut to that user's Start menu. Current-user and all-users
packages have separate upgrade identities. Give the variants distinct
display names when distributing both.

Debian-based Linux:

```sh
TN_NATIVE_DIR="$TEZZ_SDK_ROOT/bin" ./application/build_linux.sh amd64 \
  /path/to/notes/src/main.tn acme-notes "Acme Notes" 1.2.0 /path/to/notes/assets
```

Use `amd64`, `arm64`, or `i386` with a matching runtime. The DEB declares
the glibc minimum inferred from the binaries and the desktop runtime
dependencies. Build against the oldest Linux distribution you intend to
support. Set `TN_APP_DEPENDS` for any additional Debian package dependencies
your app needs. The DEB and SHA-256 sidecar go to `application/linux/`. Override
that destination with `TN_APP_OUTPUT_DIR`.

## Verify a desktop package release

Build the desktop starter twice with the app ID `tezz-desktop-starter` and
display name `TezzNative Desktop Starter`. Use the original assets for
version `1.0.0` and set the caption to `Desktop Starter Upgrade` in the
assets for version `1.0.1`. Keep both packages and their SHA-256 sidecars
in the same directory.

Run the appropriate gate from the source checkout on a test system where
the desktop starter is absent. Use an elevated Windows session for the
all-users MSI. To test the current-user MSI with a standard account, build
both versions with `-InstallScope CurrentUser` and the display name
`TezzNative Desktop Starter (Current User)`. Pass the same scope to the
test. Linux requires a disposable system or chroot with the package's
dependencies available.

For an isolated Windows lifecycle test, build both packages with the same
unique `-AppId` and `-DisplayName`, then pass those values to the test.
The test checks each MSI's identity, version, and installation scope before
running it. Use the full package display name for `-DisplayName`.

```powershell
./TEZZ/tests/gui/desktop_package_windows.ps1 -Architecture x64 -PackageDirectory application/windows
./TEZZ/tests/gui/desktop_package_windows.ps1 -Architecture arm64 -PackageDirectory application/windows -InstallScope CurrentUser
```

```sh
sh TEZZ/tests/gui/desktop_package_linux.sh amd64 application/linux
```

The gates check the installed launcher, private runtime and assets, asset
replacement during an upgrade, and removal. The Windows gate also checks
the Start menu working directory, repair of a missing runtime DLL, and
downgrade rejection.
