#!/usr/bin/env bash
# Běží uvnitř kontejneru ut2004-client-shots. Spustí Xvfb a klienta, pak provede kroky ze souboru.
# Kroky (řádek = krok):  wait <s> | key <xdotool klávesa> | click <tlačítko> | clickat <x> <y> | cmd <konzolový příkaz> | shot <název> | log
# Použití: session.sh <W> <H> <URL> <soubor s kroky>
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
    shot) import -window root "/out/$arg.png" ;;
    log) cp client.log /out/client.log 2>/dev/null ;;
  esac
  kill -0 $PID 2>/dev/null || { echo "klient skončil"; break; }
done < "$STEPS"
cp client.log /out/client.log 2>/dev/null
kill $PID 2>/dev/null; sleep 1; kill -9 $PID 2>/dev/null
