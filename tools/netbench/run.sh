#!/usr/bin/env bash
# One benchmark run: starts the bench server on netcup (server-bench.sh), connects the bench client from this
# machine (Docker, null renderer, optional tc netem), collects both logs and prints the result (analyze.py).
#
# Usage: bash run.sh <label> <newnet|stock> <body|head|miss|move|duel|duel-wall|feet|self|block|knock|lie-body|lie-high|lie-head|lie-wall|lie-eye|move-lift|move-pad|lift-body|lift-head|lift-miss> <seconds> ["netem options"] [seed] [tick] [map]
#   e.g. bash run.sh newnet-body-20ms newnet body 300 "delay 20ms 4ms" 1 90
# Env: BENCH_INSTANCE (1-3: which bench server, port 7807/7817/7827; default 1),
#      TARGET (set = the target is a second client "BenchTarget" with this netem, "none" = no netem; unset = scripted bot target),
#      MOVE (shooter movement seed for NBMoveInteraction, empty = shooter stands still), PU (UTComp package, default TRUUTComp_t13),
#      WEAPON (bench weapon profile, e.g. rocket, flak, shock, combo; empty = lg, see docs/netbench/universal-benchmark.md),
#      PB (bench package; default TRUNetBench_t19, t20 for aim move, t21 for any other weapon and the aims feet/self/block/knock),
#      all of them TRUNetBench_t36 on DM-NetBench (t37 for WEAPON=shield),
#      TRUNetBench_t38 on DM-NetBench3 (suite ride2: the hall of DM-NetBench with a lift and jump pads in it) and DM-NetBench2,
#      RIDE: the aims move-lift and move-pad need TARGET and DM-NetBench3 (move-lift: any map with a lift) and use t38,
#      DUEL: the aims duel and duel-wall need TARGET and MOVE (both players move) and use t26,
#      FPS (client frame cap, default 120), NETSPEED (default 25000), OUT (default ~/netbench-results)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LABEL="$1"; MODE="$2"; AIM="$3"; SECS="$4"; NETEM="${5:-}"; SEED="${6:-1}"; TICK="${7:-90}"; MAP="${8:-DM-Rankin}"
PU="${PU:-TRUUTComp_t13}"; WEAPON="${WEAPON:-}"
# DM-NetBench (suite std2) runs every test on t31; the older suites keep the builds their results were measured with:
# lie-body needs t24, other lie-* needs t23, weapon profiles and the knockback/shield aims t21, move (smoothness) t20
if [[ "$AIM" == duel || "$AIM" == duel-wall ]]; then
  [[ -n ${TARGET:-} && ${MOVE:-} =~ ^[1-9][0-9]*$ && ${WEAPON:-lg} == lg ]] || { echo "aim $AIM needs TARGET (a second client), MOVE (the shooter's movement seed) and no WEAPON" >&2; exit 1; }
fi
if [[ "$AIM" == move-lift || "$AIM" == move-pad ]]; then
  [[ -n ${TARGET:-} && ${WEAPON:-lg} == lg ]] || { echo "aim $AIM needs TARGET (a second client) and no WEAPON" >&2; exit 1; }
