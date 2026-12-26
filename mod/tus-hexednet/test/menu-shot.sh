#!/usr/bin/env bash
# A picture of TAM's F7 > NetCodeSettings page with our entries: test/shots/menu/*.png, and its controls in the output.
# Also checks that the moved "Enable Netcode" switch still changes TAM's setting.
# Usage: UT2004_HOME=/path/to/UT2004 ./test/menu-shot.sh /path/to/TAMv45_Alpha.u
# Needs Docker with the image ut2004-client-shots (tools/client-shots). Runs without network.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u}")
cd "$(dirname "$0")/.."
here=$PWD
core=${TRUNET_PACKAGE:-TRUnet}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps Help KarmaData; do
    [[ ! -e $ut/$dir ]] || ln -s "$(realpath "$ut/$dir")" "$work/$dir"
done
mkdir -p "$work/MenuProbe/Classes"
cp test/MenuProbe.uc "$work/MenuProbe/Classes/"
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,$core,TUSNetSelect}.u "$work/System/"
python3 -I ../../tools/netbench/setup-client.py "$work/System" 60 25000
cd "$work/System"
sed -i '/^ServerActors=/d; /^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha
/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=MenuProbe' UT2004.ini
printf '\n[TAMv45_Alpha.ReTAM]\nEnableNewNet=True\nEnemyBoost=1.0\nbPlayersMustBeReady=False\n' >>UT2004.ini
cp "$here/TUSHexedNET.ini" .
rm -f MenuProbe.u
HOME=$work ./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s MenuProbe.u
sed -e 's/^RenderDevice=.*/RenderDevice=OpenGLDrv.OpenGLRenderDevice/' -e 's/^FirstRun=.*/FirstRun=3374/' \
    -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportX=.*/\1ViewportX=1280/' \
    -e 's/^\(Windowed\|Fullscreen\|Menu\)ViewportY=.*/\1ViewportY=960/' \
    -e 's/^StartupFullscreen=.*/StartupFullscreen=False/' BenchClient.ini > RenderClient.ini
cp BenchUser.ini Shot.ini
printf '\n[TUSNetSelect.NetChoice]\nbPreferTru=True\nbPreferHex=False\n' >> Shot.ini
shots=$here/test/shots/menu
mkdir -p "$shots"; rm -f "$shots"/*
cat > shot-session.sh <<'EOS'
export DISPLAY=:1 SDL_VIDEO_FORCE_EGL=1 HOME=/tmp
Xvfb :1 -screen 0 1280x960x24 -nolisten tcp >/dev/null 2>&1 &
cd "$1"
timeout 80 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,MenuProbe.MenuProbe?MinPlayers=0?MaxPlayers=8' \
    -nohomedir multihome=127.0.0.1 port=28582 log=menuserver.log > menu.out 2>&1 &
sleep 4
timeout 70 ./ut2004-bin '127.0.0.1:28582?Name=Shot' ini=RenderClient.ini userini=Shot.ini -nohomedir -forcelogflush log=Shot.log > Shot.out 2>&1 &
for i in $(seq 60); do
    sleep 1
    grep -aq MENUCONTROL Shot.log 2>/dev/null && break
done
sleep 2
import -window root "$2/menu.png"
pkill -INT ut2004-bin   # a clean exit writes the rest of the log
wait %3
EOS
docker run --rm --network none --user "$(id -u):$(id -g)" --cpus 3 --entrypoint bash \
    -v "$work:$work" -v "$ut:$ut:ro" -v "$shots:$shots" ut2004-client-shots "$work/System/shot-session.sh" "$work/System" "$shots" \
    2>&1 || true
grep -a 'MENUCONTROL\|MENUSWITCH' Shot.log
grep -aq 'MENUSWITCH .*Menu_TabNetcode True True' Shot.log
grep -aq 'MENUSWITCH .*Menu_TabNetcode False False' Shot.log
if grep -aiE "Critical:|ScriptWarning: .*TUSNetSelect" menuserver.log Shot.log | sort | uniq -c | head | grep .; then
    echo "Warnings above. Logs kept in $work/System"; exit 1
fi
echo "Shot: $shots/menu.png"
rm -rf "$work"
