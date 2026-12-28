#!/usr/bin/env bash
# Open the real TAM menu on two headless game clients and exercise its delegates.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u or its cached .uxx file}")
cd "$(dirname "$0")/.."
port=${PORT:-28563}
# The core package of the build (build.sh TRUNET_PACKAGE), TRUnet by default
core=${TRUNET_PACKAGE:-TRUnet}
work=$(mktemp -d)
echo "Temporary logs under $work/System"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
mkdir -p "$work/F7Probe/Classes"
cp test/{F7Test,ProbePlayer,ProbeRocket}.uc "$work/F7Probe/Classes/"
[[ $core == TRUnet ]] || sed -i -E "s/\\bTRUnet\\./$core./g" "$work"/F7Probe/Classes/*.uc
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,$core,TUSNetSelect}.u "$work/System/"
python3 -I ../../tools/netbench/setup-client.py "$work/System" 120 25000
cd "$work/System"
export HOME=$work SDL_VIDEODRIVER=dummy
rm -f F7Probe.u
sed -i '/^ServerActors=/d; /^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha
/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=TUSHexedNET\nEditPackages='"$core"'\nEditPackages=TUSNetSelect\nEditPackages=F7Probe' UT2004.ini
printf '\n[TAMv45_Alpha.ReTAM]\nEnableNewNet=True\nEnemyBoost=1.0\nbPlayersMustBeReady=False\n' >>UT2004.ini
sed -e 's/^bLogReconciliation=False/bLogReconciliation=True/' -e '/^bPreserveCoreLead=/d' \
    -e 's/^TruShieldAutoFireTestFreq=.*/TruShieldAutoFireTestFreq=0.05/' \
    -e "s/^ShockComboCost=.*/ShockComboCost=$((10#${COMBO_COST:-0}))/" "$OLDPWD/TUSHexedNET.ini" >TUSHexedNET.ini
if [[ ${PROBE_MOVEMENT:-0} == 1 ]]; then
    printf '[F7Probe.F7Test]\nbProbeMovement=True\n' >F7Probe.ini
