#!/usr/bin/env bash
# Lift study: starts one lift-queue.sh per bench instance in $PLAN (default lift-plan.txt) and a lift-status.py next to
# each (status.json for the stream feed), into $LIFT_OUT (default ~/netbench-reviews/lift-<date>). Queues start 40 s
# apart: parallel starts raced on the redirect install, and many parallel ssh connections get the home IP locked out
# by the bench host's sshd (use ControlMaster for Host ut2004). Analyse with: lift-analyze.py "$LIFT_OUT" --label lift-
set -u
cd "$(dirname "$(readlink -f "$0")")"
export PLAN=$(readlink -f "${PLAN:-lift-plan.txt}")
export LIFT_OUT=${LIFT_OUT:-$HOME/netbench-reviews/lift-$(date +%Y%m%d)}
mkdir -p "$LIFT_OUT"
for i in $(grep -v '^#' "$PLAN" | cut -d'|' -f1 | sort -u); do
  setsid nohup python3 -I lift-status.py "$i" > /dev/null 2>&1 < /dev/null &
  setsid nohup bash lift-queue.sh "$i" > "$LIFT_OUT/queue-inst$i.log" 2>&1 < /dev/null &
  echo "instance $i: queue started, log $LIFT_OUT/queue-inst$i.log"
  sleep 40
done
