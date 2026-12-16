#!/usr/bin/env bash
# Lift study (TRUNetBench t25 lift aims): one queue per bench instance. Runs the rows of $PLAN (default lift-plan.txt,
# "instance|label|mode|pu|aim|netem") whose instance is $1, one after another, 300 s each on DM-Rankin at 90 Hz, into
# $LIFT_OUT. Started for all instances by lift-study.sh. Log lines (read by lift-status.py):
#   <iso time> start <label> dir=<run dir>
#   <iso time> done <label> rc=<exit code> dir=<run dir>
#   <iso time> queue end
set -u
I="$1"
PLAN=$(readlink -f "${PLAN:-$(dirname "$(readlink -f "$0")")/lift-plan.txt}")
OUTDIR=$(readlink -m "${LIFT_OUT:-$HOME/netbench-reviews/lift-$(date +%Y%m%d)}")
mkdir -p "$OUTDIR"
cd "$(dirname "$(readlink -f "$0")")"
trap 'echo "$(date -Is) queue end"' EXIT
trap 'exit 143' TERM INT HUP   # so the EXIT trap runs when the queue is stopped
# the study is a stationary LG shooter against the bot target: no inherited setting may change it
unset TARGET MOVE WEAPON PB NETEM_IN RUN_DIR NB_URL UTC_EXTRA
grep -v '^[[:space:]]*\(#\|$\)' "$PLAN" | awk -v i="$I" -F'|' '$1==i' | while IFS='|' read -r inst label mode pu aim netem; do
  dir="$OUTDIR/$(date +%Y%m%d-%H%M%S)-$label"
  echo "$(date -Is) start $label dir=$dir"
  OUT="$OUTDIR" RUN_DIR="$dir" BENCH_INSTANCE="$inst" PU="$pu" bash run.sh "$label" "$mode" "$aim" 300 "$netem" 1 90 DM-Rankin \
    > "$OUTDIR/queue-$label.log" 2>&1 < /dev/null
  rc=$?
  echo "$(date -Is) done $label rc=$rc dir=$dir"
done
