#!/bin/sh
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/../../.." && pwd)
native=$(realpath -- "${1:?Supply the directory containing libtnrt-native.so}")
weston=${WESTON:-weston}
xwayland=${XWAYLAND:-Xwayland}
scratch=$(mktemp -d /var/tmp/tezz-x11-touch.XXXXXX)
trap 'rm -rf -- "$scratch"' EXIT

weston_flags=${WESTON_TOUCH_CFLAGS:-$(pkg-config --cflags libweston-14)}
${WESTON_CC:-cc} $weston_flags -Wall -Wextra -Werror -O2 -shared -fPIC \
    "$here/weston_touch_inject.c" -o "$scratch/touch-inject.so"
${CC:-cc} ${CFLAGS:-} -Wall -Wextra -Werror -I"$repo/TEZZC/src" \
    "$repo/TEZZC/tests/host_gui_x11_touch.c" "$native/libtnrt-native.so" \
    -lX11 -Wl,-rpath,"$native" ${LDFLAGS:-} -o "$scratch/touch-check"
${CC:-cc} ${CFLAGS:-} ${X11_TEST_CFLAGS:-$(pkg-config --cflags x11 xtst)} -Wall -Wextra -Werror \
    "$repo/TEZZC/tests/host_gui_x11_drag.c" "$native/libtnrt-native.so" -Wl,-rpath,"$native" \
    ${X11_TEST_LIBS:-$(pkg-config --libs x11 xtst)} ${LDFLAGS:-} -o "$scratch/drag-check"
if [ "${TN_X11_DRAG_LANGUAGE:-0}" = 1 ]; then
    mkdir "$scratch/sdk"
    ln -s "$native" "$scratch/sdk/bin"
    ln -s "$repo/TEZZ/lib" "$scratch/sdk/lib"
    TEZZ_SDK_ROOT="$scratch/sdk" "$native/tezzc" buildexe "$here/file_drag_contract.tn" "$scratch/drag-app" --verify
fi

timeout 45s unshare --mount --net --propagation private sh -c '
    set -eu
    mount -t tmpfs -o mode=1777 tmpfs /tmp
    fixture=$1
    weston=$2
    xwayland=$3
    native=$4
    contract=$5
    export XDG_RUNTIME_DIR=$(mktemp -d)
    export WAYLAND_DISPLAY=tezz-x11-touch
    export TEZZ_GUI_PLATFORM=x11
    compositor=
    xserver=
    cleanup() {
        status=$?
        if test -n "$xserver"; then kill "$xserver" 2>/dev/null || true; wait "$xserver" 2>/dev/null || true; fi
        if test -n "$compositor"; then kill "$compositor" 2>/dev/null || true; wait "$compositor" 2>/dev/null || true; fi
        if test "$status" -ne 0; then tail -n 20 "$XDG_RUNTIME_DIR/"*.log; fi
        return "$status"
    }
    trap cleanup EXIT
    "$weston" --backend=headless --width=640 --height=480 --renderer=pixman \
        --shell=kiosk-shell.so --modules="$fixture/touch-inject.so" \
        --socket="$WAYLAND_DISPLAY" --no-config >"$XDG_RUNTIME_DIR/weston.log" 2>&1 &
    compositor=$!
    for i in $(seq 1 80); do
        if test -S "$XDG_RUNTIME_DIR/touch-inject"; then break; fi
        kill -0 "$compositor"
        sleep .05
    done
    test -S "$XDG_RUNTIME_DIR/touch-inject"
    "$xwayland" -displayfd 3 -nolisten tcp -shm -geometry 640x480 \
        3>"$XDG_RUNTIME_DIR/display" >"$XDG_RUNTIME_DIR/xwayland.log" 2>&1 &
    xserver=$!
    for i in $(seq 1 80); do
        if test -s "$XDG_RUNTIME_DIR/display"; then break; fi
        kill -0 "$xserver"
        sleep .05
    done
    test -s "$XDG_RUNTIME_DIR/display"
    export DISPLAY=":$(cat "$XDG_RUNTIME_DIR/display")"
    "$fixture/touch-check"
    for case in 13 14 15; do "$fixture/drag-check" "$case"; done
    printf "PASS XWayland touch file dragging, cancellation, and contact isolation\n"
    if [ -x "$fixture/drag-app" ]; then
        export TEZZ_SDK_ROOT="$fixture/sdk"
        for execution in native bytecode; do
            if [ "$execution" = native ]; then set -- "$fixture/drag-app"
            else set -- "$native/tezzc" run --bc "$contract"; fi
            timeout 10s "$@" >"$XDG_RUNTIME_DIR/app.log" 2>&1 &
            app=$!
            if ! timeout 10s "$fixture/drag-check" 16 || ! wait "$app"; then
                cat "$XDG_RUNTIME_DIR/app.log"
                exit 1
            fi
            grep "PASS TezzNative file-drag API" "$XDG_RUNTIME_DIR/app.log"
        done
    fi
' xwayland-touch "$scratch" "$weston" "$xwayland" "$native" "$here/file_drag_contract.tn"
