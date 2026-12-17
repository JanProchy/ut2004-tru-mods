#!/bin/bash
# UTDV stream: grabs the spectator display (:1), overlays the NetBench feed and sends it to Twitch.
# Runs as root (reads /etc/utdv-stream/twitch.key). Sent over RTMPS; the key is in ffmpeg's arguments, so the
# container must stay single-purpose (no other users who could list its processes). Only the public broadcast snapshot reaches the graphics renderer.
set -u
FEED=${FEED:-http://192.168.0.117:8790}
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
GRAPHICS=(python3 -I "$HERE/overlay.py" --feed "$FEED")
# One transparent plane at 4 Hz over a 30 fps X11 capture. Wall clock timestamps
# prevent a delayed graphics frame from accumulating drift relative to PulseAudio.
PLANE=(-use_wallclock_as_timestamps 1 -f rawvideo -pixel_format rgba -video_size 1920x1080 -framerate 4 -i pipe:0)
if [[ -n ${PREVIEW:-} ]]; then
  # The preview branch never reads the key or connects to an ingest endpoint.
  INPUT=(-f x11grab -draw_mouse 0 -video_size 1920x1080 -i :1)
  [[ -z ${PREVIEW_BG:-} ]] || INPUT=(-i "$PREVIEW_BG")
  [[ -z ${PREVIEW_DATA:-} ]] || GRAPHICS+=(--snapshot "$PREVIEW_DATA")
  "${GRAPHICS[@]}" | ffmpeg -hide_banner -loglevel error -y "${INPUT[@]}" "${PLANE[@]}" \
    -filter_complex '[0:v][1:v]overlay=shortest=1:format=auto' -frames:v 1 "$PREVIEW"
  exit $?
fi
# switched off in ut-admin (the feed's control.json): send nothing until it is on again. When the feed does not
# answer, its last answer holds (run/stream-enabled, kept by gate.py); with no answer ever seen, the stream stays off.
LASTON=/mnt/data/stream/run/stream-enabled
enabled() {
  local v
  v=$(curl -s -m 3 -f "$FEED/control.json" | python3 -I -c 'import json,sys; e=json.load(sys.stdin)["enabled"]; assert isinstance(e, bool); print(e)' 2>/dev/null)
  # run/stream-enabled is the gate's (gate.py writes it); this script only reads it when the feed does not answer
  [[ $v == True || $v == False ]] || v=$(cat "$LASTON" 2>/dev/null || echo False)
  [[ $v == True ]]
}
until enabled; do sleep 5; done
KEY=$(tr -d '\n' < /etc/utdv-stream/twitch.key)
PROG=/mnt/data/stream/run/ffmpeg-progress
XPID=$(pgrep -o -f "Xvfb :1 ")
rm -f "$PROG"
# watchdog: ffmpeg is stopped (and systemd starts this script again) when the frame count stops rising for 30 s
# (no progress at all counts too: a start that hangs before the first frame is stopped after about 70 s),
# the output runs below 20 fps for 30 s (a choppy stream), or display :1 is a different Xvfb than at start
( last=-1; same=0; slow=0; sleep 30
  while sleep 10; do
    n=$(grep -a '^frame=' "$PROG" 2>/dev/null | tail -1 | cut -d= -f2)
    fps=$(grep -a '^fps=' "$PROG" 2>/dev/null | tail -1 | cut -d= -f2 | cut -d. -f1)
    if [[ -n "$fps" ]] && (( fps < 20 )); then slow=$((slow + 1)); else slow=0; fi
    if (( slow >= 3 )); then echo "watchdog: output at $fps fps for 30 s, restarting ffmpeg"; pkill -P $$ -x ffmpeg; break; fi
    if ! enabled; then echo "stream switched off"; pkill -P $$ -x ffmpeg; break; fi
    if [[ "$(pgrep -o -f "Xvfb :1 ")" != "$XPID" ]]; then echo "watchdog: display :1 changed, restarting ffmpeg"; pkill -P $$ -x ffmpeg; break; fi
    if [[ "$n" == "$last" ]]; then same=$((same + 1)); else same=0; fi
    last=$n
    if (( same >= 3 )); then echo "watchdog: no new frames for 30 s (frame=${n:-none}), restarting ffmpeg"; pkill -P $$ -x ffmpeg; break; fi
  done ) &
WATCH=$!
trap 'kill $WATCH 2>/dev/null' EXIT
"${GRAPHICS[@]}" | nice -n 5 ffmpeg -progress "$PROG" -stats_period 5 -hide_banner -loglevel warning -nostdin \
  -thread_queue_size 64 -f x11grab -draw_mouse 0 -framerate 30 -video_size 1920x1080 -i :1 \
  -thread_queue_size 1024 -f pulse -server unix:/mnt/data/stream/run/pulse.sock -i stream.monitor \
  "${PLANE[@]}" -filter_complex '[0:v][2:v]overlay=shortest=1:format=yuv420[out]' -map '[out]' -map 1:a -r 30 -c:v h264_nvenc -preset p4 -tune ll -rc cbr -b:v 4500k -maxrate 4500k -bufsize 9000k -g 60 -pix_fmt yuv420p \
  -c:a aac -b:a 64k -shortest -f flv "rtmps://live.twitch.tv:443/app/$KEY"
echo "ffmpeg exited ($?)"
exit 1   # systemd starts a fresh stream