fi
./ucc-bin make -nohomedir > testmake.log || { tail -7 testmake.log; exit 1; }
test -s F7Probe.u
if [[ ${PROBE_BEAM:-0} == 1 ]]; then
    printf '[F7Probe.F7Test]\nbProbeBeam=True\n' >F7Probe.ini
    name=${OPPONENT:-TruTest}
    timeout 34 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,F7Probe.F7Test?MinPlayers=4' -nohomedir multihome=127.0.0.1 port="$port" log=f7server.log >f7.out 2>&1 &
    server=$!
    sleep 2
    timeout 29 ./ut2004-bin "127.0.0.1:$port?Name=$name" ini=BenchClient.ini userini=BenchUser.ini -nohomedir log=beamclient.log >beamclient.out 2>&1 || test $? = 124
    wait "$server" || test $? = 124
    grep -a F7BEAM f7.out
    grep -aq 'F7BEAM enemy pushed' f7.out
    if [[ $name == TruTest ]]; then
        grep -a 'F7VERDICT ' f7.out
        grep -aq 'F7VERDICT shots 3 hits 1 unreg 1 other 0 lightning 0 line t=[0-9]* shock ping=.* latest MISS UNREG HIT' f7.out
    fi
    # TAM charges 2 cores per combo (stock 3): the other netcodes must match it, or ShockComboCost
    cost=$((10#${COMBO_COST:-0}))
    (( cost > 0 )) || cost=2
    grep -aq "F7BEAM combo cost $cost " f7.out
    grep -am1 'F3STAT XWeapons.DamTypeShockBeam 2 50' beamclient.log
    grep -am1 'F3STAT XWeapons.DamTypeShockCombo 1 ' beamclient.log
    if grep -a 'F3STAT XWeapons.DamTypeShockBall ' beamclient.log; then exit 1; fi
    rm -rf "$work"
    exit 0
fi
if [[ ${PROBE_RECORD:-0} == 1 ]]; then
    # The netcode records in TAM's settings file. SETTINGS_INI: a real TAMv45PlayerSettings.ini to add them to.
    printf '[F7Probe.F7Test]\nbProbeRecord=True\n' >F7Probe.ini
    [[ -z ${SETTINGS_INI:-} ]] || cp "$SETTINGS_INI" TAMv45PlayerSettings.ini
    cp TAMv45PlayerSettings.ini before.ini 2>/dev/null || : >before.ini
    timeout 42 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,F7Probe.F7Test?MinPlayers=0?MaxPlayers=8' -nohomedir multihome=127.0.0.1 port="$port" log=f7server.log >f7.out 2>&1 &
    server=$!
    sleep 2
    for name in TruTest HexTest TusTest LeftTest; do
        # Own user and CD key hash each, or all three are one player
        cp BenchUser.ini "$name.ini"
        timeout 36 ./ut2004-bin "127.0.0.1:$port?Name=$name" ini=BenchClient.ini userini="$name.ini" -nohomedir log="$name.log" >"$name.out" 2>&1 &
        sleep 1
    done
    wait "$server" || test $? = 124
    wait
    grep -aE 'TUSNET netcode|F7RECORD|Log: Time=' f7server.log || true
    python3 -I - <<'PY'
import re
def read(p):
    b = open(p, 'rb').read()
    t = b.decode('utf-16' if b[:2] == b'\xff\xfe' else 'utf-8-sig').replace('\r\n', '\n')
    return dict(re.findall(r'^\[([^\n]*)\]\n(.*?)(?=^\[|\Z)', t, re.M | re.S))
old, new = read('before.ini'), read('TAMv45PlayerSettings.ini')
# A real file can have records already: the two of this test are the player's and the one F7Test writes
records = {k: v for k, v in new.items() if k.endswith(' NetRecord') and k not in old}
print(records)
lost = [k for k in old if new.get(k, '').strip() != old[k].strip()]
print(len(old), 'sections before,', len(new), 'after,', len(lost), 'changed')
assert len(records) == 2 and not lost
assert records['0123456789abcdef0123456789abcdef NetRecord'].split() == ['Netcode=Legacy', 'LastPlayed=2026-01-02']
PY
    grep -aq 'F7RECORD dead' f7server.log
    # A player who leaves during the map is recorded under the id of the connection, before the map change
    id=$(sed -n 's/.*F7RECORD connected id=\([0-9a-f]\{32\}\) pawn=.*ChoicePawn.*/\1/p' f7server.log | sort -u)
    [[ $id =~ ^[0-9a-f]{32}$ ]]
    sed '/F7RECORD travel/,$d' f7server.log | grep -aq "TUSNET netcode id=$id netcode=.* name=LeftTest"
    grep -aEq 'F7RECORD probes (1?[0-9]|20)[[:space:]]*$' f7server.log
    grep -aq 'TUSNET netcode id=.* netcode=TRUnet name=TruTest' f7server.log
    grep -aq 'TUSNET netcode id=.* netcode=HexedNET name=HexTest' f7server.log
    grep -aq 'TUSNET netcode id=.* netcode=Clamp Ultra name=TusTest' f7server.log
    rm -rf "$work"
    exit 0
fi
timeout 40 ./ucc-bin server 'DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,F7Probe.F7Test?MinPlayers=0?MaxPlayers=8' -nohomedir multihome=127.0.0.1 port="$port" log=f7server.log >f7.out 2>&1 &
server=$!
sleep 2
opponent=${OPPONENT:-TusTest}
for name in TruTest "$opponent"; do
    cp BenchUser.ini "$name.ini"
    timeout 32 ./ut2004-bin "127.0.0.1:$port?Name=$name" ini=BenchClient.ini userini="$name.ini" -nohomedir log="$name.log" >"$name.out" 2>&1 &
    sleep 1
done
wait "$server" || test $? = 124
wait
grep -a 'F7NET ' TruTest.log "$opponent.log"
grep -aq 'F7BOX 63 5' TruTest.log
grep -am1 'F7CORE ' TruTest.log
grep -aq 'F7CORE fresh preview' TruTest.log
grep -aq "F7RESULT TruTest .* $core.NewNet_SniperRifle $core.NewNet_SniperFire" f7.out
grep -aq 'TRUNET shot .* new=1 .*name=TruTest' f7.out
for name in TruTest "$opponent"; do
    grep -am1 -E 'F3STAT XWeapons.DamTypeSniperShot [1-9]' "$name.log"
done
grep -a 'TUSNET start build=1\.[0-9]* .*coreLead=True' f7server.log
grep -aq 'TUSNET join .*selectors=1' f7server.log
grep -aq 'TUSNET choice .*requested=2' f7server.log
grep -aq 'TUSNET spawn .*active=2' f7server.log
# The Shield Gun's server auto-release check: UTComp's rate for TRUnet players only
grep -aq 'TUSNET start .*shieldTest=0.05' f7server.log
grep -aq 'TUSNET spawn .*active=2 shieldTest=0.05' f7server.log
if grep -a 'TUSNET spawn .*active=[01] shieldTest=0.05' f7server.log; then exit 1; fi
grep -aq "TUSNET state .*selectors=1 .*active=2 .*$core.NewNet_SniperRifle" f7server.log
grep -aq 'TUSNET tick .*hz=' f7server.log
grep -aq 'TUSNET logout ' f7server.log
grep -aq 'F7CHANGED 1' TruTest.log
grep -am1 -E 'TRUCMD TRUnet [0-9.]+ .*Your weapons use TRUnet.*Shots: [1-9]' TruTest.log | cut -c1-700
grep -am1 -oE 'TRUCMD TRUnet [0-9.]+ .*Your weapons use another netcode' "$opponent.log"
grep -aq 'bPreferTru=False' TruTest.ini
if [[ $opponent == HexTest ]]; then
    grep -aq 'F7BOX 63 4' HexTest.log
    grep -aq 'F7RESULT HexTest .* TUSHexedNET.HxNet_SniperRifle TUSHexedNET.HxNet_SniperFire' f7.out
    grep -aq 'HexedNET Shot: .*bas=True' f7.out
    grep -aq 'bPreferHex=False' HexTest.ini
else
    grep -aq 'F7BOX 63 3' TusTest.log
    grep -aq 'F7RESULT TusTest 3 TUSNetSelect.ChoicePawn TAMv45_Alpha.NewNet_SniperRifle TAMv45_Alpha.NewNet_SniperFire' f7.out
fi
if [[ ${PROBE_MOVEMENT:-0} == 1 ]]; then
    grep -aEq 'TUSNET damage .*sourcePid=[0-9]+ targetPid=[0-9]+ .*healthAfter=' f7server.log
    grep -aEq 'TUSNET push .*pid=[0-9]+ restored=' f7server.log
    for name in TruTest "$opponent"; do
        grep -aq "F7OWNER $name F7Probe\\.ProbePlayer 1[[:space:]]*$" f7.out
    done
    grep -am1 'F7MOVE balanced' f7.out
    grep -am1 'F7MOVE client path' f7.out
    grep -am1 'F7PAIR 2' f7.out
    grep -am1 'F7PUSH collision once' f7.out
    grep -am1 'F7PUSH mixed retained once' f7.out
    grep -am1 'F7PUSH unrelated ignored' f7.out
    grep -am1 'F7PUSH rocket damaged target' f7.out
    grep -am1 'F7PUSH rocket restored' f7.out
    if grep -a 'F7OWNER' f7.out | grep -avE ' F7Probe\.ProbePlayer 1[[:space:]]*$'; then
        exit 1
    fi
fi
if grep -aiE "Critical:|ScriptWarning: .*Function (TUSNetSelect|TUSHexedNET|$core|F7Probe)\." f7server.log TruTest.log "$opponent.log"; then
    exit 1
fi
echo 'PASS. Removing temporary install.'
rm -rf "$work"
