#!/usr/bin/env bash
#
# Bench instance for TRUNetBench: its own copy in /opt/ut2004-bench (instance 1, port 7807/udp; see BENCH_INSTANCE), not on master servers,
# no WebAdmin/AdminLink/welcome. Runs DeathMatch with the TRUNetBench mutator, with or without UTComp NewNet.
# Does not touch the live server or the test instance.
#
# On the server as root:
#   bash server-bench.sh start <newnet|stock> <UTComp package | Package.MutatorClass> <NetBench package> [tick] [map] [URL options]
#     e.g. bash server-bench.sh start newnet TRUUTComp_t13 TRUNetBench_t1 90 DM-Rankin "NBAim=head?NBSeed=3"
#   bash server-bench.sh start game <Package.GameClass[__variant]> <NetBench package> [tick] [map] [URL options]
#     a netcode built into its own game type (TUS: TAMv45_Alpha.ReTAM): that game instead of DeathMatch, no netcode
#     mutator, netcodes/<Package>.server.ini added to the server ini, netcodes/<Package>.system/* copied to System;
#     the variant file holds the client's settings (run.sh), see netcodes/README.md
#   bash server-bench.sh stop
# Packages are taken from /srv/ut-build-*/System (newest), official ones from /opt/ut2004/System. Log: /opt/ut2004-bench/System/bench.log
set -euo pipefail
# several benches can run at once: BENCH_INSTANCE=1,2,3 -> /opt/ut2004-bench, -bench2, -bench3, ports 7807/7817/7827
I="${BENCH_INSTANCE:-1}"
[[ "$I" =~ ^[1-9]$ ]] || { echo "BENCH_INSTANCE 1-9" >&2; exit 1; }
SUF=""; [[ "$I" != 1 ]] && SUF="$I"
T=/opt/ut2004-bench$SUF
L=/opt/ut2004
PORT=$((7797 + 10 * I))
UNIT=ut2004-bench$SUF
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }

if [[ "${1:-}" == stop ]]; then
  systemctl stop "$UNIT" 2>/dev/null || true
  exit 0
