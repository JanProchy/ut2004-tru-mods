#!/usr/bin/env bash
# Runs a set of benchmark scenarios one after another (run.sh), prints the summary of each and keeps the
# status feed for ut-admin up to date (status.py: <OUT>/sets/<set id>/status.json, copied to netcup).
# Env: NB_MAP (the suite's map, default DM-Rankin)
# Usage: [BENCH_INSTANCE=2] bash matrix.sh <seconds per run> [scenario file]
# Scenario file: one run per line: <label> <newnet|stock> <aim> "<netem options or empty>" [seed] [UTComp package] [shooter move seed] [target: bot | none | "<netem>"] [server tick, default 90] [weapon, default lg]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SECS="${1:-300}"; FILE="${2:-$HERE/scenarios.txt}"
OUTDIR="${OUT:-$HOME/netbench-results}"
SET="$OUTDIR/sets/$(date -u +%Y%m%d-%H%M%S)"
[[ "${BENCH_INSTANCE:-1}" != 1 ]] && SET="$SET-i$BENCH_INSTANCE"   # parallel benches: one set per instance
# Never run an untracked registered row after a manifest or spool failure.
status() {
  python3 -I "$HERE/status.py" "$@" || { [[ -z ${NB_MANIFEST:-} ]] || exit 1; }
}
status init "$SET" "$FILE" "$SECS"
trap 'status finish "$SET" aborted; exit 130' INT TERM
i=0
drained=0
while IFS= read -r line; do
  [[ -z "$line" || "$line" == \#* ]] && continue
  if [[ -n ${NB_MANIFEST:-} ]]; then
    python3 -I "$HERE/job_client.py" "$i"
    case $? in
      0) ;;
      10) drained=1; break ;;  # Draining: leave unstarted rows pending, not skipped.
      *) exit 1 ;;
    esac
  fi
  eval "set -- $line"
  echo "=== $1"
  RUN="$OUTDIR/$(date +%Y%m%d-%H%M%S)-$1"
  status run "$SET" "$i" running "$RUN"
  TGT="${8:-bot}"; [[ "$TGT" == bot ]] && TGT=""
  RUN_DIR="$RUN" PU="${6:-${PU:-TRUUTComp_t23}}" MOVE="${7:-}" TARGET="$TGT" WEAPON="${10:-}" NETEM_IN="${11:-}" TARGET_IN="${12:-}" \
    bash "$HERE/run.sh" "$1" "$2" "$3" "$SECS" "${4:-}" "${5:-1}" "${9:-90}" "${NB_MAP:-DM-Rankin}" </dev/null 2>&1 \
    | timeout $((SECS + 900)) sed -n '/^label=/,$p'   # a leftover child of run.sh could keep the pipe open (26. 10.: two parts hung 1-2 h)
  if [[ -s "$RUN/result.json" ]]; then st=done; else st=failed; fi
  status run "$SET" "$i" "$st" "$RUN"
  if [[ ${NB_TIMING:-0} == 1 && $st != done ]]; then
    status finish "$SET" aborted
    exit 1
  fi
  i=$((i + 1))
done < "$FILE"
if (( drained )); then
  status drain "$SET"
else
  if [[ -n ${NB_MANIFEST:-} && $i -gt 0 ]]; then
    python3 -I "$HERE/job_client.py" "$((i - 1))" flush || exit 1
  fi
  status finish "$SET" done
fi
# ut-admin reads the feed every 20 s and the next set on this instance overwrites it: keep the final state up long
# enough to be stored (1. 12.: two sets stayed "running" in ut-admin without their last run)
[[ -z "${NB_NO_FEED:-}" ]] && sleep 60
exit 0
