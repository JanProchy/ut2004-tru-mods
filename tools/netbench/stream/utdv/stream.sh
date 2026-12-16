#!/bin/bash
# UTDV stream: grabs the spectator display (:1), overlays the NetBench feed and sends it to Twitch.
# Runs as root (reads /etc/utdv-stream/twitch.key). Sent over RTMPS; the key is in ffmpeg's arguments, so the
# container must stay single-purpose (no other users who could list its processes). Overlay text comes from the runner's feed.py over the LAN.
set -u
FEED=${FEED:-http://192.168.0.117:8790}
O=/mnt/data/stream/overlay
FONT=/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf
BOLD=/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf
mkdir -p "$O"
for f in header result client server; do [[ -s $O/$f.txt ]] || echo " " > "$O/$f.txt"; done
# refresh the overlay files; ffmpeg rereads them every frame, so each is replaced atomically
( while sleep 2; do
    for f in header result client server; do
      curl -s -m 2 -f "$FEED/$f.txt" -o "$O/.$f.tmp" && mv -f "$O/.$f.tmp" "$O/$f.txt"
    done
  done ) &
FETCH=$!
trap 'kill $FETCH 2>/dev/null' EXIT
DT="fontfile=$FONT:reload=1:expansion=none:fontcolor=white"
VF="drawbox=x=0:y=0:w=iw:h=150:color=black@0.62:t=fill,\
drawtext=$DT:fontfile=$BOLD:textfile=$O/header.txt:x=20:y=10:fontsize=22:line_spacing=6,\
drawtext=$DT:textfile=$O/result.txt:x=20:y=118:fontsize=20:fontcolor=0xffd75e,\
drawbox=x=0:y=ih-212:w=iw:h=212:color=black@0.62:t=fill,\
drawtext=fontfile=$BOLD:text='SHOOTER CLIENT LOG (buffered)':x=20:y=h-206:fontsize=15:fontcolor=0x8fd3ff,\
drawtext=fontfile=$BOLD:text='BENCH SERVER LOG':x=980:y=h-206:fontsize=15:fontcolor=0x8fd3ff,\
drawtext=$DT:textfile=$O/client.txt:x=20:y=h-184:fontsize=14:line_spacing=4,\
drawtext=$DT:textfile=$O/server.txt:x=980:y=h-184:fontsize=14:line_spacing=4,\
drawbox=x=958:y=ih-206:w=2:h=196:color=white@0.25:t=fill"
if [[ -n ${PREVIEW:-} ]]; then   # one overlaid frame to a PNG, nothing sent
  sleep 3
  kill $FETCH; exec ffmpeg -hide_banner -loglevel error -y -f x11grab -draw_mouse 0 -video_size 1920x1080 -i :1 -vf "$VF" -frames:v 1 "$PREVIEW"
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
trap 'kill $FETCH $WATCH 2>/dev/null' EXIT
nice -n 5 ffmpeg -progress "$PROG" -stats_period 5 -hide_banner -loglevel warning -nostdin \
  -thread_queue_size 64 -f x11grab -draw_mouse 0 -framerate 30 -video_size 1920x1080 -i :1 \
  -thread_queue_size 1024 -f pulse -server unix:/mnt/data/stream/run/pulse.sock -i stream.monitor \
  -vf "$VF" -r 30 -c:v h264_nvenc -preset p4 -tune ll -rc cbr -b:v 4500k -maxrate 4500k -bufsize 9000k -g 60 -pix_fmt yuv420p \
  -c:a aac -b:a 64k -f flv "rtmps://live.twitch.tv:443/app/$KEY"
echo "ffmpeg exited ($?)"
exit 1   # systemd starts a fresh stream
