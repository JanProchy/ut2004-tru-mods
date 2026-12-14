#!/usr/bin/env bash
# One benchmark run: starts the bench server on netcup (server-bench.sh), connects the bench client from this
# machine (Docker, null renderer, optional tc netem), collects both logs and prints the result (analyze.py).
#
# Usage: bash run.sh <label> <newnet|stock> <body|head|miss|move|feet|self|block|knock|lie-body|lie-high|lie-head|lie-wall|lie-eye> <seconds> ["netem options"] [seed] [tick] [map]
#   e.g. bash run.sh newnet-body-20ms newnet body 300 "delay 20ms 4ms" 1 90
# Env: BENCH_INSTANCE (1-3: which bench server, port 7807/7817/7827; default 1),
#      TARGET (set = the target is a second client "BenchTarget" with this netem, "none" = no netem; unset = scripted bot target),
#      MOVE (shooter movement seed for NBMoveInteraction, empty = shooter stands still), PU (UTComp package, default TRUUTComp_t13),
#      WEAPON (bench weapon profile, e.g. rocket, flak, shock, combo; empty = lg, see docs/netbench/universal-benchmark.md),
#      PB (bench package; default TRUNetBench_t19, t20 for aim move, t21 for any other weapon and the aims feet/self/block/knock),
#      FPS (client frame cap, default 120), NETSPEED (default 25000), OUT (default ~/netbench-results)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LABEL="$1"; MODE="$2"; AIM="$3"; SECS="$4"; NETEM="${5:-}"; SEED="${6:-1}"; TICK="${7:-90}"; MAP="${8:-DM-Rankin}"
PU="${PU:-TRUUTComp_t13}"; WEAPON="${WEAPON:-}"
# lie-body needs t24, other lie-* needs t23, weapon profiles and the knockback/shield aims t21, move (smoothness) t20
if [[ "$AIM" == lie-body ]]; then PBDEF=TRUNetBench_t24
elif [[ "$AIM" =~ ^(lie-high|lie-head|lie-wall|lie-eye)$ ]]; then PBDEF=TRUNetBench_t23
elif [[ -n "$WEAPON" && "$WEAPON" != lg ]] || [[ "$AIM" =~ ^(feet|self|block|knock)$ ]]; then PBDEF=TRUNetBench_t21
elif [[ "$AIM" == move ]]; then PBDEF=TRUNetBench_t20; else PBDEF=TRUNetBench_t19; fi
# the stuck-fire aims (tap, taphold, death) exist only in the TRUNetBench builds that have them: PB is required, and
# the extra URL options (NB_URL) and MutUTComp settings (UTC_EXTRA) are only for them, so they never alter a
# standard benchmark run; their result is stuck-analyze.py, not analyze.py
STUCK=""; [[ "$AIM" =~ ^(tap|taphold|death)$ ]] && STUCK=1
if [[ -n "$STUCK" && -z "${PB:-}" ]]; then echo "aim $AIM needs PB=<TRUNetBench build with the stuck-fire aims>" >&2; exit 1; fi
if [[ -z "$STUCK" && -n "${NB_URL:-}${UTC_EXTRA:-}" ]]; then echo "NB_URL / UTC_EXTRA are only for the aims tap, taphold, death" >&2; exit 1; fi
[[ "${NB_URL:-}" =~ ^[A-Za-z0-9_.=?]*$ ]] || { echo "NB_URL: Key=Value?Key=Value" >&2; exit 1; }
[[ "${UTC_EXTRA:-}" =~ ^[A-Za-z0-9_.=,]*$ ]] || { echo "UTC_EXTRA: Key=Value,Key=Value" >&2; exit 1; }
PB="${PB:-$PBDEF}"
FPS="${FPS:-120}"; NETSPEED="${NETSPEED:-25000}"
HOST=${BENCH_HOST:-ut2004}; IP=${BENCH_IP:-159.195.136.120}
BI="${BENCH_INSTANCE:-1}"; SUF=""; [[ "$BI" != 1 ]] && SUF="$BI"
PORT=$((7797 + 10 * BI)); TB="/opt/ut2004-bench$SUF"; NB="/tmp/netbench$SUF"
# each bench instance has its own client copy (~/ut2004-client-b<N>: hardlinked data, own ini files): parallel runs
# rewrote the shared ini files and packages while another instance's client was loading (broke HexedNET)
UT="${UTDIR:-$HOME/ut2004-client-b${BENCH_INSTANCE:-1}}"; [[ -d "$UT/System" ]] || UT="$HOME/ut2004-client"
DIR="${RUN_DIR:-${OUT:-$HOME/netbench-results}/$(date +%Y%m%d-%H%M%S)-$LABEL}"
mkdir -p "$DIR"