fi
# t37 = t36 + a direct switch to the bench weapon when GetWeapon leaves none pending (NetcodePlus kept the Assault Rifle
# in the shield gun tests, no shot). Only the shield gun rows use it: every other test keeps the build it was measured on.
if [[ "$MAP" == DM-NetBench && "$WEAPON" == shield ]]; then PBDEF=TRUNetBench_t37
# std1's shield rows were measured on t21, which has the same gap: NetcodePlus alone runs them on t37 (Morte, 20 Dec 2026).
elif [[ "$WEAPON" == shield && "$PU" == NetcodePlus_* ]]; then PBDEF=TRUNetBench_t37
# t38 = t37 + the aims move-lift and move-pad
elif [[ "$MAP" == DM-NetBench[23] || "$AIM" == move-lift || "$AIM" == move-pad ]]; then PBDEF=TRUNetBench_t38
elif [[ "$MAP" == DM-NetBench ]]; then PBDEF=TRUNetBench_t36
elif [[ "$AIM" =~ ^lift-(body|head|miss)$ ]]; then PBDEF=TRUNetBench_t25
elif [[ "$AIM" == duel || "$AIM" == duel-wall ]]; then PBDEF=TRUNetBench_t26
elif [[ "$AIM" == lie-body ]]; then PBDEF=TRUNetBench_t24
elif [[ "$AIM" =~ ^(lie-high|lie-head|lie-wall|lie-eye)$ ]]; then PBDEF=TRUNetBench_t23
elif [[ -n "$WEAPON" && "$WEAPON" != lg ]] || [[ "$AIM" =~ ^(feet|self|block|knock)$ ]]; then PBDEF=TRUNetBench_t21
elif [[ "$AIM" == move ]]; then PBDEF=TRUNetBench_t20; else PBDEF=TRUNetBench_t19; fi
# the stuck-fire aims (tap, taphold, death) exist only in the TRUNetBench builds that have them: PB is required, and
# extra options are forbidden on standard runs. Calibration accepts only its two named probe settings.
STUCK=""; [[ "$AIM" =~ ^(tap|taphold|death)$ ]] && STUCK=1
if [[ -n "$STUCK" && -z "${PB:-}" ]]; then echo "aim $AIM needs PB=<TRUNetBench build with the stuck-fire aims>" >&2; exit 1; fi
CAL=0
if [[ ${PB:-} == TRUNetBench_cal7 ]]; then
  [[ ${NB_TIMING:-} == 1 && ${NB_NO_FEED:-} == 1 && ${NB_WIDE:-} == 1 && -z ${UTC_EXTRA:-} &&
     ${NB_URL:-} == 'NBProbe=3?NBPeriod=2' && "$SECS" == 240 && "$TICK" == 90 && "$MAP" == DM-Rankin &&
     "$WEAPON" == lg && -n ${TARGET:-} && "$AIM" =~ ^(body|head)$ ]] || { echo "cal7 needs the wide-study settings (NB_TIMING, NB_NO_FEED, NB_WIDE, NBProbe=3?NBPeriod=2, 240 s, tick 90, DM-Rankin, lg, live target, body or head)" >&2; exit 1; }
  python3 -I "$HERE/wide.py" --check-launch "$LABEL" "$MODE" "$AIM" "$NETEM" "$SEED" "$PU"
  CAL=1
elif [[ ${PB:-} =~ ^TRUNetBench_cal[1-6]$ ]]; then
  if [[ "$PB" == TRUNetBench_cal6 && ${NB_REPEAT:-} == 1 ]]; then
    case "$MODE/$PU" in
      newnet/TRUUTComp_v16|newnet/TRUUTComp_v17|newnet/UTCompv20.UTCompv20_MutUTComp__nn|stock/TRUUTComp_t23) ;;
      *) echo "cal6 repeatability does not cover $MODE $PU" >&2; exit 1 ;;
    esac
    [[ ${NB_URL:-} == 'NBProbe=3?NBPeriod=2' && "$SECS" == 240 && "$TICK" == 90 && "$MAP" == DM-Rankin ]] || { echo "cal6 repeatability needs NBProbe=3?NBPeriod=2, 240 s, tick 90 and DM-Rankin" >&2; exit 1; }
  else
    [[ "$PU" == TRUUTComp_v16 && "$MODE" == newnet ]] || { echo "calibration builds run with newnet TRUUTComp_v16 only (cal6 with NB_REPEAT=1: the four repeatability packages)" >&2; exit 1; }
  fi
  [[ ${NB_TIMING:-} == 1 && ${NB_NO_FEED:-} == 1 && -n ${TARGET:-} && "$AIM" == body && ${WEAPON:-lg} == lg &&
     -z ${UTC_EXTRA:-} && ${NB_URL:-} =~ ^NBProbe=[123]\?NBPeriod=[02]$ ]] || { echo "Invalid isolated calibration" >&2; exit 1; }
  [[ "$PB" != TRUNetBench_cal1 || "$NB_URL" != NBProbe=3* ]] || { echo "TRUNetBench_cal1 has no NBProbe=3" >&2; exit 1; }
  CAL=1
