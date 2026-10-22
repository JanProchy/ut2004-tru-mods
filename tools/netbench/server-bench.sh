#!/usr/bin/env bash
#
# Bench instance for TRUNetBench: its own copy in /opt/ut2004-bench, port 7807/udp, not on master servers,
# no WebAdmin/AdminLink/welcome. Runs DeathMatch with the TRUNetBench mutator, with or without UTComp NewNet.
# Does not touch the live server or the test instance.
#
# On the server as root:
#   bash server-bench.sh start <newnet|stock> <UTComp package> <NetBench package> [tick] [map] [URL options]
#     e.g. bash server-bench.sh start newnet TRUUTComp_t13 TRUNetBench_t1 90 DM-Rankin "NBAim=head?NBSeed=3"
#   bash server-bench.sh stop
# Packages are taken from /srv/ut-build-*/System (newest), official ones from /opt/ut2004/System. Log: /opt/ut2004-bench/System/bench.log
set -euo pipefail
T=/opt/ut2004-bench
L=/opt/ut2004
PORT=7807
UNIT=ut2004-bench
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }

if [[ "${1:-}" == stop ]]; then
  systemctl stop "$UNIT" 2>/dev/null || true
  exit 0
fi
[[ "${1:-}" == start ]] || { sed -n '2,13p' "$0"; exit 1; }
MODE="$2"; PU="$3"; PB="$4"; TICK="${5:-90}"; MAP="${6:-DM-Rankin}"; EXTRA="${7:-}"
[[ "$MODE" == newnet || "$MODE" == stock ]] || { echo "mode: newnet | stock" >&2; exit 1; }
[[ "$PU$PB$TICK$MAP" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "Invalid argument." >&2; exit 1; }

systemctl stop "$UNIT" 2>/dev/null || true
systemctl reset-failed "$UNIT" 2>/dev/null || true
if [[ ! -d $T/System ]]; then
  install -d -o ut2004 -g ut2004 "$T"
  cp -a "$L/System" "$T/System"
  for d in Animations Maps Music Sounds StaticMeshes Textures KarmaData Speech Web Help ForceFeedback; do
    [[ -e $L/$d ]] && ln -s "$L/$d" "$T/$d"
  done
fi
rm -f "$T/System/"*.log

for p in "$PU" "$PB"; do
  src=$(ls -1t /srv/ut-build-*/System/"$p".u 2>/dev/null | head -1)
  [[ -n "$src" ]] || src=$(ls "$L/System/$p.u" 2>/dev/null)   # official packages (WSUTComp_V30) from the live install
  [[ -n "$src" ]] || { echo "Package $p not found in /srv/ut-build-*/System or $L/System" >&2; exit 1; }
  for f in "$src" "${src%.u}.ucl" "${src%.u}.int"; do
    [[ -f "$f" ]] && install -o ut2004 -g ut2004 -m 644 "$f" "$T/System/"
  done
  [[ -f "$src.uz2" ]] && install -m 644 "$src.uz2" /var/www/ut2004-redirect/
done

NET=True; [[ $MODE == stock ]] && NET=False
python3 -I - "$L/System/TAMServer.ini" "$T/System/BenchServer.ini" "$PORT" "$TICK" "$PU" "$PB" "$NET" <<'PY'
import sys
src, dst, port, tick, pu, pb, net = sys.argv[1:]
lines = open(src, encoding="latin-1").read().split("\n")
out, sec = [], None
for l in lines:
    s = l.strip()
    if s.startswith("["):
        sec = s
    k = s.split("=")[0]
    if sec == "[Engine.GameEngine]" and k == "ServerActors" and not s.startswith(("ServerActors=IpDrv.UdpServerQuery", "ServerActors=IpDrv.UdpServerUplink")):
        continue
    if sec == "[Engine.GameEngine]" and k == "ServerPackages" and s.startswith("ServerPackages=TRUWelcome"):
        continue
    if sec == "[URL]" and k == "Port":
        l = f"Port={port}"
    if sec == "[IpDrv.MasterServerUplink]" and k in ("DoUplink", "SendStats", "UplinkToGamespy"):
        l = k + "=False"
    if sec == "[Engine.GameReplicationInfo]" and k == "ServerName":
        l = "ServerName=Real Unreal BENCH"
    if sec in ("[IpDrv.TcpNetDriver]", "[Engine.DemoRecDriver]") and k == "NetServerMaxTickRate":
        l = f"NetServerMaxTickRate={tick}"
    if sec == f"[{pu}.MutUTComp]":
        continue
    out.append(l)
    if sec == "[Engine.GameEngine]" and s == "ServerPackages=AssaultBP":
        out += [f"ServerPackages={pu}", f"ServerPackages={pb}"]
out += ["", f"[{pu}.MutUTComp]", f"bEnableEnhancedNetCode={net}", "bEnableEnhancedNetCodeVoting=False"]
open(dst, "w", encoding="latin-1").write("\n".join(out))
PY
chown ut2004:ut2004 "$T/System/BenchServer.ini"
grep -q "^ServerPackages=$PB" "$T/System/BenchServer.ini" || { echo "ServerPackages not added (no AssaultBP line?)" >&2; exit 1; }

MUTS="$PB.NBMut"; [[ $MODE == newnet ]] && MUTS="$PU.MutUTComp,$PB.NBMut"
URL="$MAP?game=XGame.xDeathMatch?mutator=$MUTS?TimeLimit=0?GoalScore=0?MinPlayers=0?NumBots=0"
[[ -n "$EXTRA" ]] && URL="$URL?$EXTRA"
ufw allow $PORT/udp comment "UT2004 bench server" >/dev/null
systemd-run --quiet --unit="$UNIT" --collect -p User=ut2004 -p Group=ut2004 -p WorkingDirectory="$T/System" \
  -p NoNewPrivileges=true -p PrivateTmp=true \
  "$T/System/ucc-bin" server "$URL" ini=BenchServer.ini userini=TAMUser.ini -nohomedir log=bench.log
sleep 6
systemctl is-active "$UNIT"
echo "URL: $URL"
grep -aE "NBCFG|NBSPOT|NBERR|Critical|Error" "$T/System/bench.log" | head -20 || true