fi
[[ "${1:-}" == start ]] || { sed -n '2,13p' "$0"; exit 1; }
MODE="$2"; PU="$3"; PB="$4"; TICK="${5:-90}"; MAP="${6:-DM-Rankin}"; EXTRA="${7:-}"
# "Package.Class" = another netcode mutator (e.g. a third-party NewNet), otherwise a UTComp package (<pkg>.MutUTComp).
# "Package.Class__<variant>" = that mutator with netcodes/Package__<variant>.ini as the package's own config file.
VARIANT=""; [[ "$PU" == *__* ]] && { VARIANT="${PU##*__}"; PU="${PU%__*}"; }
PKG="${PU%%.*}"; NETMUT="$PU.MutUTComp"; [[ "$PU" == *.* ]] && NETMUT="$PU"
[[ "$MODE" == newnet || "$MODE" == stock || "$MODE" == game ]] || { echo "mode: newnet | stock | game" >&2; exit 1; }
[[ "$MODE" != game || "$PU" =~ ^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$ ]] || { echo "mode game needs Package.GameClass" >&2; exit 1; }
NDIR="$(cd "$(dirname "$0")" && pwd)/netcodes"
[[ "$PU$PB$TICK$MAP$VARIANT" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "Invalid argument." >&2; exit 1; }
VINI=""
if [[ -n "$VARIANT" ]]; then
  VINI="$(cd "$(dirname "$0")" && pwd)/netcodes/${PKG}__${VARIANT}.ini"
  [[ -f "$VINI" ]] || { echo "No config for variant: $VINI" >&2; exit 1; }
fi
# netcodes/<Package>.with: mutators the netcode runs next to (Package.Class, one per line), e.g. the UTComp it is built on;
# their packages are installed and loaded before it. A bare "Package" line is a package they need, without a mutator.
# A variant can have its own list: netcodes/<Package>__<variant>.with
WITH=(); WPKGS=()
WF="$NDIR/$PKG.with"
if [[ -n "$VARIANT" && -f "$NDIR/${PKG}__$VARIANT.with" ]]; then WF="$NDIR/${PKG}__$VARIANT.with"; fi
# A mutator of a stock package (UnrealGame.MutGameSpeed) runs from the install: no package to copy, list or pin.
STOCK_PKGS=" UnrealGame XGame "
if [[ -f "$WF" ]]; then
  while read -r m; do
    if [[ "$m" =~ ^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$ && "$STOCK_PKGS" == *" ${m%%.*} "* ]]; then WITH+=("$m")
    elif [[ "$m" =~ ^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$ ]]; then WITH+=("$m"); WPKGS+=("${m%%.*}")
    elif [[ "$m" =~ ^[A-Za-z0-9_]+$ && "$STOCK_PKGS" != *" $m "* ]]; then WPKGS+=("$m"); fi
  done < "$WF"
fi

systemctl stop "$UNIT" 2>/dev/null || true
systemctl reset-failed "$UNIT" 2>/dev/null || true
if [[ ! -d $T/System ]]; then
  install -d -o ut2004 -g ut2004 "$T"
  cp -a "$L/System" "$T/System"
  for d in Animations Maps Music Sounds StaticMeshes Textures KarmaData Speech Web Help ForceFeedback; do
    [[ -e $L/$d ]] && ln -s "$L/$d" "$T/$d"
  done
  if [[ "$I" != 1 && -d /opt/ut2004-bench/extra-ini ]]; then   # bench-only packages placed by hand in instance 1
    cp -a /opt/ut2004-bench/extra-ini "$T/"
    for f in /opt/ut2004-bench/extra-ini/*.ini; do
      p=$(basename "$f" .ini); [[ -f /opt/ut2004-bench/System/$p.u ]] && install -o ut2004 -g ut2004 -m 644 /opt/ut2004-bench/System/$p.u "$T/System/" || true
    done
  fi
fi
rm -f "$T/System/"*.log

# A variant's own builds of packages whose names other builds share (TUS bundles: TUSNetSelect, TUSHexedNET):
# /srv/ut-netbench-<variant>/System, outside the newest-build lookup, wins for that variant only.
# When the variant has that directory (or its .with names it), every companion except the bench's own probe must come
# from there: a missing file must stop the run, not measure another build under the variant's name. SHA256SUMS in
# the directory (the release hashes) is checked.
PIN=""; [[ -n "$VARIANT" ]] && PIN="/srv/ut-netbench-$VARIANT/System"
if [[ -n "$PIN" ]] && { [[ -d "$PIN" ]] || grep -qs "$PIN" "${WF:-/dev/null}"; }; then
  for p in "${WPKGS[@]}"; do
    [[ $p == TRUNetBench* || -f "$PIN/$p.u" ]] || { echo "Package $p of variant $VARIANT missing in $PIN" >&2; exit 1; }
  done
  # a .with that names the directory requires its SHA256SUMS (a pinned game package is listed there as a companion)
  if grep -qs "$PIN" "${WF:-/dev/null}" && [[ ! -f "$PIN/SHA256SUMS" ]]; then echo "$PIN has no SHA256SUMS" >&2; exit 1; fi
  [[ ! -f "$PIN/SHA256SUMS" ]] || (cd "$PIN" && sha256sum --quiet -c SHA256SUMS) || { echo "$PIN does not match its SHA256SUMS" >&2; exit 1; }
else
  PIN=""
fi
for p in "${WPKGS[@]}" "$PKG" "$PB"; do
  src=""
  [[ -n "$PIN" && -f "$PIN/$p.u" ]] && src="$PIN/$p.u"
  [[ -n "$src" ]] || src=$(ls -1t /srv/ut-build-*/System/"$p".u 2>/dev/null | head -1 || true)
  [[ -n "$src" ]] || src=$(ls "$L/System/$p.u" 2>/dev/null || true)   # official packages (WSUTComp_V30) from the live install
  [[ -n "$src" ]] || src=$(ls "$T/System/$p.u" 2>/dev/null || true)   # bench-only packages placed by hand (third-party netcode)
  [[ -n "$src" ]] || { echo "Package $p not found in /srv/ut-build-*/System or $L/System" >&2; exit 1; }
  if [[ "$(dirname "$src")" != "$T/System" ]]; then
    install -o ut2004 -g ut2004 -m 644 "$src" "$T/System/" || { echo "Cannot install $src" >&2; exit 1; }
  fi
  for f in "${src%.u}.ucl" "${src%.u}.int"; do
    [[ -f "$f" && "$(dirname "$f")" != "$T/System" ]] && install -o ut2004 -g ut2004 -m 644 "$f" "$T/System/" || true
  done
  # a game-type netcode is someone else's server package: never offered on our public redirect
  [[ ${NB_TIMING:-0} != 1 && $MODE != game && -f "$src.uz2" ]] && install -m 644 "$src.uz2" /var/www/ut2004-redirect/
