#!/usr/bin/env bash
# Explicit launch only. Never write these trials to the publisher's results tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
plan=$(realpath "${1:?plan directory}")
batch=${2:?pilot, core, weapons, fleet or network}
[[ "$batch" =~ ^(pilot|core|weapons|fleet|network)$ ]]
unset PB PU UTDIR RUN_DIR NB_SCENARIO
export OUT="$plan/results-$batch" NB_NO_FEED=1 FPS=120 NETSPEED=25000
python3 -I - "$plan" "$batch" "$here" <<'PY'
import hashlib, json, sys
from pathlib import Path
root, batch, here = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
if root.is_relative_to(Path.home() / "netbench-results") or root.is_relative_to(here):
    sys.exit("unsafe staging location")
files = json.loads((root / "manifest.json").read_text())
for i in range(1, 5):
    f = root / f"{batch}-{i}.txt"
    if f.name in files and hashlib.sha256(f.read_bytes()).hexdigest() != files[f.name]["sha256"]:
        sys.exit(f"changed plan {f}")
    if f.exists() != (f.name in files):
        sys.exit(f"unexpected part {f}")
if not (root / f"{batch}-1.txt").exists():
    sys.exit("no pending rows")
PY
exec 9>"$HOME/.netbench-staged.lock"
flock -n 9 || exit 1
if systemctl --user is-active --quiet ut-netbench-runner || pgrep -f 'bash [^ ]*/(matrix|run)\.sh ' >/dev/null; then
  echo "Bench busy or queue runner still active" >&2
  exit 1
fi
mkdir "$OUT"
pids=()
for i in 1 2 3 4; do
  file="$plan/$batch-$i.txt"
  [[ -f "$file" ]] || continue
  if ((i > 1)); then sleep 15; fi
  BENCH_INSTANCE="$i" bash "$here/matrix.sh" 240 "$file" >"$OUT/part-$i.log" 2>&1 &
  pids+=("$!")
done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
python3 -I "$here/check-staged.py" "$plan" "$batch"
exit "$rc"
