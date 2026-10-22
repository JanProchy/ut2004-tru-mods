#!/usr/bin/env bash
# Runs inside the ut2004-netbench container: optional tc netem on eth0, Xvfb, client with the null renderer,
# then stops after <seconds> and copies the client log to /out.
# Usage: client-session.sh <seconds> <URL> [netem options, e.g. "delay 20ms 5ms loss 0.5%"] [name: client | target]
set -uo pipefail
SECS="$1"; URL="$2"; NETEM="${3:-}"; WHO="${4:-client}"
if [[ -n "$NETEM" ]]; then
  tc qdisc add dev eth0 root netem $NETEM || { echo "netem failed" >&2; exit 1; }
  tc qdisc show dev eth0 > "/out/$WHO-netem.txt"
fi
export DISPLAY=:1
Xvfb :1 -screen 0 640x480x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
cd /ut/System
LOGF="bench-$WHO-$HOSTNAME.log"   # several clients share the game directory
rm -f "$LOGF"
./ut2004-bin "$URL" ini=BenchClient.ini userini=BenchUser.ini -nohomedir log="$LOGF" >"/out/$WHO-stdout.log" 2>&1 &
PID=$!
for ((i = 0; i < SECS; i++)); do
  sleep 1
  kill -0 $PID 2>/dev/null || { echo "client exited after ${i}s"; break; }
  (( i % 30 == 29 )) && cp "$LOGF" "/out/$WHO.log" 2>/dev/null
done
kill $PID 2>/dev/null; sleep 2; kill -9 $PID 2>/dev/null
cp "$LOGF" "/out/$WHO.log" 2>/dev/null && rm -f "$LOGF"
