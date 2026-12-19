#!/usr/bin/env bash
# Open the real TAM menu on two headless game clients and exercise its delegates.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u or its cached .uxx file}")
cd "$(dirname "$0")/.."
port=${PORT:-28563}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
mkdir -p "$work/F7Probe/Classes"
cp test/F7Test.uc "$work/F7Probe/Classes/"
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,TUSNetSelect}.u "$work/System/"
python3 -I ../../tools/netbench/setup-client.py "$work/System" 120 25000
cd "$work/System"
export HOME=$work SDL_VIDEODRIVER=dummy
rm -f F7Probe.u
sed -i '/^ServerActors=/d; /^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha
/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=TUSHexedNET\nEditPackages=TUSNetSelect\nEditPackages=F7Probe' UT2004.ini
printf '\n[TAMv45_Alpha.ReTAM]\nEnableNewNet=True\nbPlayersMustBeReady=False\n' >>UT2004.ini
printf '[TUSNetSelect.MutTUSChoice]\nbLogReconciliation=True\n' >TUSHexedNET.ini
./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s F7Probe.u
timeout 40 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,F7Probe.F7Test?MinPlayers=0?MaxPlayers=8' -nohomedir multihome=127.0.0.1 port="$port" log=f7server.log >f7.out 2>&1 &
server=$!
sleep 2
for name in HexTest TusTest; do
    cp BenchUser.ini "$name.ini"
    timeout 32 ./ut2004-bin "127.0.0.1:$port?Name=$name" ini=BenchClient.ini userini="$name.ini" -nohomedir log="$name.log" >"$name.out" 2>&1 &
    sleep 1
done
wait "$server" || test $? = 124
wait
grep -aq 'F7BOX 5 4' HexTest.log
grep -aq 'F7BOX 5 3' TusTest.log
grep -aq 'F7RESULT TusTest 3 TUSNetSelect.ChoicePawn TAMv45_Alpha.NewNet_SniperRifle TAMv45_Alpha.NewNet_SniperFire' f7.out
grep -aq 'F7RESULT HexTest .* TUSHexedNET.HxNet_SniperRifle TUSHexedNET.HxNet_SniperFire' f7.out
grep -aq 'HexedNET Shot: .*bas=True' f7.out
grep -aq 'F7CHANGED 1' HexTest.log
grep -aq 'bPreferHex=False' HexTest.ini
if grep -aiE 'Critical:|ScriptWarning: .*Function (TUSNetSelect|TUSHexedNET)\.' f7server.log HexTest.log TusTest.log; then
    exit 1
fi
echo 'PASS. Removing temporary install.'
rm -rf "$work"
