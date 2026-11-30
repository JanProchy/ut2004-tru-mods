#!/usr/bin/env bash
# Captures screenshots of a build: bash shoot.sh <TRUTAM_tN> <out>   (package must be in ~/ut2004-client/System)
HERE="$(cd "$(dirname "$0")" && pwd)"
rm -f "$2"/*.png
timeout 500 bash "$HERE/run.sh" ~/ut2004-client "$2" "$HERE/steps-skin.txt" "DM-Rankin-FE?game=$1.TeamArenaMaster?NumBots=9?Name=Player" >/dev/null 2>&1
ls "$2"; grep -aiE "critical|^Error" "$2/client.log" | head -5
