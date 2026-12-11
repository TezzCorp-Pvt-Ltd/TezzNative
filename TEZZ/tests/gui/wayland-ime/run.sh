#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
    printf 'Usage: sh %s <SDK bin directory>\n' "$0" >&2
    exit 2
fi
native=$(cd "$1" && pwd)
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/../../../.." && pwd)
compiler=${CC:-cc}
scanner=${WAYLAND_SCANNER:-wayland-scanner}
protocols=${WAYLAND_PROTOCOLS_DIR:-$(pkg-config --variable=pkgdatadir wayland-protocols)}
xml="$protocols/unstable/text-input/text-input-unstable-v3.xml"
workspace=$(mktemp -d)
pid=
cleanup() {
    if [ -n "$pid" ]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    rm -rf -- "$workspace"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

"$scanner" server-header "$xml" "$workspace/text-input-v3-server.h"
"$scanner" private-code "$xml" "$workspace/text-input-v3-code.c"
weston_cflags=${WESTON_CFLAGS:-$(pkg-config --cflags libweston-14 pixman-1)}
# The compiler flags are intentionally expanded into individual arguments.
"$compiler" -Wall -Wextra -O2 -shared -fPIC -I"$workspace" $weston_cflags \
    "$here/weston-ime-inject.c" "$workspace/text-input-v3-code.c" -o "$workspace/ime-inject.so"
"$compiler" -Wall -Wextra -Werror -O2 -I"$repo/TEZZC/src" "$here/wayland-ime-check.c" \
    "$native/libtnrt-native.so" -Wl,-rpath,"$native" -o "$workspace/probe"

export XDG_RUNTIME_DIR="$workspace" WAYLAND_DISPLAY=tezz-ime TEZZ_GUI_PLATFORM=wayland
unset DISPLAY WAYLAND_SOCKET
"${WESTON:-weston}" --backend=headless --width=640 --height=480 --renderer=pixman --shell=kiosk-shell.so \
    --modules="$workspace/ime-inject.so" --socket="$WAYLAND_DISPLAY" --no-config >"$workspace/weston.log" 2>&1 &
pid=$!
for i in $(seq 1 80); do
    if [ -S "$workspace/$WAYLAND_DISPLAY" ] && [ -S "$workspace/ime-inject" ]; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep .05
done
if [ ! -S "$workspace/ime-inject" ] || ! "$workspace/probe"; then
    cat "$workspace/weston.log" >&2
    exit 1
fi