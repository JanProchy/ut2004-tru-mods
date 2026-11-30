#!/usr/bin/env bash
# Runs inside the ut2004-client-shots container. Starts Xvfb and the UT2004 client, then executes steps.
# Steps (one per line):  wait <s> | key <xdotool key> | click <button> | clickat <x> <y> | cmd <console cmd> | con <cmd> | shot <name> | log
# cmd types into quick console (Tab); con uses full console (`), which works even when a menu is open.
# Usage: session.sh <W> <H> <URL> <steps-file>
set -uo pipefail
W="$1"; H="$2"; URL="$3"; STEPS="$4"
export DISPLAY=:1
Xvfb :1 -screen 0 "${W}x${H}x24" -nolisten tcp >/dev/null 2>&1 &
sleep 1
cd /ut/System
./ut2004-bin "$URL" ini=Client.ini userini=ClientUser.ini -nohomedir log=client.log >/out/client-stdout.log 2>&1 &
PID=$!
while read -r op arg; do
  [[ -z "$op" || "$op" == \#* ]] && continue
  case "$op" in
    wait) sleep "$arg" ;;
    key) xdotool key --delay 80 $arg ;;
    click) xdotool click $arg ;;
    clickat) xdotool mousemove $arg; sleep 0.6; xdotool mousemove_relative 1 1; sleep 0.4; xdotool click 1 ;;
    cmd) xdotool key --delay 60 Tab; sleep 0.5; xdotool type --delay 40 "$arg"; xdotool key Return; sleep 0.3 ;;
    con) xdotool key --delay 60 grave; sleep 2.5; xdotool type --delay 120 "$arg"; sleep 0.5; xdotool key Return; sleep 1.5; xdotool key --delay 60 grave; sleep 1.5 ;;
    shot) import -window root "/out/$arg.png" ;;
    log) cp client.log /out/client.log 2>/dev/null ;;
  esac
  kill -0 $PID 2>/dev/null || { echo "client exited"; break; }
done < "$STEPS"
cp client.log /out/client.log 2>/dev/null
kill $PID 2>/dev/null; sleep 1; kill -9 $PID 2>/dev/null
