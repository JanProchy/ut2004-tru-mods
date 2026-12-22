#!/usr/bin/env bash
# Start a host game type on the TRUnet core with two headless clients and check that the
# weapons, the shot verdicts, the host's statistics and the console command work.
# Usage: UT2004_HOME=/path/to/UT2004 ./host.sh <System dir with the built packages> <game URL> <core> <host package>...
# The game URL ends with its mutator list, if it has one.
#   ./host.sh /srv/ut-build-mod/System 'DM-Rankin?game=XGame.xDeathMatch?mutator=TRUUTComp_t91.MutUTComp' TRUnet TRUUTComp_t91
# COMBO_COST=N expects a Shock Combo to cost N cores (the host's setting), default stock 3.
# Needs a working client key and tools/netbench/setup-client.py. Run it without network:
#   unshare -Urn bash -c 'ip link set lo up; ./host.sh ...'
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
built=$(realpath "${1:?}"); url=${2:?}; core=${3:?}; shift 3
here=$(cd "$(dirname "$0")" && pwd)
port=${PORT:-28571}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
mkdir -p "$work/HostProbe/Classes"
cp "$here/HostProbe.uc" "$work/HostProbe/Classes/"
packages=("$core" "$@")
for p in "${packages[@]}"; do cp "$built/$p.u" "$work/System/"; done
cp "$built"/TRUCompImport*.u "$work/System/" 2>/dev/null || true
python3 -I "$here/../../../tools/netbench/setup-client.py" "$work/System" 120 25000
cd "$work/System"
export HOME=$work SDL_VIDEODRIVER=dummy
[[ $core == TRUnet ]] || sed -i -E "s/\\bTRUnet\\./$core./g" ../HostProbe/Classes/HostProbe.uc
lines=
# SERVER_PACKAGES=0: the host must put itself and the core in the package map
listed=("${packages[@]}"); [[ ${SERVER_PACKAGES:-1} == 1 ]] || listed=()
for p in "${listed[@]}" HostProbe; do lines+="ServerPackages=$p\\n"; done
sed -i "/^ServerActors=/d; /^ServerPackages=AssaultBP/a${lines%\\n}
/^EditPackages=AssaultBP/aEditPackages=$core\\nEditPackages=HostProbe" UT2004.ini
# HOST_INI: more server settings, e.g. '[TRUTAM_t1.TeamArenaMaster]\nShockComboCost=2'
[[ -z ${HOST_INI:-} ]] || printf '\n%b\n' "$HOST_INI" >> UT2004.ini
./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s HostProbe.u
if [[ $url == *mutator=* ]]; then url+=,HostProbe.HostProbe; else url+='?mutator=HostProbe.HostProbe'; fi
timeout 46 ./ucc-bin server "$url?MinPlayers=0?MaxPlayers=8" -nohomedir multihome=127.0.0.1 port="$port" log=server.log > server.out 2>&1 &
server=$!
sleep 3
for name in One Two; do
    cp BenchUser.ini "$name.ini"
    ini=BenchClient.ini; driver=dummy; wrap=()
    if [[ ${SHOT:-0} == 1 && $name == One ]]; then
        # Real rendering in a headless sway, for a picture of the TRUnet window in ../ScreenShots.
        sed -e 's/^RenderDevice=.*/RenderDevice=OpenGLDrv.OpenGLRenderDevice/' -e 's/^FirstRun=.*/FirstRun=3374/' -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportX=.*/\1ViewportX=1280/' \
            -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportY=.*/\1ViewportY=960/' BenchClient.ini > RenderClient.ini
        ini=RenderClient.ini; driver=wayland
        mkdir -m 700 "$work/run"; printf 'output HEADLESS-1 resolution 1280x960\n' > "$work/sway.conf"
        XDG_RUNTIME_DIR=$work/run WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 timeout 44 sway -c "$work/sway.conf" > sway.out 2>&1 &
        sleep 2
        # The game asks its start questions through zenity: log them and take the default.
        mkdir "$work/bin"; printf '#!/bin/sh\necho "$@" >> "%s/System/zenity.log"\nexit 0\n' "$work" > "$work/bin/zenity"; chmod +x "$work/bin/zenity"
        wrap=(env XDG_RUNTIME_DIR="$work/run" WAYLAND_DISPLAY=wayland-1 PATH="$work/bin:$PATH")
        # The game's own "shot" gives a black picture here: take the compositor's output every two seconds.
        mkdir -p ../ScreenShots
        (for i in $(seq -w 1 18); do sleep 2; XDG_RUNTIME_DIR=$work/run WAYLAND_DISPLAY=wayland-1 grim "../ScreenShots/view-$i.png" 2>/dev/null || true; done) &
    fi
    SDL_VIDEODRIVER=$driver timeout 38 "${wrap[@]}" ./ut2004-bin "127.0.0.1:$port?Name=$name" ini=$ini userini="$name.ini" -nohomedir log="$name.log" > "$name.out" 2>&1 &
    sleep 1
done
wait "$server" || test $? = 124
wait
grep -am2 'PROBE loadout' server.out | cut -c1-400
grep -aq "PROBE loadout .*$core.NewNet_SniperRifle" server.out
grep -ac 'TRUNET shot .* new=1' server.out
# COMBO_COST=N: the host set every shock core to N cores per combo (default stock, 3)
grep -aq "PROBE combo cost ${COMBO_COST:-3} ${COMBO_COST:-3} ${COMBO_COST:-3}$" server.out \
    || { grep -am1 'PROBE combo cost' server.out; exit 1; }
grep -a 'PROBE stats' server.out | tail -2 | cut -c1-200
# Arcing projectiles moved ahead for lag stay on the arc of a stock launch (2 uu, 2 uu/s)
grep -a 'PROBE arc' server.out | grep -av blocked | awk '{ n++; seen[$3]++; if ($6 > 2 || $8 > 2) { print; bad = 1 } } END { print "arcs checked: " n + 0; split("ar-alt flak-alt bio bio-charged link", w); for (i in w) if (seen[w[i]] < 3) { print w[i] ": too few launches"; bad = 1 } exit bad }'
for name in One Two; do
    grep -am1 -E "PROBE command TRUnet [0-9.]+ .*Your weapons use TRUnet.*Shots: [1-9]" "$name.log" | cut -c1-330
done
if grep -aiE "Critical:|ScriptWarning: .*Function ($(IFS='|'; echo "${packages[*]}")|HostProbe)\\." server.log One.log Two.log | grep -avE 'StaticSaveConfig|No maps configured' | cut -c1-300 | sort | uniq -c | sort -rn | head -20 | grep .; then
    exit 1
fi
if [[ ${SHOT:-0} == 1 ]]; then mkdir -p "$here/shots"; rm -f "$here"/shots/*; cp ../ScreenShots/view-* "$here/shots/"; ls "$here/shots"; fi
echo 'PASS. Removing temporary install.'
rm -rf "$work"
