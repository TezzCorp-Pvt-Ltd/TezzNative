#!/bin/sh
set -eu

case "${1:-}" in
    arm64|amd64|i386) architecture=$1 ;;
    *) echo "Usage: $0 arm64|amd64|i386 PACKAGE-DIRECTORY" >&2; exit 2 ;;
esac
packages=$(realpath -- "${2:?Set the package directory}")
if test "$(id -u)" -ne 0; then
    echo 'Run in a disposable system or chroot with permission to install test packages.' >&2
    exit 2
fi

id=tezz-desktop-starter
install=/usr/lib/$id
launcher=/usr/bin/$id
entry=/usr/share/applications/$id.desktop
original=$id-1.0.0-linux-$architecture.deb
upgrade=$id-1.0.1-linux-$architecture.deb

if dpkg-query -W "$id" >/dev/null 2>&1 || test -e "$install" || test -e "$launcher" || test -e "$entry"; then
    echo "The desktop starter is already present on this system." >&2
    exit 2
fi

(
    cd "$packages"
    sha256sum -c "$original.sha256" "$upgrade.sha256"
)

confirm_install() {
    test "$(dpkg-query -W -f='${Version}' "$id")" = "$1"
    test "$(tr -d '\r' < "$install/assets/caption.txt")" = "$2"
    test -f "$install/assets/theme.tcss"
    test -f "$install/libtnrt-native.so"
    test -f "$entry"
    # Exercise the installed command from a directory without the app or its assets.
    (cd / && "$launcher" --verify-assets)
}

trap 'dpkg --purge "$id" >/dev/null 2>&1 || true' EXIT
trap 'exit 1' HUP INT TERM

dpkg -i "$packages/$original"
confirm_install 1.0.0 'Desktop Starter'
dpkg -i "$packages/$upgrade"
confirm_install 1.0.1 'Desktop Starter Upgrade'
dpkg --purge "$id"
test ! -e "$install"
test ! -e "$launcher"
test ! -e "$entry"
trap - EXIT
printf 'PASS %s DEB install, runtime, asset upgrade, and removal\n' "$architecture"
