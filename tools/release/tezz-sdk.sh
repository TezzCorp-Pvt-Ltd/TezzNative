#!/bin/sh
set -eu
directory=$(CDPATH='' cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)
bin=$directory
if [ ! -x "$bin/tezzc" ]; then
  bin="$directory/bin"
fi
root=$(dirname "$bin")
export TEZZ_SDK_ROOT="$root"
case "${1:-help}" in
  serve|server|run|check|fmt|lint|buildexe|buildir|ir|abidump|abiverify|cheader|pyext|packgen)
    exec "$bin/tezzc" "$@"
    ;;
esac
exec "$bin/tezzc" run --bc "$root/tools/tezz.tn" -- "$@" --tezzc "$bin/tezzc" --sdk-root "$root"