fi
if [[ $CAL == 0 && -z "$STUCK" && -n "${NB_URL:-}${UTC_EXTRA:-}" ]]; then echo "NB_URL / UTC_EXTRA are only for the aims tap, taphold, death" >&2; exit 1; fi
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
TIMING=0
if [[ ${NB_TIMING:-0} == 1 ]]; then
  [[ "$BI" =~ ^[1-4]$ && ("$PB" == TRUNetBench_t19 || $CAL == 1) && "$UT" == "$HOME/ut2004-client-b$BI" ]] || { echo "NB_TIMING needs bench instance 1-4, its own client copy and TRUNetBench_t19 or a calibration build" >&2; exit 1; }
  [[ ${NB_NO_FEED:-} == 1 || ${NB_SCENARIO:-} =~ ^review-timing-[0-9]{8}$ ]] || { echo "NB_TIMING needs NB_NO_FEED=1 or a dated review-timing scenario" >&2; exit 1; }
  [[ "$(realpath -m "$DIR")" == "$HOME/netbench-reviews/"* && ! -e "$DIR" ]] || { echo "NB_TIMING writes only to a new directory under ~/netbench-reviews" >&2; exit 1; }
  TIMING=1
fi
mkdir -p "$DIR"
if (( CAL )); then
  # The normal server launcher stops an existing unit. Never take over a busy bench.
  ssh "$HOST" "state=\$(systemctl is-active ut2004-bench$SUF); test \"\$state\" = inactive" || {
    echo "Cannot confirm idle benchmark instance $BI" >&2; exit 1;
  }
  NB=$(ssh "$HOST" 'mktemp -d /tmp/nb-cal.XXXXXXXX')
  [[ "$NB" =~ ^/tmp/nb-cal\.[[:alnum:]]{8}$ ]] || { echo "unexpected temporary directory on the bench host" >&2; exit 1; }
  trap 'ssh "$HOST" "rm -rf -- $NB" || true' EXIT   # until stop_review takes over: a failed upload leaves nothing behind
else
  ssh "$HOST" "rm -rf $NB && mkdir $NB"
fi
tar -C "$HERE" -czf - . | ssh "$HOST" "tar -C $NB -xzf -"
if (( TIMING )); then
  stop_review() {
    ssh "$HOST" "sudo BENCH_INSTANCE=$BI bash $NB/server-bench.sh stop" || true
    if (( CAL )); then ssh "$HOST" "rm -rf -- $NB" || true; fi
  }
  trap stop_review EXIT
fi
ssh "$HOST" "sudo BENCH_INSTANCE=$BI NB_TIMING=$TIMING UTC_EXTRA='${UTC_EXTRA:-}' bash $NB/server-bench.sh start $MODE $PU $PB $TICK $MAP 'NBAim=$AIM?NBSeed=$SEED?NBMove=${MOVE:-0}?NBHumanTarget=$([[ -n "${TARGET:-}" ]] && echo 1 || echo 0)${WEAPON:+?NBWeapon=$WEAPON}${NB_URL:+?$NB_URL}'" | tee "$DIR/server-start.txt"
# companion packages of netcodes/<Package>.with (see server-bench.sh) go to the client too
WF="$HERE/netcodes/${PU%%.*}.with"
if [[ "$PU" == *__* && -f "$HERE/netcodes/${PU%%.*}__${PU##*__}.with" ]]; then WF="$HERE/netcodes/${PU%%.*}__${PU##*__}.with"; fi
WITHP=$(sed -n -e 's/^\([A-Za-z0-9_]*\)\.[A-Za-z0-9_]*$/\1/p' -e 's/^\([A-Za-z0-9_]*\)$/\1/p' "$WF" 2>/dev/null || true)
# a stock package's mutator (UnrealGame.MutGameSpeed) needs no copy: the client has the same stock file
WITHP=$(grep -vxE 'UnrealGame|XGame' <<<"$WITHP" || true)
for p in $WITHP "${PU%%.*}" "$PB"; do
  # a large unchanged package (a game-type netcode, ~100 MB) is not copied again
  if [[ -f "$UT/System/$p.u" && "$(ssh "$HOST" "sha256sum $TB/System/$p.u" | cut -d' ' -f1)" == "$(sha256sum "$UT/System/$p.u" | cut -d' ' -f1)" ]]; then continue; fi
  ssh "$HOST" "cat $TB/System/$p.u" > "$UT/System/$p.u.tmp$BI" && mv "$UT/System/$p.u.tmp$BI" "$UT/System/$p.u"