ssh "$HOST" "rm -rf $NB && mkdir $NB" && tar -C "$HERE" -czf - . | ssh "$HOST" "tar -C $NB -xzf -"
ssh "$HOST" "sudo BENCH_INSTANCE=$BI UTC_EXTRA='${UTC_EXTRA:-}' bash $NB/server-bench.sh start $MODE $PU $PB $TICK $MAP 'NBAim=$AIM?NBSeed=$SEED?NBMove=${MOVE:-0}?NBHumanTarget=$([[ -n "${TARGET:-}" ]] && echo 1 || echo 0)${WEAPON:+?NBWeapon=$WEAPON}${NB_URL:+?$NB_URL}'" | tee "$DIR/server-start.txt"
# companion packages of netcodes/<Package>.with (see server-bench.sh) go to the client too
WITHP=$(sed -n 's/^\([A-Za-z0-9_]*\)\.[A-Za-z0-9_]*$/\1/p' "$HERE/netcodes/${PU%%.*}.with" 2>/dev/null || true)
for p in $WITHP "${PU%%.*}" "$PB"; do
  ssh "$HOST" "cat $TB/System/$p.u" > "$UT/System/$p.u.tmp$BI" && mv "$UT/System/$p.u.tmp$BI" "$UT/System/$p.u"
done
PASS=$(ssh "$HOST" "sudo grep -m1 '^GamePassword=' $TB/System/BenchServer.ini" | cut -d= -f2- | tr -d '\r')
python3 -I "$HERE/setup-client.py" "$UT/System" "$FPS" "$NETSPEED"
cat > "$DIR/run.txt" <<INFO
label=$LABEL mode=$MODE aim=$AIM secs=$SECS netem=$NETEM seed=$SEED tick=$TICK map=$MAP fps=$FPS netspeed=$NETSPEED move=${MOVE:-} target=${TARGET:-bot} bench_instance=$BI
pu=$PU pb=$PB weapon=${WEAPON:-lg} date=$(date -Is)${NETEM_IN:+ netem_in=$NETEM_IN}${TARGET_IN:+ target_in=$TARGET_IN}${NB_URL:+ nb_url=$NB_URL}${UTC_EXTRA:+ utc_extra=$UTC_EXTRA}
INFO

set +e
TCID=""
if [[ -n "${TARGET:-}" ]]; then
  TNETEM="$TARGET"; [[ "$TNETEM" == none ]] && TNETEM=""
  TCID=$(docker run -d --rm --cap-add NET_ADMIN -v "$UT":/ut -v "$DIR":/out -v "$HERE":/scripts:ro --shm-size=512m \
    ut2004-netbench bash /scripts/client-session.sh "$((SECS + 25))" "$IP:$PORT?password=$PASS?Name=BenchTarget" "$TNETEM" target "${TARGET_IN:-}")
  sleep 8
fi
docker run --rm --cap-add NET_ADMIN -v "$UT":/ut -v "$DIR":/out -v "$HERE":/scripts:ro --shm-size=512m \
  ut2004-netbench bash /scripts/client-session.sh "$SECS" "$IP:$PORT?password=$PASS?Name=Bench" "$NETEM" client "${NETEM_IN:-}"
if [[ -n "$TCID" ]]; then docker stop -t 5 "$TCID" >/dev/null 2>&1; fi
set -e

# fetch the server log; retried, because a lost log loses the whole run
for try in 1 2 3 4 5; do
  ssh -o ConnectTimeout=15 "$HOST" "sudo BENCH_INSTANCE=$BI bash $NB/server-bench.sh stop; sleep 1; sudo cat $TB/System/bench.log" > "$DIR/server.log" && [[ -s "$DIR/server.log" ]] && break
  echo "server log fetch failed (try $try)" >&2; sleep 10
done
if [[ -n "$STUCK" ]]; then python3 -I "$HERE/stuck-analyze.py" "$DIR" | tee "$DIR/stuck.txt"
else python3 -I "$HERE/analyze.py" "$DIR" | tee "$DIR/result.txt"; fi
