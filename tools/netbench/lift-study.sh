#!/usr/bin/env bash
# Lift study: starts one lift-queue.sh per bench instance in $PLAN (default lift-plan.txt) and a lift-status.py next to
# each (status.json for the stream feed), into $LIFT_OUT (default ~/netbench-reviews/lift-<date>). Queues start 40 s
# apart: parallel starts raced on the redirect install, and many parallel ssh connections get the home IP locked out
# by the bench host's sshd (use ControlMaster for Host ut2004). Analyse with: lift-analyze.py "$LIFT_OUT" --label lift-
set -u
HERE=$(dirname "$(readlink -f "$0")")
# paths given relative to where this is called from, resolved before anything changes directory
PLAN=$(readlink -f "${PLAN:-$HERE/lift-plan.txt}")
LIFT_OUT=$(readlink -m "${LIFT_OUT:-$HOME/netbench-reviews/lift-$(date +%Y%m%d)}")
export PLAN LIFT_OUT
[[ -f "$PLAN" ]] || { echo "no plan: $PLAN" >&2; exit 1; }
bad=$(grep -v '^[[:space:]]*\(#\|$\)' "$PLAN" | awk -F'|' 'NF != 6 || $1 !~ /^[0-9]+$/ || seen[$2]++ { print NR": "$0 }')
[[ -z "$bad" ]] || { echo "bad plan rows (need instance|label|mode|pu|aim|netem, unique labels):" >&2; echo "$bad" >&2; exit 1; }
insts=$(grep -v '^[[:space:]]*\(#\|$\)' "$PLAN" | cut -d'|' -f1 | sort -un)
[[ -n "$insts" ]] || { echo "no runs in $PLAN" >&2; exit 1; }
mkdir -p "$LIFT_OUT"
cd "$HERE"
for i in $insts; do
  : > "$LIFT_OUT/queue-inst$i.log"   # a fresh log before either process starts: never an old run's "done"
  setsid nohup python3 -I lift-status.py "$i" > "$LIFT_OUT/status-inst$i.log" 2>&1 < /dev/null &
  setsid nohup bash lift-queue.sh "$i" > "$LIFT_OUT/queue-inst$i.log" 2>&1 < /dev/null &
  echo "instance $i: queue started, log $LIFT_OUT/queue-inst$i.log"
  sleep 40
done
