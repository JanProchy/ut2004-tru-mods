#!/usr/bin/env bash
# Pictures of our page on TAM's F7 > NetCodeSettings: test/shots/$SHOT_NAME/*.png. Also checks the "Enable Netcode"
# switch, the fallback for a missing choice and the report.
# Usage: UT2004_HOME=/path/to/UT2004 ./test/menu-shot.sh /path/to/TAMv45_Alpha.u
#   NETCODES='TRUnet,Legacy'   what the server offers (default all)
#   PREFER=tru|hex|<name>      the saved choice (default tru; <name>: one that no longer exists)
#   RES=1280x960  SHOT_NAME=menu
#   EXPECT=<text>              must be in the state line of the first picture
# Needs Docker with the image ut2004-client-shots (tools/client-shots). Runs without network.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u}")
cd "$(dirname "$0")/.."
here=$PWD
core=${TRUNET_PACKAGE:-TRUnet}
res=${RES:-1280x960}; name=${SHOT_NAME:-menu}; prefer=${PREFER:-tru}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps Help KarmaData; do
    [[ ! -e $ut/$dir ]] || ln -s "$(realpath "$ut/$dir")" "$work/$dir"
done
mkdir -p "$work/MenuProbe/Classes"
cp test/MenuProbe.uc "$work/MenuProbe/Classes/"
[[ $core == TRUnet ]] || sed -i -E "s/\\bTRUnet\\./$core./g" "$work"/MenuProbe/Classes/*.uc
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,$core,TUSNetSelect}.u "$work/System/"
python3 -I ../../tools/netbench/setup-client.py "$work/System" 60 25000
cd "$work/System"
sed -i '/^ServerActors=/d; /^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha
/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=TUSHexedNET\nEditPackages='"$core"'\nEditPackages=TUSNetSelect\nEditPackages=MenuProbe' UT2004.ini
printf '\n[TAMv45_Alpha.ReTAM]\nEnableNewNet=True\nEnemyBoost=1.0\nbPlayersMustBeReady=False\n' >>UT2004.ini
sed "s/^Netcodes=.*/Netcodes=${NETCODES:-}/" "$here/TUSHexedNET.ini" > TUSHexedNET.ini
rm -f MenuProbe.u
HOME=$work ./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s MenuProbe.u
sed -e 's/^RenderDevice=.*/RenderDevice=OpenGLDrv.OpenGLRenderDevice/' -e 's/^FirstRun=.*/FirstRun=3374/' \
    -e "s/^\(Windowed\|Fullscreen\|Menu\)ViewportX=.*/\1ViewportX=${res%x*}/" \
    -e "s/^\(Windowed\|Fullscreen\|Menu\)ViewportY=.*/\1ViewportY=${res#*x}/" \
    -e 's/^StartupFullscreen=.*/StartupFullscreen=False/' BenchClient.ini > RenderClient.ini
cp BenchUser.ini Shot.ini
tru=False; hex=False; other=
case $prefer in tru) tru=True ;; hex) hex=True ;; *) other=$prefer ;; esac
printf '\n[TUSNetSelect.NetChoice]\nbPreferTru=%s\nbPreferHex=%s\nPreferred=%s\n' $tru $hex "$other" >> Shot.ini
shots=$here/test/shots/$name
mkdir -p "$shots"; rm -f "$shots"/*
cat > shot-session.sh <<'EOS'
export DISPLAY=:1 SDL_VIDEO_FORCE_EGL=1 HOME=/tmp
Xvfb :1 -screen 0 ${3}x24 -nolisten tcp >/dev/null 2>&1 &
cd "$1"
timeout 80 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,MenuProbe.MenuProbe?MinPlayers=0?MaxPlayers=8' \
    -nohomedir multihome=127.0.0.1 port=28582 log=menuserver.log > menu.out 2>&1 &
sleep 4
timeout 70 ./ut2004-bin '127.0.0.1:28582?Name=Shot' ini=RenderClient.ini userini=Shot.ini -nohomedir -forcelogflush log=Shot.log > Shot.out 2>&1 &
seen=0
for i in $(seq 120); do
    sleep 0.5
    n=$(grep -ac MENUSHOT Shot.log 2>/dev/null)
    if (( n > seen )); then
        seen=$n; shot=$(grep -a MENUSHOT Shot.log | tail -1 | awk '{print $NF}' | tr -d '\r')
        sleep 1.2; import -window root "$2/$shot.png"
    fi
    grep -aq MENUDONE Shot.log 2>/dev/null && break
done
pkill -INT ut2004-bin   # a clean exit writes the rest of the log
wait %3
EOS
docker run --rm --network none --user "$(id -u):$(id -g)" --cpus 3 --entrypoint bash \
    -v "$work:$work" -v "$ut:$ut:ro" -v "$shots:$shots" ut2004-client-shots "$work/System/shot-session.sh" "$work/System" "$shots" "$res" \
    2>&1 || true
grep -a 'MENUSTATE\|MENUREPORT\|MENUCLIPBOARD\|MENUMODE\|not available on this server' Shot.log || true
grep -aq "MENUSTATE first enabled=True .*${EXPECT:-}" Shot.log
grep -aq 'MENUSTATE off enabled=False' Shot.log
grep -aq 'MENULINK https://therealunreal.net/netcode/' Shot.log
grep -aq 'MENUSTATE on enabled=True' Shot.log
# No warning is shown, and none was needed, exactly when the choice is there
if [[ -z ${NETCODES:-} && $prefer =~ ^(tru|hex)$ ]]; then grep -aq 'MENUSTATE first .*warning=.\?$' Shot.log; fi
if [[ -z ${NETCODES:-} || ${NETCODES} == *Clamp* ]]; then grep -aq 'MENUMODE 2 ' Shot.log; fi
if grep -aiE "Critical:|ScriptWarning: .*(TUSNetSelect|$core)" menuserver.log Shot.log | sort | uniq -c | head | grep .; then
    echo "Warnings above. Logs kept in $work/System"; exit 1
fi
ls "$shots"
rm -rf "$work"
