#!/usr/bin/env bash
# Runs a whole suite for every netcode, row by row (suite.py files all), on the four bench instances.
# Finished runs are left out, so starting it again resumes a stopped re-test. Runs that failed get one more try at the end.
# Run it from a frozen copy of this folder: a git pull of the checkout must not change the bench half way.
#   systemd-run --user --unit=netbench-retest --property=WorkingDirectory=<copy> bash <copy>/retest.sh std2
#   stop: systemctl --user stop netbench-retest
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SUITE="${1:?suite name, e.g. std2}"
MAP=$(sed -n 's/^# map: *//p' "$HERE/suite-$SUITE.txt"); SECS=$(sed -n 's/^# secs: *//p' "$HERE/suite-$SUITE.txt")
[[ -n "$SECS" ]] || { echo "No suite $SUITE" >&2; exit 1; }
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
for pass in 1 2; do
  rm -f "$W"/*; python3 "$HERE/suite.py" files all --suite "$SUITE" --out "$W" || exit 1
  for first in "$W/$SUITE"-all-*-1.txt; do
    [[ -e "$first" ]] || break
    block="${first%-1.txt}"; echo "$(date -Is) pass $pass $(basename "$block")"
    for k in 1 2 3 4; do
      BENCH_INSTANCE=$k NB_MAP="${MAP:-DM-Rankin}" NB_SCENARIO="$(basename "$block")" NB_SCENARIO_PART=$k NB_SCENARIO_PARTS=4 \
        bash "$HERE/matrix.sh" "$SECS" "$block-$k.txt" &
      sleep 15   # as runner.py: set ids differ, benches do not start at the same second
    done
    wait
  done
done
python3 "$HERE/suite.py" status --suite "$SUITE"
