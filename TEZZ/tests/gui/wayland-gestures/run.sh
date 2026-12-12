#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    printf 'Usage: sh %s <SDK bin directory>\n' "$0" >&2
    exit 2
fi
native=$(cd "$1" && pwd)
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/../../../.." && pwd)
protocols=${WAYLAND_PROTOCOLS_DIR:-$(pkg-config --variable=pkgdatadir wayland-protocols)}
xml="$protocols/unstable/pointer-gestures/pointer-gestures-unstable-v1.xml"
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
"${WAYLAND_SCANNER:-wayland-scanner}" server-header "$xml" "$workspace/pointer-gestures-server.h"
"${WAYLAND_SCANNER:-wayland-scanner}" private-code "$xml" "$workspace/pointer-gestures.c"
cflags=${WESTON_CFLAGS:-$(pkg-config --cflags libweston-14 pixman-1)}
"${CC:-cc}" -Wall -Wextra -Werror -O2 -fPIC -shared -I"$workspace" $cflags \
    "$here/weston-gestures-inject.c" "$workspace/pointer-gestures.c" -o "$workspace/gesture-inject.so"
export TEZZ_LIB=${TEZZ_LIB:-$repo/TEZZ/lib}
"$native/tezzc" buildexe "$here/gestures.tn" "$workspace/gestures" --verify
export XDG_RUNTIME_DIR="$workspace" WAYLAND_DISPLAY=tezz-gestures TEZZ_GUI_PLATFORM=wayland
unset DISPLAY WAYLAND_SOCKET
"${WESTON:-weston}" --backend=headless --width=640 --height=480 --renderer=pixman --shell=kiosk-shell.so \
    --modules="$workspace/gesture-inject.so" --socket="$WAYLAND_DISPLAY" --no-config >"$workspace/weston.log" 2>&1 &
pid=$!
for i in $(seq 1 100); do
    if [ -S "$workspace/$WAYLAND_DISPLAY" ]; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep .05
done
if [ ! -S "$workspace/$WAYLAND_DISPLAY" ] || ! timeout 18s "$workspace/gestures"; then
    cat "$workspace/weston.log" >&2
    exit 1
fi