done
# the build of each companion package in the run's record (server-start.txt): one core file in every host
for p in "${WPKGS[@]}"; do sha256sum "$T/System/$p.u"; done

NET=True; [[ $MODE == stock ]] && NET=False
[[ "${UTC_EXTRA:-}" =~ ^[A-Za-z0-9_.=,]*$ ]] || { echo "UTC_EXTRA: Key=Value,Key=Value" >&2; exit 1; }
# A variant ini with a [<package>.MutUTComp] section: our fork's MutUTComp reads the server ini, so those settings
# go into BenchServer.ini next to the ones below (TRUUTComp_v20.MutUTComp__trust).
VUTC=""
if [[ -n "$VINI" && $MODE == newnet ]] && grep -q "^\[$PKG\.MutUTComp\]" "$VINI"; then
  VUTC=$(sed -n "/^\[$PKG\.MutUTComp\]/,/^\[/p" "$VINI" | grep -E '^[A-Za-z0-9_]+=[A-Za-z0-9_.]+$' | paste -sd, -)
  echo "variant settings: $VUTC"
fi
python3 -I - "$L/System/TAMServer.ini" "$T/System/BenchServer.ini" "$PORT" "$TICK" "$PKG" "$PB" "$NET" "$PU" "$T/extra-ini/$PKG.ini" "$(IFS=,; echo "${WPKGS[*]}")" "${UTC_EXTRA:-}${UTC_EXTRA:+${VUTC:+,}}$VUTC" <<'PY'
import sys
src, dst, port, tick, pu, pb, net, netmut, extra, withp, utcextra = sys.argv[1:]
import os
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
        out += [f"ServerPackages={w}" for w in withp.split(",") if w] + [f"ServerPackages={pu}", f"ServerPackages={pb}"]
if "." not in netmut or netmut == f"{pu}.MutUTComp":   # our fork, also as <pkg>.MutUTComp__<variant>
    out += ["", f"[{pu}.MutUTComp]", f"bEnableEnhancedNetCode={net}", "bEnableEnhancedNetCodeVoting=False"]
    out += [kv for kv in utcextra.split(",") if kv]   # extra MutUTComp settings (UTC_EXTRA), e.g. warmup
if os.path.exists(extra):   # settings for a bench-only netcode package: /opt/ut2004-bench/extra-ini/<package>.ini
    out += [""] + open(extra, encoding="latin-1").read().split("\n")
open(dst, "w", encoding="latin-1").write("\n".join(out))
PY
chown ut2004:ut2004 "$T/System/BenchServer.ini"
# the package's own config file: the variant's; one an earlier variant installed is removed (marker line)
grep -qs "^; netbench variant" "$T/System/$PKG.ini" && rm -f "$T/System/$PKG.ini"
[[ -n "$VINI" && $MODE != game ]] && install -o ut2004 -g ut2004 -m 644 "$VINI" "$T/System/$PKG.ini"
if [[ $MODE == game ]]; then
  # the game type's server settings, and config files it reads from System (TUS: NewNetSettings.ini)
  if [[ -f "$NDIR/$PKG.server.ini" ]]; then
    printf '\n' >> "$T/System/BenchServer.ini"; cat "$NDIR/$PKG.server.ini" >> "$T/System/BenchServer.ini"
  fi
  # a variant's own server settings (TAMv45_Alpha__tru17nur.server.ini): each key replaces the same key in its section
  if [[ -n "$VARIANT" && -f "$NDIR/${PKG}__$VARIANT.server.ini" ]]; then
    python3 -I - "$T/System/BenchServer.ini" "$NDIR/${PKG}__$VARIANT.server.ini" <<'PY2'
