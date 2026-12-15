#!/usr/bin/env bash
# One isolated validation connection. Instance selects the predeclared profile.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ $# == 2 && $1 =~ ^[1-4]$ && $2 =~ ^[a-z0-9-]+$ ]] || {
    echo 'Usage: calibrate.sh <instance 1-4> <unique block label>' >&2
    exit 1
}
export BENCH_INSTANCE=$1 NB_NO_FEED=1 NB_TIMING=1 PB=TRUNetBench_cal6 PU=TRUUTComp_v16
umask 077
export OUT="$HOME/netbench-reviews/calibration-$2"
mkdir -p "$HOME/netbench-reviews"
exec 9>"$HOME/netbench-reviews/.cal-instance-$1.lock"
flock -n 9 || { echo "Calibration instance $1 is busy" >&2; exit 1; }
unset RUN_DIR UTC_EXTRA MOVE NETEM_IN TARGET_IN UTDIR
export FPS=120 NETSPEED=25000 WEAPON=lg
case $1 in
    1|4)
        profile='delay 40ms 6ms distribution normal loss 0.25%'
        seed=193
        export NETEM_IN="$profile seed 3425551754" TARGET_IN="$profile seed 4064328004"
        ;;
    2|3)
        profile='delay 30ms 15ms distribution pareto loss 1% 25%'
        seed=164
        export MOVE=664
        ;;
esac
period=0
if [[ $1 == 1 || $1 == 3 ]]; then period=2; fi
export TARGET="$profile seed 154389177" NB_URL="NBProbe=3?NBPeriod=$period"
label="cal-$2-i$1-m3-p$period"
if compgen -G "$OUT/*-$label" >/dev/null; then
    echo "Existing attempt for $label" >&2
    exit 1
fi
bash "$here/run.sh" "$label" newnet body 240 "$profile seed 2609660837" "$seed" 90 DM-Rankin
