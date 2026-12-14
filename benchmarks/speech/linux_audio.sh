#!/bin/sh
# File-backed playback and capture only. Never opens the user's microphone.
set -eu
compiler=$(realpath "${1:?Supply the Linux tezzc path}")
fixture=$(realpath "$(dirname "$0")/audio_device.tn")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
export ALSA_CONFIG_PATH="$scratch/asound.conf"
"$compiler" buildexe "$fixture" probe --verify
for mode in native bc ir; do
    cat > "$ALSA_CONFIG_PATH" <<EOF
pcm.silent { type null }
pcm.writer { type file slave.pcm "silent" file "$scratch/output.raw" format "raw" }
pcm.reader { type file slave.pcm "silent" file "/dev/null" infile "$scratch/output.raw" format "raw" }
pcm.!default { type asym playback.pcm "writer" capture.pcm "reader" }
EOF
    if [ "$mode" = native ]; then set -- ./probe; else set -- "$compiler" run "--$mode" "$fixture" --; fi
    "$@" roundtrip
    test "$(wc -c < output.raw)" -eq 4134
    printf '%s\n' 'pcm.!default { type hw card 99999 }' > "$ALSA_CONFIG_PATH"
    "$@" missing
    printf 'PASS %s ALSA PCM clipping, partial block, capture and missing device\n' "$mode"
done
