#!/usr/bin/env bash
# TUS career looks with TRUnet: a local TAM server, the player "Look" with every career counter above TAM's
# thresholds, and the spectator "Cam" following him. One of them is rendered in a headless sway; the
# pictures go to test/shots/<run>/. Both clients log what they draw (LOOKC), the server the attachments (LOOKS).
# Usage: UT2004_HOME=/path/to/UT2004 ./test/look.sh /path/to/TAMv45_Alpha.u
#   NETCODE=tru|tus  netcode "Look" chooses (default tru)   VIEW=look|cam  who is rendered (default look)
# Needs sway, grim and tools/netbench/setup-client.py. Run without network:
#   unshare -Urn bash -c 'ip link set lo up; ./test/look.sh ...'
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u}")
cd "$(dirname "$0")/.."
here=$PWD
core=${TRUNET_PACKAGE:-TRUnet}
netcode=${NETCODE:-tru}; view=${VIEW:-look}
port=${PORT:-28581}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
mkdir -p "$work/LookProbe/Classes"
cp test/LookProbe.uc "$work/LookProbe/Classes/"
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,$core,TUSNetSelect}.u "$work/System/"
python3 -I ../../tools/netbench/setup-client.py "$work/System" 60 25000
cd "$work/System"
export HOME=$work SDL_VIDEODRIVER=dummy
sed -i '/^ServerActors=/d; /^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha
/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=LookProbe' UT2004.ini
printf '\n[TAMv45_Alpha.ReTAM]\nEnableNewNet=True\nEnemyBoost=1.0\nbPlayersMustBeReady=False\n' >>UT2004.ini
cp "$here/TUSHexedNET.ini" .
./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s LookProbe.u
timeout 75 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,LookProbe.LookProbe?MinPlayers=2?MaxPlayers=8' \
    -nohomedir multihome=127.0.0.1 port="$port" log=lookserver.log > look.out 2>&1 &
server=$!
sleep 3
sed -e 's/^RenderDevice=.*/RenderDevice=OpenGLDrv.OpenGLRenderDevice/' -e 's/^FirstRun=.*/FirstRun=3374/' \
    -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportX=.*/\1ViewportX=1280/' \
    -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportY=.*/\1ViewportY=960/' BenchClient.ini > RenderClient.ini
mkdir -m 700 "$work/run"; printf 'output HEADLESS-1 resolution 1280x960\n' > "$work/sway.conf"
XDG_RUNTIME_DIR=$work/run WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 timeout 72 sway -c "$work/sway.conf" > sway.out 2>&1 &
sleep 2
mkdir "$work/bin"; printf '#!/bin/sh\nexit 0\n' > "$work/bin/zenity"; chmod +x "$work/bin/zenity"
mkdir -p ../ScreenShots
for name in Look Cam; do
    cp BenchUser.ini "$name.ini"
    url="127.0.0.1:$port?Name=$name"
    if [[ $name == Look ]]; then
        printf '\n[TUSNetSelect.NetChoice]\nbPreferTru=%s\nbPreferHex=False\n' "$([[ $netcode == tru ]] && echo True || echo False)" >> "$name.ini"
    else
        url+='?SpectatorOnly=1'
    fi
    ini=BenchClient.ini; driver=dummy; wrap=()
    if [[ ${view,,} == "${name,,}" ]]; then
        ini=RenderClient.ini; driver=wayland
        wrap=(env XDG_RUNTIME_DIR="$work/run" WAYLAND_DISPLAY=wayland-1 PATH="$work/bin:$PATH")
        (for i in $(seq -w 1 32); do sleep 2; XDG_RUNTIME_DIR=$work/run WAYLAND_DISPLAY=wayland-1 grim "../ScreenShots/view-$i.png" 2>/dev/null || true; done) &
    fi
    SDL_VIDEODRIVER=$driver timeout 68 "${wrap[@]}" ./ut2004-bin "$url" ini=$ini userini="$name.ini" -nohomedir log="$name.log" > "$name.out" 2>&1 &
    sleep 1
done
wait "$server" || test $? = 124
wait
shots=$here/test/shots/$netcode-$view
mkdir -p "$shots"; rm -f "$shots"/*; cp ../ScreenShots/view-* "$shots/" 2>/dev/null || true
grep -a 'LOOKS' look.out | sed -E 's/(DM-Rankin\.[A-Za-z_]+)[0-9]+/\1/g' | sort | uniq -c | sort -rn | head -20
for name in Look Cam; do
    echo "== $name"
    grep -a 'LOOKC' "$name.log" | sed -E 's/(DM-Rankin\.[A-Za-z_]+)[0-9]+/\1/g' | sort | uniq -c | sort -rn | head -30
done
if grep -aiE "Critical:|ScriptWarning: .*Function (TUSNetSelect|TUSHexedNET|$core|LookProbe)\." lookserver.log Look.log Cam.log | sort | uniq -c | head; then
    echo "Warnings above. Logs kept in $work/System"; exit 1
fi
echo "Shots in $shots. Logs kept in $work/System"