import sys
dst, var = sys.argv[1:]
# UE2 matches section and key names regardless of case
def parse(text):
    sec, pairs = None, []
    for l in text.split("\n"):
        s = l.strip()
        if s.startswith("["):
            sec = s
        elif sec and "=" in s and not s.startswith(";"):
            pairs.append((sec, s.split("=", 1)[0].strip().lower(), s))
    return pairs
want = parse(open(var, encoding="latin-1").read())
if not want:
    raise SystemExit(f"no settings in {var}")
lines = open(dst, encoding="latin-1").read().split("\n")
keys = {(sec.lower(), k) for sec, k, _ in want}
out, sec = [], None
for l in lines:
    s = l.strip()
    if s.startswith("["):
        sec = s.lower()
    elif (sec, s.split("=", 1)[0].strip().lower()) in keys:
        continue
    out.append(l)
for sec, k, line in want:
    at = next((i for i, l in enumerate(out) if l.strip().lower() == sec.lower()), None)
    if at is None:
        out += ["", sec, line]
    else:
        out.insert(at + 1, line)
open(dst, "w", encoding="latin-1").write("\n".join(out))
print("variant server settings:", ", ".join(f"{sec}{line}" for sec, _, line in want))
PY2
  fi
  if [[ -d "$NDIR/$PKG.system" ]]; then
    for f in "$NDIR/$PKG.system"/*; do
      [[ "$(basename "$f")" =~ ^[A-Za-z0-9_.-]+\.ini$ ]] && install -o ut2004 -g ut2004 -m 644 "$f" "$T/System/" && sha256sum "$T/System/$(basename "$f")"
    done
  fi
fi
if [[ "$PKG" == UTCompv20 && -n "$VINI" ]]; then
  # Capture the installed variant for each individual join.
  grep '^MaxHitscanRewind=' "$T/System/$PKG.ini"
  sha256sum "$T/System/$PKG.ini" "$T/System/$PKG.u"
fi
grep -q "^ServerPackages=$PB" "$T/System/BenchServer.ini" || { echo "ServerPackages not added (no AssaultBP line?)" >&2; exit 1; }

MUTS="$PB.NBMut"; [[ $MODE == newnet ]] && MUTS="$NETMUT,$PB.NBMut"
if [[ ${#WITH[@]} -gt 0 ]]; then MUTS="$(IFS=,; echo "${WITH[*]}"),$MUTS"; fi
GAME=XGame.xDeathMatch; [[ $MODE == game ]] && GAME="$PU"
URL="$MAP?game=$GAME?mutator=$MUTS?TimeLimit=0?GoalScore=0?MinPlayers=0?NumBots=0"
[[ -n "$EXTRA" ]] && URL="$URL?$EXTRA"
if [[ ${NB_TIMING:-0} == 1 ]]; then
  files=("$T/System/ucc-bin" "$T/System/$PKG.u" "$T/System/$PB.u")
  for p in "${WPKGS[@]}"; do files+=("$T/System/$p.u"); done
  [[ -z "$VINI" || $MODE == game ]] || files+=("$T/System/$PKG.ini")
  if [[ $MODE == game && -d "$NDIR/$PKG.system" ]]; then
    for f in "$NDIR/$PKG.system"/*; do files+=("$T/System/${f##*/}"); done
  fi
  bash "$(dirname "$0")/verify-timing.sh" "${files[@]}"
else
  ufw allow $PORT/udp comment "UT2004 bench server $I" >/dev/null
fi
systemd-run --quiet --unit="$UNIT" --collect -p User=ut2004 -p Group=ut2004 -p WorkingDirectory="$T/System" \
  -p NoNewPrivileges=true -p PrivateTmp=true \
  "$T/System/ucc-bin" server "$URL" ini=BenchServer.ini userini=TAMUser.ini -nohomedir log=bench.log
sleep 6
systemctl is-active "$UNIT"
echo "URL: $URL"
grep -aE "NBCFG|NBSPOT|NBERR|Critical|Error" "$T/System/bench.log" | head -20 || true
