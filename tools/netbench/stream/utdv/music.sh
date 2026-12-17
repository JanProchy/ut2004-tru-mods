#!/bin/bash
# UTDV stream: plays the game's own soundtrack quietly into the stream's PulseAudio sink, where the encoder already
# records the game sound. A process of its own: a bad track or a restart here never touches the video. Runs as user ut.
# MUSIC_LUFS sets the loudness (the game alone averages about -31 LUFS, shots are far above it).
set -u
MUSIC=${MUSIC:-/mnt/data/stream/UT2004/Music}
LUFS=${MUSIC_LUFS:--24}
SERVER=${PULSE_SERVER:-unix:/mnt/data/stream/run/pulse.sock}
shopt -s nullglob
while :; do
  tracks=("$MUSIC"/KR-*.ogg "$MUSIC"/SDG-ONS*.ogg)
  (( ${#tracks[@]} )) || { echo "no music in $MUSIC"; exit 1; }
  ok=0
  while IFS= read -r track; do
    echo "playing $(basename "$track" .ogg)"
    # the tracks differ by 12 dB, loudnorm levels them; the sink's clock paces the decoder
    ffmpeg -nostdin -hide_banner -loglevel error -i "$track" \
      -af "afade=t=in:d=2,loudnorm=I=$LUFS:TP=-6:LRA=7,aresample=48000" \
      -f pulse -server "$SERVER" -name "UT2004 soundtrack" -device stream music && ok=1
  done < <(printf '%s\n' "${tracks[@]}" | shuf)
  (( ok )) || { echo "no track could be played"; exit 1; }   # systemd waits and tries again
done
