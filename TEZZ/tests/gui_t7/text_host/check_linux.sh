#!/bin/sh
# Exercise the actual TezzKit fallback in a private X11 session.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
gui="$here/../../gui"
cc=$(realpath -- "${1:?Supply an executable Linux TEZZC}")
runtime=$(realpath -- "${2:?Supply libtnrt-native.so from a Pango build}")
mkdir -p -- "${3:?Supply a short Linux artifact directory}"
out=$(mktemp -d "$(realpath -- "$3")/text.XXXXXX")
case "$(uname -m)" in
    aarch64) target=linux-arm64 ;;
    x86_64) target=linux ;;
    *) echo "Unsupported host architecture" >&2; exit 2 ;;
esac
export TEZZ_BUILD_CACHE=0 TEZZ_PACKAGE_CACHE="$out/cache"
export LD_LIBRARY_PATH="$out${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
for sample in hostglyph pango kitaccess; do
    for mode in default all; do
        set --
        if [ "$mode" = all ]; then set -- --ir-opt=all; fi
        exe="$out/$sample-$mode"
        "$cc" buildexe "$here/$sample.tn" "$exe" --target "$target" --verify --repro "$@"
        # The compiler may copy its own runtime next to the executable.
        cp -- "$runtime" "$out/libtnrt-native.so"
        if [ "$sample" = kitaccess ]; then
            sh "$gui/kit_orca_linux.sh" "$exe" "$out"
        else
            sh "$gui/desktop-session.sh" x11 "$exe"
        fi
        printf 'PASS %s %s\n' "$sample" "$mode"
    done
done
sha256sum "$cc" "$runtime"
