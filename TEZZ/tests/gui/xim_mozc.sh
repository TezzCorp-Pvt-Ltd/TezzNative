#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    printf 'Usage: sh %s <Workspace executable>\n' "$0" >&2
    exit 2
fi
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
program=$(realpath "$1")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export XDG_CONFIG_HOME="$scratch/config" XDG_DATA_HOME="$scratch/data"
mkdir -p "$XDG_CONFIG_HOME/fcitx5" "$XDG_DATA_HOME"
cat >"$XDG_CONFIG_HOME/fcitx5/profile" <<'PROFILE'
[Groups/0]
Name=Default
Default Layout=us
DefaultIM=mozc

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=mozc
Layout=

[GroupOrder]
0=Default
PROFILE
sh "$here/desktop-session.sh" x11 dbus-run-session -- sh -ec '
    export XMODIFIERS=@im=fcitx
    fcitx5 -D >"$XDG_CONFIG_HOME/fcitx.log" 2>&1 &
    daemon=$!
    trap "kill $daemon 2>/dev/null || true" EXIT
    sleep .5
    for attempt in $(seq 1 70); do
        if fcitx5-remote 2>/dev/null | grep -qE "^[12]$"; then break; fi
        sleep .1
    done
    if ! /usr/bin/python3 "$1" "$2"; then
        cat "$XDG_CONFIG_HOME/fcitx.log" >&2
        exit 1
    fi
' sh "$here/../../../benchmarks/gui/xim_mozc.py" "$program"