done
if (( TIMING )); then
  pins=("$UT/System/${PU%%.*}.u" "$UT/System/$PB.u")
  for p in $WITHP; do pins+=("$UT/System/$p.u"); done
  bash "$HERE/verify-timing.sh" "${pins[@]}" > "$DIR/client-pins.txt"
fi
PASS=$(ssh "$HOST" "sudo grep -m1 '^GamePassword=' $TB/System/BenchServer.ini" | cut -d= -f2- | tr -d '\r')
python3 -I "$HERE/setup-client.py" "$UT/System" "$FPS" "$NETSPEED"
if [[ "$MODE" == game && "$PU" == *__* ]]; then
  # a game-type netcode's variant is a client setting (TUS: the player's NetcodeMode), appended to the client's user ini
  CINI="$HERE/netcodes/${PU%%.*}__${PU##*__}.ini"
  [[ -f "$CINI" ]] || { echo "No client settings for variant: $CINI" >&2; exit 1; }
  # a variant without client settings (only comments: a pin of release files, TRUTAM_v20__tam17) adds nothing
  { printf '\n'; grep -v '^;' "$CINI" || [[ $? == 1 ]]; } >> "$UT/System/BenchUser.ini"
  grep -A3 '^\[' "$CINI" > "$DIR/client-variant.txt" || [[ $? == 1 ]]   # 1: no match; 2: an error stops the run
fi
cat > "$DIR/run.txt" <<INFO
label=$LABEL mode=$MODE aim=$AIM secs=$SECS netem=$NETEM seed=$SEED tick=$TICK map=$MAP fps=$FPS netspeed=$NETSPEED move=${MOVE:-} target=${TARGET:-bot} bench_instance=$BI
pu=$PU pb=$PB weapon=${WEAPON:-lg} date=$(date -Is)${NETEM_IN:+ netem_in=$NETEM_IN}${TARGET_IN:+ target_in=$TARGET_IN}${NB_URL:+ nb_url=$NB_URL}${UTC_EXTRA:+ utc_extra=$UTC_EXTRA}
INFO

set +e
python3 -I "$HERE/linkwatch.py" "$IP" 80 "$DIR/link.txt" 2>/dev/null &
LINK=$!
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
kill "$LINK" 2>/dev/null; wait "$LINK" 2>/dev/null
set -e

# fetch the server log; retried, because a lost log loses the whole run
for try in 1 2 3 4 5; do
  ssh -o ConnectTimeout=15 "$HOST" "sudo BENCH_INSTANCE=$BI bash $NB/server-bench.sh stop; sleep 1; sudo cat $TB/System/bench.log" > "$DIR/server.log" && [[ -s "$DIR/server.log" ]] && break
  echo "server log fetch failed (try $try)" >&2; sleep 10
done
if [[ -n "$STUCK" ]]; then python3 -I "$HERE/stuck-analyze.py" "$DIR" | tee "$DIR/stuck.txt"
else python3 -I "$HERE/analyze.py" "$DIR" | tee "$DIR/result.txt"; fi
