#!/usr/bin/env bash
# One benchmark run: starts the bench server on netcup (server-bench.sh), connects the bench client from this
# machine (Docker, null renderer, optional tc netem), collects both logs and prints the result (analyze.py).
#
# Usage: bash run.sh <label> <newnet|stock> <body|head> <seconds> ["netem options"] [seed] [tick] [map]
#   e.g. bash run.sh newnet-body-20ms newnet body 300 "delay 20ms 4ms" 1 90
# Env: MOVE (shooter movement seed for NBMoveInteraction, empty = shooter stands still), PU (UTComp package, default TRUUTComp_t13), PB (bench package, default TRUNetBench_t12),
#      FPS (client frame cap, default 120), NETSPEED (default 25000), OUT (default ~/netbench-results)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LABEL="$1"; MODE="$2"; AIM="$3"; SECS="$4"; NETEM="${5:-}"; SEED="${6:-1}"; TICK="${7:-90}"; MAP="${8:-DM-Rankin}"
PU="${PU:-TRUUTComp_t13}"; PB="${PB:-TRUNetBench_t12}"
FPS="${FPS:-120}"; NETSPEED="${NETSPEED:-25000}"
HOST=ut2004; IP=159.195.136.120; PORT=7807
UT=~/ut2004-client
DIR="${RUN_DIR:-${OUT:-$HOME/netbench-results}/$(date +%Y%m%d-%H%M%S)-$LABEL}"
mkdir -p "$DIR"

ssh "$HOST" 'rm -rf /tmp/netbench' && tar -C "$HERE/.." -czf - netbench | ssh "$HOST" 'tar -C /tmp -xzf -'
ssh "$HOST" "sudo bash /tmp/netbench/server-bench.sh start $MODE $PU $PB $TICK $MAP 'NBAim=$AIM?NBSeed=$SEED?NBMove=${MOVE:-0}'" | tee "$DIR/server-start.txt"
for p in "${PU%%.*}" "$PB"; do
  ssh "$HOST" "cat /opt/ut2004-bench/System/$p.u" > "$UT/System/$p.u"
done
PASS=$(ssh "$HOST" "sudo grep -m1 '^GamePassword=' /opt/ut2004-bench/System/BenchServer.ini" | cut -d= -f2- | tr -d '\r')
python3 -I "$HERE/setup-client.py" "$UT/System" "$FPS" "$NETSPEED"
cat > "$DIR/run.txt" <<INFO
label=$LABEL mode=$MODE aim=$AIM secs=$SECS netem=$NETEM seed=$SEED tick=$TICK map=$MAP fps=$FPS netspeed=$NETSPEED move=${MOVE:-}
pu=$PU pb=$PB date=$(date -Is)
INFO

set +e
docker run --rm --cap-add NET_ADMIN -v "$UT":/ut -v "$DIR":/out -v "$HERE":/scripts:ro --shm-size=512m \
  ut2004-netbench bash /scripts/client-session.sh "$SECS" "$IP:$PORT?password=$PASS?Name=Bench" "$NETEM"
set -e

# fetch the server log; retried, because a lost log loses the whole run
for try in 1 2 3 4 5; do
  ssh -o ConnectTimeout=15 "$HOST" "sudo bash /tmp/netbench/server-bench.sh stop; sleep 1; sudo cat /opt/ut2004-bench/System/bench.log" > "$DIR/server.log" && [[ -s "$DIR/server.log" ]] && break
  echo "server log fetch failed (try $try)" >&2; sleep 10
done
python3 -I "$HERE/analyze.py" "$DIR" | tee "$DIR/result.txt"
