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
binary="$package/usr/bin/tezz-network-meter"
mkdir -p "$package/DEBIAN" "$package/usr/bin" "$package/usr/share/applications" "$package/usr/share/doc/tezz-network-meter"

set -- -lX11 -lXext -lXrender
if test -n "${X11_LIB_DIR:-}"; then
    set -- -idirafter /usr/include -L"$X11_LIB_DIR" -Wl,-rpath-link,"$X11_LIB_DIR" -l:libX11.so.6 -l:libXext.so.6 -l:libXrender.so.1
fi
# Keep x87 square root inline on 32-bit builds to support older libm versions.
if test "$architecture" = i386; then set -- -fexcess-precision=fast "$@"; fi
"${CC:-cc}" -std=c11 -Wall -Wextra -Werror -O2 -fno-math-errno -fstack-protector-strong -fPIE -pie \
    -Wl,-z,relro,-z,now "$app/network_meter_x11.c" "$@" -lm -ldl -o "$binary"
actual=$(LC_ALL=C readelf -h "$binary" | sed -n 's/^[[:space:]]*Machine:[[:space:]]*//p')
if test "$actual" != "$machine"; then
    echo "Expected $machine, got $actual" >&2
    exit 1
fi
glibc=$(LC_ALL=C readelf --version-info "$binary" | sed -nE 's/.*Name: GLIBC_([0-9.]+).*/\1/p' | sort -V | tail -n 1)
test -n "$glibc"

cat > "$package/DEBIAN/control" <<EOF
Package: tezz-network-meter
Version: $version
Architecture: $architecture
Section: utils
Priority: optional
Maintainer: TezzCorp Pvt Ltd
Depends: libc6 (>= $glibc), libx11-6, libxext6, libxrender1, xfonts-base
Recommends: libglib2.0-0 | libglib2.0-0t64
Homepage: https://tezznative.org/
Description: Compact upload and download overlay for an X11 desktop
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
name="network-meter-$version-linux-$architecture.deb"
dpkg-deb --root-owner-group --build "$package" "$work/$name"
(cd "$work" && sha256sum "$name" > "$name.sha256")
mv "$work/$name" "$work/$name.sha256" "$output/"
printf '%s\n' "$output/$name"
