#!/bin/sh
set -eu

app=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(dirname -- "$app")
architecture=${1:-$(dpkg --print-architecture)}
version=$(sed -nE 's/^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"([0-9]+\.[0-9]+\.[0-9]+)".*/\1/p' "$root/version.json")
case "$architecture" in
    amd64) machine='Advanced Micro Devices X86-64' ;;
    arm64) machine='AArch64' ;;
    i386) machine='Intel 80386' ;;
    *) echo "Unsupported Debian architecture: $architecture" >&2; exit 2 ;;
esac
test -n "$version"

output="$app/linux"
mkdir -p "$output"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
package="$work/package"
private="$package/usr/lib/tezz-network-meter"
binary="$private/tezz-network-meter"
mkdir -p "$private"
mkdir -p "$package/DEBIAN" "$package/usr/bin" "$package/usr/share/applications" "$package/usr/share/doc/tezz-network-meter"

native=${TN_NATIVE_DIR:?Set TN_NATIVE_DIR to the directory containing the target libtnrt-native.so}
compiler=${TEZZC:-$native/tezzc}
source="$root/TEZZ/examples/dx/network_meter.tn"
runtime="$native/libtnrt-native.so"
test -x "$compiler"
test -f "$runtime"
runtime_deps=$(LC_ALL=C readelf -d "$runtime")
x11=
if printf '%s\n' "$runtime_deps" | grep -q 'libX11.so.6'; then
    x11=', libx11-6, libxext6, libxrender1'
fi
if test -z "$x11" && ! printf '%s\n' "$runtime_deps" | grep -q 'libwayland-client.so.0'; then
    echo 'Build the target runtime with X11 or Wayland development libraries before packaging.' >&2
    exit 1
fi
# Resolve the checkout's .tn modules and the selected architecture's runtime together.
mkdir -p "$work/sdk/bin"
ln -s "$root/TEZZ/lib" "$work/sdk/lib"
cp "$root/version.json" "$work/sdk/version.json"
ln -s "$(realpath "$runtime")" "$work/sdk/bin/libtnrt-native.so"
export TEZZ_SDK_ROOT="$work/sdk"
if test "$architecture" = i386 || test "${TN_METER_HOSTED_C:-0}" = 1; then
    if test "$architecture" = i386; then set -- -m32; else set --; fi
    "$compiler" buildir "$source" "$work/meter.c" --target hosted-c
    "${CC:-cc}" "$@" -O2 -fstack-protector-strong -fPIE -pie -Wl,-z,relro,-z,now '-Wl,-rpath,$ORIGIN' \
        "$work/meter.c" "$(realpath "$runtime")" ${LDFLAGS:-} -o "$binary"
    cp "$runtime" "$private/libtnrt-native.so"
elif test "$architecture" = arm64; then
    "$compiler" buildexe "$source" "$binary" --target linux-arm64 --verify
else
    "$compiler" buildexe "$source" "$binary" --target linux --verify
fi
chmod 755 "$binary"
for elf in "$binary" "$private/libtnrt-native.so"; do
    actual=$(LC_ALL=C readelf -h "$elf" | sed -n 's/^[[:space:]]*Machine:[[:space:]]*//p')
    if test "$actual" != "$machine"; then
        echo "Expected $machine, got $actual in $elf" >&2
        exit 1
    fi
done
ln -s ../lib/tezz-network-meter/tezz-network-meter "$package/usr/bin/tezz-network-meter"
glibc=$(LC_ALL=C readelf --version-info "$binary" "$private/libtnrt-native.so" | sed -nE 's/.*Name: GLIBC_([0-9.]+).*/\1/p' | sort -V | tail -n 1)
test -n "$glibc"
fonts=
monitors=
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -q 'libXrandr.so.2'; then
    monitors=', libxrandr2'
fi
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -q 'libfontconfig.so.1'; then
    fonts=', libfontconfig1, libfreetype6'
fi
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -q 'libpangocairo-1.0.so.0'; then
    fonts="$fonts, libpangocairo-1.0-0, libpango-1.0-0, libcairo2"
fi
glib=
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -Eq 'lib(gio|gobject|glib)-2.0.so.0'; then
    glib=', libglib2.0-0t64 | libglib2.0-0'
fi
accessibility=
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -q 'libatk-bridge-2.0.so.0'; then
    accessibility=', libatk-bridge2.0-0t64 | libatk-bridge2.0-0, libatk1.0-0t64 | libatk1.0-0'
fi
wayland=
if LC_ALL=C readelf -d "$private/libtnrt-native.so" | grep -q 'libwayland-client.so.0'; then
    wayland=', libwayland-client0, libwayland-cursor0, libxkbcommon0'
fi

cat > "$package/DEBIAN/control" <<EOF
Package: tezz-network-meter
Version: $version
Architecture: $architecture
Section: utils
Priority: optional
Maintainer: TezzCorp Pvt Ltd
Depends: libc6 (>= $glibc), libssl3t64 | libssl3$x11$monitors$fonts$glib$accessibility$wayland
Recommends: fonts-dejavu-core
Homepage: https://tezznative.org/
Description: Compact upload and download overlay for Linux desktops
 Network Meter shows live adapter traffic in a draggable glass overlay.
EOF
cat > "$package/usr/share/applications/tezz-network-meter.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Network Meter
Comment=Show live upload and download speeds
Exec=tezz-network-meter
Icon=utilities-system-monitor
Terminal=false
Categories=Utility;Monitor;
EOF
cp "$root/LICENSE.txt" "$package/usr/share/doc/tezz-network-meter/copyright"
cp "$root/TEZZC/LICENSE" "$package/usr/share/doc/tezz-network-meter/TEZZC-LICENSE"
if test -n "$wayland"; then
    cp "$root/TEZZC/src/wayland/wlr-layer-shell-unstable-v1.xml" "$package/usr/share/doc/tezz-network-meter/"
fi
name="network-meter-$version-linux-$architecture.deb"
dpkg-deb --root-owner-group --build "$package" "$work/$name"
(cd "$work" && sha256sum "$name" > "$name.sha256")
mv "$work/$name" "$work/$name.sha256" "$output/"
printf '%s\n' "$output/$name"
