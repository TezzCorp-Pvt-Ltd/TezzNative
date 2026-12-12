#!/bin/sh
# Exercise the print preview with GTK's virtual file printer and Orca's speech output.
set -eu
if [ "${1:-}" != --session ]; then
    here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
    repo=$(CDPATH= cd -- "$here/../../.." && pwd)
    program=$(realpath -- "${1:?Supply a compiled print_report program}")
    mkdir -p -- "${2:?Supply an artifact directory}"
    artifacts=$(realpath -- "$2")
    work=$(mktemp -d "$artifacts/print-orca.XXXXXX")
    exec sh "$here/desktop-session.sh" x11 dbus-run-session -- sh "$here/printing_orca_linux.sh" \
        --session "$program" "$work" "$repo/benchmarks/gui/printing_atspi.py"
fi

program=$2
work=$3
driver=$4
cd "$work"
export HOME="$work/home" XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data" XDG_RUNTIME_DIR="$work/runtime"
export XDG_CURRENT_DESKTOP=tezz-print-test GTK_PRINT_BACKENDS=file GTK_USE_PORTAL=0 GTK_A11Y=always NO_AT_BRIDGE=0
export SPEECHD_ADDRESS="unix_socket:$work/speech.sock"
mkdir -p "$HOME/Documents" "$XDG_CONFIG_HOME/xdg-desktop-portal" "$XDG_DATA_HOME/orca" "$XDG_RUNTIME_DIR" \
    "$work/speech/modules" "$work/speech-logs"
chmod 700 "$XDG_RUNTIME_DIR"
printf '[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.Print=gtk\n' > "$XDG_CONFIG_HOME/xdg-desktop-portal/portals.conf"
printf 'XDG_DOCUMENTS_DIR="$HOME/Documents"\n' > "$XDG_CONFIG_HOME/user-dirs.dirs"
cat > "$work/speech/speechd.conf" <<'EOF'
AudioOutputMethod "alsa"
AudioALSADevice "null"
AddModule "espeak-ng" "sd_espeak-ng" "espeak-ng.conf"
DefaultModule espeak-ng
EOF
cp /etc/speech-dispatcher/modules/espeak-ng.conf "$work/speech/modules/"
cat > "$XDG_DATA_HOME/orca/orca-customizations.py" <<'EOF'
from orca import debug
if debug.debugFile is not None:
    debug.debugFile.reconfigure(line_buffering=True)
EOF

processes=
cleanup() {
    for process in $processes; do
        kill "$process" 2>/dev/null || true
        wait "$process" 2>/dev/null || true
    done
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
dbus-update-activation-environment DISPLAY XAUTHORITY HOME XDG_CURRENT_DESKTOP XDG_CONFIG_HOME XDG_RUNTIME_DIR GTK_PRINT_BACKENDS
openbox > manager.log 2>&1 &
processes="$! $processes"
/usr/libexec/xdg-desktop-portal-gtk --replace > gtk.log 2>&1 &
processes="$! $processes"
/usr/libexec/xdg-desktop-portal --replace > portal.log 2>&1 &
processes="$! $processes"
speech-dispatcher --run-single --config-dir "$work/speech" --communication-method unix_socket \
    --socket-path "$work/speech.sock" --log-dir "$work/speech-logs" --pid-file "$work/speech.pid" > speech.log 2>&1 &
speech=$!
processes="$speech $processes"

for attempt in $(seq 1 30); do
    if [ -S "$work/speech.sock" ]; then break; fi
    kill -0 "$speech"
    sleep .1
done
test -S "$work/speech.sock"
for attempt in $(seq 1 30); do
    if gdbus call --session --dest org.freedesktop.portal.Desktop --object-path /org/freedesktop/portal/desktop \
        --timeout 1 --method org.freedesktop.DBus.Properties.Get org.freedesktop.portal.Print version > portal-version.log 2>&1; then break; fi
    sleep .1
done
grep -q uint32 portal-version.log
orca --speech-system speech-dispatcher --debug --debug-file "$work/orca.log" > reader.log 2>&1 &
reader=$!
processes="$reader $processes"
for attempt in $(seq 1 45); do
    if grep -q 'SPEECH OUTPUT:.*Screen reader on' "$work/orca.log" 2>/dev/null; then break; fi
    kill -0 "$reader"
    sleep .16
done
grep -q 'SPEECH OUTPUT:.*Screen reader on' "$work/orca.log"
"$program" > app.log 2>&1 &
processes="$! $processes"
timeout 55s /usr/bin/python3 "$driver" "$work"
