#!/bin/sh
# Run this without a window manager or any other persistent X11 client.
set -eu
compiler=$(realpath "${1:?pass the path to tezzc}")
suite=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -f "$work"/*.so* "$work"/desktop_framework "$work"/x11_reopen; rmdir "$work"' EXIT
unset WAYLAND_DISPLAY WAYLAND_SOCKET
export TEZZ_GUI_PLATFORM=x11 XDG_SESSION_TYPE=x11 XMODIFIERS=@im=local LC_ALL=C.UTF-8
for test in x11_reopen desktop_framework; do
    "$compiler" buildexe "$suite/$test.tn" "$work/$test" --verify
done
for mode in reset noreset; do
    args='-screen 0 1280x1024x24'
    if [ "$mode" = noreset ]; then args="$args -noreset"; fi
    echo "Xvfb $mode"
    xvfb-run -a -s "$args" sh -ec '
        for test in x11_reopen desktop_framework; do
            timeout 120 "$1/$test"
            timeout 120 "$2" run --bc "$3/$test.tn"
        done
    ' sh "$work" "$compiler" "$suite"
done
