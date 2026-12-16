#!/usr/bin/env bash
# Lift study (TRUNetBench t25 lift aims): one queue per bench instance. Runs the rows of $PLAN (default lift-plan.txt,
# "instance|label|mode|pu|aim|netem") whose instance is $1, one after another, 300 s each on DM-Rankin at 90 Hz, into
# $LIFT_OUT. Started for all instances by lift-study.sh.
set -u
I="$1"; cd "$(dirname "$(readlink -f "$0")")"
grep -v "^#" "${PLAN:-lift-plan.txt}" | awk -v i="$I" -F"|" "\$1==i" | while IFS="|" read -r inst label mode pu aim netem; do
  echo "$(date -Is) start $label"
  OUT=${LIFT_OUT:-$HOME/netbench-reviews/lift-20261216} BENCH_INSTANCE=$inst PU=$pu bash run.sh "$label" "$mode" "$aim" 300 "$netem" 1 90 DM-Rankin > ${LIFT_OUT:-$HOME/netbench-reviews/lift-20261216}/queue-$label.log 2>&1 < /dev/null
  echo "$(date -Is) done $label rc=$?"
done
