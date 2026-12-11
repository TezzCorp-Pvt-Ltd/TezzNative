#!/bin/sh
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/../../.." && pwd)
native=$(realpath -- "${1:?Supply the directory containing libtnrt-native.so}")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
trap 'exit 1' HUP INT TERM

${CC:-cc} ${CFLAGS:-} ${X11_TEST_CFLAGS:-$(pkg-config --cflags x11 xtst)} -Wall -Wextra -Werror \
    "$repo/TEZZC/tests/host_gui_x11_drag.c" "$native/libtnrt-native.so" -Wl,-rpath,"$native" \
    ${X11_TEST_LIBS:-$(pkg-config --libs x11 xtst)} ${LDFLAGS:-} -o "$scratch/check"
for case in ${TN_X11_DRAG_CASES:-0 1 2 3 4 5 6 7 8 9 10 12}; do
    sh "$here/desktop-session.sh" x11 timeout 10s "$scratch/check" "$case"
done
printf 'PASS X11 file drag, proxy targets, INCR, coalescing, and cancellation\n'

if [ "${TN_X11_DRAG_LANGUAGE:-0}" = 1 ]; then
    mkdir "$scratch/sdk"
    ln -s "$native" "$scratch/sdk/bin"
    ln -s "$repo/TEZZ/lib" "$scratch/sdk/lib"
    export TEZZ_SDK_ROOT="$scratch/sdk"
    contract="$here/wayland_drag_contract.tn"
    "$native/tezzc" buildexe "$contract" "$scratch/drag-app" --verify
    for execution in native bytecode; do
        if [ "$execution" = native ]; then set -- "$scratch/drag-app"
        else set -- "$native/tezzc" run --bc "$contract"; fi
        sh "$here/desktop-session.sh" x11 sh -eu -c '
            check=$1
            log=$2
            shift 2
            timeout 10s "$@" >"$log" 2>&1 &
            app=$!
            cleanup() {
                kill "$app" 2>/dev/null || true
                wait "$app" 2>/dev/null || true
                cat "$log"
            }
            trap cleanup EXIT
            timeout 10s "$check" 11
            wait "$app"
            grep -q "PASS TezzNative file-drag API" "$log"
        ' "$execution" "$scratch/check" "$scratch/app.log" "$@"
    done
fi
