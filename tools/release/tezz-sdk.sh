#!/bin/sh
set -eu
launcher=$0
while [ -L "$launcher" ]; do
  link=$(readlink "$launcher")
  case "$link" in
    /*) launcher=$link ;;
    *) launcher="$(dirname "$launcher")/$link" ;;
  esac
done
directory=$(CDPATH='' cd -P -- "$(dirname -- "$launcher")" && pwd)
bin=$directory
if [ ! -x "$bin/tezzc" ]; then
  bin="$directory/bin"
fi
root=$(dirname "$bin")
export TEZZ_SDK_ROOT="$root"
case "${1:-help}" in
  --version|-V|version)
    if [ -r "$root/version.json" ]; then
      version=$(sed -n 's/^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"\([0-9A-Za-z.+-][0-9A-Za-z.+-]*\)".*$/\1/p' "$root/version.json")
      if [ -n "$version" ]; then
        printf 'tezz %s\n' "$version"
        exit 0
      fi
    fi
    ;;
  serve|server|run|check|fmt|lint|buildexe|buildir|ir|abidump|abiverify|cheader|pyext|packgen|lsp)
    exec "$bin/tezzc" "$@"
    ;;
esac
exec "$bin/tezzc" run --bc "$root/tools/tezz.tn" -- "$@" --tezzc "$bin/tezzc" --sdk-root "$root"
