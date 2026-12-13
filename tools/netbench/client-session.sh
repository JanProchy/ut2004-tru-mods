#!/usr/bin/env bash
# Runs inside the ut2004-netbench container: optional tc netem on eth0, Xvfb, client with the null renderer,
# then stops after <seconds> and copies the client log to /out. <who>-net.txt: the container's bytes from 20 s in
# (map loaded) to the end, the bandwidth the netcode costs.
# Usage: client-session.sh <seconds> <URL> [egress netem] [name: client | target] [ingress netem]
set -uo pipefail
SECS="$1"; URL="$2"; NETEM="${3:-}"; WHO="${4:-client}"; IN_NETEM="${5:-}"
if [[ -n "$NETEM" ]]; then
  tc qdisc add dev eth0 root netem $NETEM || { echo "netem failed" >&2; exit 1; }
  tc qdisc show dev eth0 > "/out/$WHO-netem.txt"
fi
if [[ -n "$IN_NETEM" ]]; then
  ip link add ifb0 type ifb && ip link set dev ifb0 up &&
    tc qdisc add dev eth0 handle ffff: ingress &&
    tc filter add dev eth0 parent ffff: protocol all u32 match u32 0 0 action mirred egress redirect dev ifb0 &&
    tc qdisc add dev ifb0 root netem $IN_NETEM || { echo "ingress netem failed" >&2; exit 1; }
  tc qdisc show dev ifb0 > "/out/$WHO-netem-in.txt"
fi
export DISPLAY=:1
Xvfb :1 -screen 0 640x480x24 -nolisten tcp >/dev/null 2>&1 &
sleep 1
cd /ut/System
LOGF="bench-$WHO-$HOSTNAME.log"   # several clients share the game directory
rm -f "$LOGF"
./ut2004-bin "$URL" ini=BenchClient.ini userini=BenchUser.ini -nohomedir log="$LOGF" >"/out/$WHO-stdout.log" 2>&1 &
PID=$!
NS=/sys/class/net/eth0/statistics
NET0=""; T0=0
for ((i = 0; i < SECS; i++)); do
  sleep 1
  (( i == 19 )) && { NET0="rx0=$(cat $NS/rx_bytes) tx0=$(cat $NS/tx_bytes)"; T0=$(date +%s%N); }
  kill -0 $PID 2>/dev/null || { echo "client exited after ${i}s"; break; }
  (( i % 30 == 29 )) && cp "$LOGF" "/out/$WHO.log" 2>/dev/null
done
if [[ -n "$NET0" ]]; then
  MS=$(( ($(date +%s%N) - T0) / 1000000 ))
  printf '%s rx1=%s tx1=%s secs=%d.%03d\n' "$NET0" "$(cat $NS/rx_bytes)" "$(cat $NS/tx_bytes)" $((MS / 1000)) $((MS % 1000)) > "/out/$WHO-net.txt"
fi
kill $PID 2>/dev/null; sleep 2; kill -9 $PID 2>/dev/null
cp "$LOGF" "/out/$WHO.log" 2>/dev/null && rm -f "$LOGF"
