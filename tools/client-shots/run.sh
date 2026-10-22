#!/usr/bin/env bash
# Spustí klienta UT2004 v kontejneru a provede kroky (viz session.sh), screenshoty do <out>.
# Použití: bash run.sh <hra ~/ut2004-client> <out> <kroky> [URL] [W H]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
UT="$1"; OUT="$2"; STEPS="$3"
URL="${4:-DM-Rankin-FE?game=WS3SPN_V30.TeamArenaMaster?NumBots=9?Name=Morte}"
W="${5:-1600}"; H="${6:-900}"
mkdir -p "$OUT"
python3 -I "$HERE/setup-client.py" "$UT/System" "$W" "$H"
docker run --rm -v "$UT":/ut -v "$OUT":/out -v "$HERE":/scripts:ro -v "$(realpath "$STEPS")":/steps:ro \
  --shm-size=1g ut2004-client-shots bash /scripts/session.sh "$W" "$H" "$URL" /steps
