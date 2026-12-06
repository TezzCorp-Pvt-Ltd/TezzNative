#!/usr/bin/env bash
set -euo pipefail

fail() { printf 'TezzNative installer: %s\n' "$*" >&2; exit 1; }

mode=${1:-${TEZZ_INSTALL_MODE:-install}}
case "$mode" in install|update|reinstall|uninstall|check) ;; *) fail 'Expected install, update, reinstall, uninstall, or check.' ;; esac
[[ $# -le 1 ]] || fail 'Expected a single installer mode.'
[[ $(uname -s) == Linux ]] || fail 'This installer requires Linux or WSL.'
case $(uname -m) in
  x86_64|amd64) arch=x64 ;;
  aarch64|arm64) arch=arm64 ;;
  *) fail "No Linux SDK is available for $(uname -m)." ;;
esac

scope=${TEZZ_INSTALL_SCOPE:-user}
case "$scope" in
  user) default_dest="$HOME/TezzNative"; default_bin="$HOME/.local/bin" ;;
  system) default_dest=/opt/TezzNative; default_bin=/usr/local/bin ;;
  *) fail 'TEZZ_INSTALL_SCOPE must be user or system.' ;;
esac
dest=${TEZZ_INSTALL_DIR:-$default_dest}
bin=${TEZZ_INSTALL_BIN:-$default_bin}
path_mode=${TEZZ_INSTALL_AUTO_PATH:-auto}
[[ "$path_mode" != auto ]] || path_mode=$scope
case "$path_mode" in user|system|none) ;; *) fail 'TEZZ_INSTALL_AUTO_PATH must be auto, user, system, or none.' ;; esac
[[ "$dest" == /* && "$bin" == /* && "$dest" != / && "$bin" != / && "$dest$bin" != *$'\n'* ]] || fail 'Use absolute install and command directories.'
dest=$(realpath -m -- "$dest")
bin=$(realpath -m -- "$bin")
[[ "$dest" != / && "$dest" != "$HOME" && "$bin" != / ]] || fail 'Choose a dedicated SDK installation directory.'
sdk="$dest/sdk"
if [[ "$scope" == system && $EUID -ne 0 && "$mode" != check ]]; then
  fail 'Run the downloaded installer as root for system installation.'
fi

installed() { [[ -f "$sdk/tezz.mod" && -f "$sdk/tools/tezz.tn" && -x "$sdk/bin/tezzc" ]]; }
native_cli() {
  [[ -x "$1" ]] && [[ $(od -An -tx1 -N4 -- "$1" | tr -d '[:space:]') == 7f454c46 ]] &&
    [[ $("$1" --launcher-capabilities) == tezz-native-cli-v1 ]]
}

if [[ "$mode" == check ]]; then
  if installed; then
    printf 'Linux %s SDK installed at %s\n' "$arch" "$sdk"
    if native_cli "$sdk/bin/tezz"; then "$sdk/bin/tezz" --version
    else printf 'A native CLI upgrade is available.\n'; fi
  else printf 'Linux %s SDK is available.\n' "$arch"; fi
  exit 0
fi

if [[ "$mode" == uninstall ]]; then
  if installed; then
    exec 9>"$dest/.tezz-install.lock"
    flock 9
    for tool in tezz tezzc tezz_lsp; do
      if [[ -L "$bin/$tool" && $(readlink -f -- "$bin/$tool") == "$sdk/"* ]]; then rm -- "$bin/$tool"; fi
    done
    rm -rf -- "$sdk"
  fi
  printf 'TezzNative SDK removed.\n'
  exit 0
fi

glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || fail 'This SDK requires glibc 2.41 or newer.'
[[ "$glibc" =~ ^glibc\ ([0-9]+)\.([0-9]+) ]] || fail 'This SDK requires glibc 2.41 or newer.'
(( 10#${BASH_REMATCH[1]} > 2 || (10#${BASH_REMATCH[1]} == 2 && 10#${BASH_REMATCH[2]} >= 41) )) ||
  fail "This SDK requires glibc 2.41 or newer. Found $glibc."

base=${TEZZ_INSTALL_BASE:-https://tezznative.org/download}
base=${base%/}
[[ "$base" == https://* && "$base" != *'@'* && ! "$base" =~ [[:space:]] ]] || fail 'Use an HTTPS download source.'
archive="tezznative-sdk-linux-$arch.tar.gz"
nonce="${TEZZ_INSTALL_CACHE_BUST:-$(date +%s)-$$}"
download() {
  local name=$1 out=$2
  if command -v curl >/dev/null; then
    curl -fsSL --proto '=https' --proto-redir '=https' --max-time 600 -o "$out" "$base/$name?release=$nonce"
  else
    wget --https-only --timeout=60 -qO "$out" "$base/$name?release=$nonce"
  fi
}

mkdir -p -- "$dest" "$bin"
exec 9>"$dest/.tezz-install.lock"
flock 9
if [[ -e "$sdk" ]] && ! installed; then fail "Existing path is outside the TezzNative SDK layout: $sdk"; fi
for tool in tezz tezzc tezz_lsp; do
  if [[ -e "$bin/$tool" || -L "$bin/$tool" ]]; then
    current=$(readlink -f -- "$bin/$tool" || true)
    [[ -L "$bin/$tool" && "$current" == "$sdk/"* ]] || fail "Command path is already in use: $bin/$tool"
  fi
done
work=$(mktemp -d "$dest/.tezznative-stage.XXXXXXXX")
committed=0
cleanup() {
  if [[ "$committed" == 0 && -d "$work/previous" ]] && ! mv -T -- "$work/previous" "$sdk"; then
    printf 'Previous SDK retained at %s\n' "$work/previous" >&2
    return
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
download "$archive.sha256" "$work/checksum"
read -r expected _ < "$work/checksum"
[[ "$expected" =~ ^[[:xdigit:]]{64}$ ]] || fail 'Invalid SDK SHA-256 checksum.'
if [[ "$mode" == update && -f "$sdk/.tezz-archive-sha256" && $(cat "$sdk/.tezz-archive-sha256") == "${expected,,}" ]] && native_cli "$sdk/bin/tezz"; then
  printf 'TezzNative Linux %s SDK is up to date.\n' "$arch"
  exit 0
fi
download "$archive" "$work/$archive"
printf '%s  %s\n' "$expected" "$work/$archive" | sha256sum --check --status || fail 'SDK SHA-256 verification failed.'
tar -tzf "$work/$archive" | awk '$0 !~ /^sdk(\/|$)/ || $0 ~ /(^|\/)\.\.(\/|$)/ { bad=1 } END { exit bad }' ||
  fail 'SDK archive layout is invalid.'
tar -xzf "$work/$archive" -C "$work"
candidate="$work/sdk"
grep -Eq '"platform"[[:space:]]*:[[:space:]]*"linux"' "$candidate/sdk-manifest.json" || fail 'SDK platform mismatch.'
grep -Eq "\"architecture\"[[:space:]]*:[[:space:]]*\"$arch\"" "$candidate/sdk-manifest.json" || fail 'SDK architecture mismatch.'
[[ -x "$candidate/bin/tezz" && -x "$candidate/bin/tezzc" && -x "$candidate/bin/tezz_lsp" ]] || fail 'SDK is missing a CLI or language server.'
native_cli "$candidate/bin/tezz" || fail 'SDK does not contain the native CLI.'
"$candidate/bin/tezz" --version
"$candidate/bin/tezzc" --help >/dev/null
printf '%s\n' "${expected,,}" > "$candidate/.tezz-archive-sha256"
if [[ -d "$sdk" ]]; then mv -T -- "$sdk" "$work/previous"; fi
mv -T -- "$candidate" "$sdk"
committed=1
for tool in tezz tezzc tezz_lsp; do ln -sfnT -- "$sdk/bin/$tool" "$bin/$tool"; done

if [[ "$path_mode" == user ]]; then
  printf -v path_line 'export PATH=%q:"$PATH"' "$bin"
  for profile in "$HOME/.profile" "$HOME/.bashrc" "$HOME/.zshrc"; do
    [[ "$profile" != "$HOME/.zshrc" || -f "$profile" ]] || continue
    if ! grep -Fxq -- "$path_line" "$profile" 2>/dev/null; then printf '\n%s\n' "$path_line" >> "$profile"; fi
  done
elif [[ "$path_mode" == system ]]; then
  printf 'export PATH=%q:"$PATH"\n' "$bin" > /etc/profile.d/tezznative.sh
fi
printf 'Installed TezzNative Linux %s SDK in %s. Open a new terminal and run tezz --version.\n' "$arch" "$sdk"
