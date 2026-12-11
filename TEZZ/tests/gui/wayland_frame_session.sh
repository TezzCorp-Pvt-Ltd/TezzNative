#!/bin/sh
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/../../.." && pwd)
native=$(realpath -- "${1:?Supply the directory containing libtnrt-native.so}")
suite=${2:-frame}
scratch=$(mktemp -d /var/tmp/tezz-wayland-frame.XXXXXX)
compositor=
cleanup() {
    status=$?
    if test -n "$compositor"; then kill "$compositor" 2>/dev/null || true; wait "$compositor" 2>/dev/null || true; fi
    if test "$status" -ne 0; then tail -n 25 "$scratch/"*.log; fi
    rm -rf -- "$scratch"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

flags=${WESTON_TOUCH_CFLAGS:-$(pkg-config --cflags libweston-14)}
${WESTON_CC:-cc} $flags -Wall -Wextra -Werror -O2 -shared -fPIC \
    "$here/weston_touch_inject.c" -o "$scratch/input-inject.so"
case "$suite" in
    frame)
        ${CC:-cc} ${CFLAGS:-} -Wall -Wextra -Werror "$repo/TEZZC/tests/host_gui_wayland_frame.c" \
            "$native/libtnrt-native.so" -Wl,-rpath,"$native" ${LDFLAGS:-} -o "$scratch/check"
        ;;
    drop)
        protocols=${WAYLAND_PROTOCOLS_DIR:-$(pkg-config --variable=pkgdatadir wayland-protocols)}
        xml="$protocols/stable/xdg-shell/xdg-shell.xml"
        "${WAYLAND_SCANNER:-wayland-scanner}" client-header "$xml" "$scratch/xdg-shell-probe.h"
        "${WAYLAND_SCANNER:-wayland-scanner}" private-code "$xml" "$scratch/xdg-shell-probe.c"
        ${CC:-cc} ${CFLAGS:-} ${WAYLAND_TEST_CFLAGS:-$(pkg-config --cflags wayland-client)} -Wall -Wextra -Werror \
            -I"$scratch" "$repo/TEZZC/tests/host_gui_wayland_drop.c" "$scratch/xdg-shell-probe.c" \
            "$native/libtnrt-native.so" -Wl,-rpath,"$native" ${WAYLAND_TEST_LIBS:-$(pkg-config --libs wayland-client)} \
            ${LDFLAGS:-} -o "$scratch/check"
        ;;
    *) printf 'Expected frame or drop\n' >&2; exit 2 ;;
esac

unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET
export XDG_RUNTIME_DIR="$scratch" TEZZ_GUI_PLATFORM=wayland WAYLAND_DISPLAY=tezz-frame
export TN_WESTON_TEST_POINTER=1
cfg="$scratch/weston.ini"
printf '[shell]\npanel-position=none\n' > "$cfg"
if test -n "${WESTON_LIBEXEC:-}"; then
    printf 'client=%s/weston-desktop-shell\n[input-method]\npath=%s/weston-keyboard\n' "$WESTON_LIBEXEC" "$WESTON_LIBEXEC" >> "$cfg"
fi
"${WESTON:-weston}" --backend=headless --width=800 --height=600 --renderer=pixman \
    --shell=desktop-shell.so --socket="$WAYLAND_DISPLAY" --config="$cfg" \
    --modules="$scratch/input-inject.so" >"$scratch/weston.log" 2>&1 &
compositor=$!
for i in $(seq 1 100); do
    if test -S "$scratch/$WAYLAND_DISPLAY" && test -S "$scratch/touch-inject"; then break; fi
    kill -0 "$compositor"
    sleep .05
done
test -S "$scratch/$WAYLAND_DISPLAY" && test -S "$scratch/touch-inject"
if [ "$suite" = frame ]; then
    WAYLAND_DEBUG=client timeout 15s "$scratch/check" 2>"$scratch/protocol.log"
    grep -Eq 'xdg_toplevel[@#][0-9]+\.resize\(.*10\)' "$scratch/protocol.log"
    grep -Eq 'xdg_toplevel[@#][0-9]+\.move\(' "$scratch/protocol.log"
    grep -Eq 'xdg_toplevel[@#][0-9]+\.set_maximized\(' "$scratch/protocol.log"
    grep -Eq 'xdg_toplevel[@#][0-9]+\.unset_maximized\(' "$scratch/protocol.log"
    grep -Eq 'xdg_toplevel[@#][0-9]+\.set_minimized\(' "$scratch/protocol.log"
else
    for scenario in ${TN_WAYLAND_TEST_DROPS:-0 1 2 3 4 5 6 7}; do
        if ! WAYLAND_DEBUG=client timeout 12s "$scratch/check" "$scenario" 2>"$scratch/protocol.log"; then
            printf 'Wayland file drop case %s failed\n' "$scenario" >&2
            exit 1
        fi
    done
    printf 'PASS Wayland file drops, client coordinates, slow producers, invalid offers, and cancellation\n'
fi
