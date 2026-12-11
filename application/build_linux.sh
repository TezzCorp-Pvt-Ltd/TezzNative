#!/bin/sh
set -eu

app=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(dirname -- "$app")
lib="$root/TEZZ/lib"
examples="$root/TEZZ/examples"
runtime_license="$root/TEZZC/LICENSE"
wayland_protocol="$root/TEZZC/src/wayland/wlr-layer-shell-unstable-v1.xml"
if test ! -d "$lib"; then
    lib="$root/lib"
    examples="$root/examples"
    runtime_license="$root/TEZZC-LICENSE.txt"
    wayland_protocol="$app/wlr-layer-shell-unstable-v1.xml"
fi
architecture=${1:-$(dpkg --print-architecture)}
version=$(sed -nE 's/^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"([0-9]+\.[0-9]+\.[0-9]+)".*/\1/p' "$root/version.json")
source="$examples/dx/network_meter.tn"
package_id=tezz-network-meter
file_id=network-meter
display_name="Network Meter"
description="Network Meter shows live adapter traffic in a draggable glass overlay."
icon=utilities-system-monitor
assets=
extra_deps=
if test "$#" -gt 0; then shift; fi
if test "$#" -gt 0; then
    if test "$#" -lt 4 || test "$#" -gt 5; then
        echo "Usage: $0 ARCH [SOURCE.tn APP-ID DISPLAY-NAME VERSION [ASSETS-DIRECTORY]]" >&2
        exit 2
    fi
    source=$(realpath -- "$1")
    package_id=$2
    file_id=$2
    display_name=$3
    version=$4
    assets=${5:-}
    description="TezzNative desktop application"
    icon=application-x-executable
    extra_deps=${TN_APP_DEPENDS:+, $TN_APP_DEPENDS}
    if ! printf '%s' "$package_id" | grep -Eq '^[a-z][a-z0-9-]{1,62}$'; then
        echo 'Use an application ID of 2 to 63 lowercase letters, digits, or hyphens.' >&2
        exit 2
    fi
    test -f "$source"
    if test -n "$assets"; then
        assets=$(realpath -- "$assets")
        test -d "$assets"
        if test -n "$(find "$assets" ! -type f ! -type d -print -quit)"; then
            echo 'Assets must contain real files and directories.' >&2
            exit 2
        fi
    fi
fi
if test -z "$display_name" || ! printf '%s' "$version" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' ||
    test "$(printf '%s%s' "$display_name" "$extra_deps" | LC_ALL=C tr -d '[:cntrl:]')" != "$display_name$extra_deps"; then
    echo 'Use a three-part numeric version and single-line package metadata.' >&2
    exit 2
fi
case "$architecture" in
    amd64) machine='Advanced Micro Devices X86-64' ;;
    arm64) machine='AArch64' ;;
    i386) machine='Intel 80386' ;;
    *) echo "Unsupported Debian architecture: $architecture" >&2; exit 2 ;;
esac
test -n "$version"

output=${TN_APP_OUTPUT_DIR:-"$app/linux"}
mkdir -p "$output"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
package="$work/package"
private="$package/usr/lib/$package_id"
binary="$private/$package_id"
doc="$package/usr/share/doc/$package_id"
mkdir -p "$private"
mkdir -p "$package/DEBIAN" "$package/usr/bin" "$package/usr/share/applications" "$doc"

native=${TN_NATIVE_DIR:?Set TN_NATIVE_DIR to the directory containing the target libtnrt-native.so}
compiler=${TEZZC:-$native/tezzc}
runtime="$native/libtnrt-native.so"
test -x "$compiler"
test -f "$runtime"
runtime_deps=$(LC_ALL=C readelf -d "$runtime")
x11=
if printf '%s\n' "$runtime_deps" | grep -q 'libX11.so.6'; then
    x11=', libx11-6, libxext6, libxrender1'
fi
if printf '%s\n' "$runtime_deps" | grep -q 'libXi.so.6'; then
    x11="$x11, libxi6"
fi
if test -z "$x11" && ! printf '%s\n' "$runtime_deps" | grep -q 'libwayland-client.so.0'; then
    echo 'Build the target runtime with X11 or Wayland development libraries before packaging.' >&2
    exit 1
fi
# Resolve the checkout's .tn modules and the selected architecture's runtime together.
mkdir -p "$work/sdk/bin"
ln -s "$lib" "$work/sdk/lib"
cp "$root/version.json" "$work/sdk/version.json"
ln -s "$(realpath "$runtime")" "$work/sdk/bin/libtnrt-native.so"
export TEZZ_SDK_ROOT="$work/sdk"
if test "$architecture" = i386 || test "${TN_METER_HOSTED_C:-0}" = 1; then
    if test "$architecture" = i386; then set -- -m32; else set --; fi
    "$compiler" buildir "$source" "$work/desktop.c" --target hosted-c
    "${CC:-cc}" "$@" -O2 -fstack-protector-strong -fPIE -pie -Wl,-z,relro,-z,now '-Wl,-rpath,$ORIGIN' \
        "$work/desktop.c" "$(realpath "$runtime")" ${LDFLAGS:-} -o "$binary"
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
if test -n "$assets"; then
    mkdir "$private/assets"
    cp -R -- "$assets/." "$private/assets/"
fi
cat > "$package/usr/bin/$package_id" <<EOF
#!/bin/sh
app=/usr/lib/$package_id
cd "\$app" || exit 1
export LD_LIBRARY_PATH="\$app\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec "\$app/$package_id" "\$@"
EOF
chmod 755 "$package/usr/bin/$package_id"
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
Package: $package_id
Version: $version
Architecture: $architecture
Section: utils
Priority: optional
Maintainer: TezzCorp Pvt Ltd
Depends: libc6 (>= $glibc), libssl3t64 | libssl3$x11$monitors$fonts$glib$accessibility$wayland$extra_deps
Recommends: fonts-dejavu-core
Homepage: https://tezznative.org/
Description: $description
EOF
desktop_name=$(printf '%s' "$display_name" | sed 's/\\/\\\\/g')
cat > "$package/usr/share/applications/$package_id.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$desktop_name
Exec=$package_id
Icon=$icon
Terminal=false
Categories=Utility;
EOF
cp "$root/LICENSE.txt" "$doc/copyright"
cp "$runtime_license" "$doc/TEZZC-LICENSE"
if test -n "$wayland"; then
    cp "$wayland_protocol" "$doc/"
fi
name="$file_id-$version-linux-$architecture.deb"
dpkg-deb --root-owner-group --build "$package" "$work/$name"
(cd "$work" && sha256sum "$name" > "$name.sha256")
mv "$work/$name" "$work/$name.sha256" "$output/"
printf '%s\n' "$output/$name"
