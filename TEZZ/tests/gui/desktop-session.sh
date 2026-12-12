#!/bin/sh
set -eu

if [ "$#" -lt 2 ]; then
    printf 'usage: sh %s <x11|weston|sway|mutter|kwin> <command> [args...]\n' "$0" >&2
    exit 2
fi

backend=$1
shift
if [ "$backend" = x11 ]; then
    unset WAYLAND_DISPLAY WAYLAND_SOCKET
    export TEZZ_GUI_PLATFORM=x11 XDG_SESSION_TYPE=x11 XMODIFIERS=@im=local LC_ALL=C.UTF-8
    exec xvfb-run -a -s '-screen 0 1280x1024x24 -noreset' "$@"
fi

case "$backend" in weston|sway|mutter|kwin) ;; *) exit 2 ;; esac
root=$(mktemp -d)
pid=
cleanup() {
    if [ -n "$pid" ]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    rm -rf -- "$root"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET SWAYSOCK TN_TEST_WAYLAND_KIOSK
unset TN_TEST_WAYLAND_LAYER_SHELL TN_TEST_WAYLAND_NO_LAYER_SHELL TN_TEST_WAYLAND_NO_MAXIMIZE
unset TN_TEST_WAYLAND_DESKTOP_SHELL
export XDG_RUNTIME_DIR="$root" TEZZ_GUI_PLATFORM=wayland

if [ "$backend" = kwin ]; then
    export XDG_SESSION_TYPE=wayland TN_TEST_WAYLAND_LAYER_SHELL=1
    XDG_CONFIG_HOME="$root/config" XDG_CACHE_HOME="$root/cache" \
        "${KWIN:-kwin_wayland}" --virtual --no-lockscreen --width 1280 --height 800 \
        --socket tezz-test >"$root/compositor.log" 2>&1 &
elif [ "$backend" = mutter ]; then
    export TN_TEST_WAYLAND_NO_LAYER_SHELL=1 XDG_SESSION_TYPE=wayland
    "${MUTTER:-mutter}" --wayland --headless --no-x11 --virtual-monitor 1280x800 \
        --wayland-display tezz-test >"$root/compositor.log" 2>&1 &
elif [ "$backend" = weston ]; then
    export TN_TEST_WAYLAND_NO_LAYER_SHELL=1 TN_TEST_WAYLAND_DESKTOP_SHELL=1
    config=--no-config
    if [ -n "${WESTON_LIBEXEC:-}" ]; then
        printf '[shell]\nclient=%s/weston-desktop-shell\n[input-method]\npath=%s/weston-keyboard\n' \
            "$WESTON_LIBEXEC" "$WESTON_LIBEXEC" >"$root/weston.ini"
        config="--config=$root/weston.ini"
    fi
    "${WESTON:-weston}" --backend=headless --width=1280 --height=800 --renderer=pixman \
        --shell=desktop-shell.so --socket=tezz-test "$config" >"$root/compositor.log" 2>&1 &
else
    export TN_TEST_WAYLAND_LAYER_SHELL=1 TN_TEST_WAYLAND_NO_MAXIMIZE=1
    export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
    export WLR_HEADLESS_OUTPUTS="${TN_TEST_SWAY_OUTPUTS:-1}"
    if [ -n "${TN_TEST_SWAY_CONFIG:-}" ]; then
        config=$TN_TEST_SWAY_CONFIG
    else
        config="$root/sway.conf"
        printf 'xwayland disable\noutput HEADLESS-1 mode 1280x800\nfor_window [app_id="."] floating enable\n' >"$config"
    fi
    "${SWAY:-sway}" -c "$config" >"$root/compositor.log" 2>&1 &
fi
pid=$!

for i in $(seq 1 100); do
    for socket in "$root"/tezz-test "$root"/wayland-*; do
        if [ -S "$socket" ]; then
            WAYLAND_DISPLAY=${socket##*/}
            break
        fi
    done
    if [ -n "${WAYLAND_DISPLAY:-}" ]; then break; fi
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    sleep .05
done
if [ -z "${WAYLAND_DISPLAY:-}" ]; then
    cat "$root/compositor.log" >&2
    exit 1
fi
export WAYLAND_DISPLAY
if "$@"; then exit 0; fi
cat "$root/compositor.log" >&2
exit 1
