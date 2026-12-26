#!/usr/bin/env bash
# Usage: UT2004_HOME=... bash test/movement.sh TAM.u A 410 output-directory
set -euo pipefail
if [[ $1 != --isolated ]]; then
    exec unshare -Urn bash "$0" --isolated "$@"
fi
shift
[[ $(readlink /proc/self/ns/net) != "$(readlink /proc/1/ns/net)" ]] || exit 1
ip link set lo up
ut=$(realpath "${UT2004_HOME:?}")
tam=$(realpath "$1")
variant=$2
seed=$3
out=$(realpath -m "$4")
seconds=${SECONDS_PER_RUN:-240}
scenario=${SCENARIO:-move}
move_seed=${MOVE_SEED:-}
[[ -z $move_seed || $move_seed =~ ^[1-9][0-9]{0,5}$ ]] || exit 1
tick=${TICK_RATE:-90}
[[ $tick == 72 || $tick == 90 ]] || exit 1
family=${FAMILY:-tru}
tru=False
hex=False
case $family in
    tru) tru=True; package=TRUnet.NewNet; active=2 ;;
    hex) hex=True; package=TUSHexedNET.HxNet; active=1 ;;
    tus) package=TAMv45_Alpha.NewNet; active=0 ;;
    *) echo "Unknown family: $family" >&2; exit 1 ;;
esac
[[ $scenario != move || $family == tru ]] || exit 1
aim=$scenario
weapon=lg
cores=False
case $scenario in
    move|head|lie-head|body) ;;
    core) aim=body; cores=True ;;   # shock cores and other projectiles in the way of the Lightning Gun
    shock|shock-alt|combo) aim=body; weapon=$scenario ;;
    *) echo "Unknown scenario: $scenario" >&2; exit 1 ;;
esac
[[ $scenario == move || $variant == A ]] || exit 1
[[ $variant =~ ^[ABCD]$ && $seed =~ ^4[1-9][0123]$ && $seconds =~ ^[1-9][0-9]*$ ]] || exit 1
if [[ ${MEASURE_NET:-0} == 1 ]]; then
    ((seconds >= 30))
    nft add table ip bench
    nft add chain ip bench measure '{ type filter hook output priority 0; }'
fi
[[ $(sha256sum "$tam" | cut -d' ' -f1) == d58261797eeb18befa94ba2f67ddb53783282951ddd4391512924ef4ead550e3 ]]
mkdir "$out"
cd "$(dirname "$0")/.."
nb=$(realpath ../../tools/netbench)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/Maps" "$work/NBChoiceProbe/Classes"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music; do
    ln -s "$ut/$dir" "$work/$dir"
done
cp "$nb/map/DM-NetBench.ut2" "$work/Maps/"
for map in "$ut"/Maps/*.ut2; do
    [[ ${map##*/} == DM-NetBench.ut2 ]] || ln -s "$map" "$work/Maps/"
done
cp "$nb/TRUNetBenchTusProbe4/Classes/NBTusProbe.uc" test/{NBChoice,ProbeCore,ProbeShell}.uc "$work/NBChoiceProbe/Classes/"
cp -r "$nb/TRUNetBench" "$work/LocalNetBench"
if [[ $scenario == combo ]]; then
    # Sample before pressing the beam, not when the replicated core disappears.
    sed -i '/bComboAim = A == Core;/a\            Log("NBCOREAIM n="$Shots$" onCore="$bComboAim$" pos="$Core.Location);' \
        "$work/LocalNetBench/Classes/NBClient.uc"
fi
if [[ $scenario == core ]]; then
    # The bench fires only with a free line to the body: here a projectile in it counts too.
    sed -i 's/^\( *bOnBody = (A == T)\);/\1 || Projectile(A) != None;/' "$work/LocalNetBench/Classes/NBClient.uc"
    grep -q 'bOnBody = (A == T) || Projectile' "$work/LocalNetBench/Classes/NBClient.uc"
fi
cp "$tam" "$work/System/TAMv45_Alpha.u"
cp "${OUTPUT_DIR:-dist}"/{TUSHexedNET,TRUnet,TUSNetSelect}.u "$work/System/"
cp "$nb"/netcodes/TAMv45_Alpha.system/*.ini "$work/System/"
cd "$work/System"
export HOME=$work SDL_VIDEODRIVER=dummy
if [[ $scenario != move ]]; then
    limit=${LIMIT_GROUND_HEAD_HEIGHT:-False}
    [[ $limit == True || $limit == False ]] || exit 1
    [[ $limit == False || $family == tru ]] || exit 1
    lead=${PRESERVE_CORE_LEAD:-True}
    [[ $lead == False || ( $lead == True && $family == tru && $weapon != lg ) ]] || exit 1
    printf '\n[TUSNetSelect.MutTUSChoice]\nbLimitGroundHeadHeight=%s\nbLogReconciliation=True\nbPreserveCoreLead=%s\n' "$limit" "$lead" > TUSHexedNET.ini
fi
sha256sum TUS*.u TAMv45_Alpha.u UCC ../Maps/DM-NetBench.ut2 > "$out/packages"
python3 -I "$nb/setup-client.py" "$PWD" 250 25000
sed -e '/^ServerActors=/d' -e "s/^\(Lan\|Net\)ServerMaxTickRate=.*/\1ServerMaxTickRate=$tick/" \
    -e '/^ServerPackages=AssaultBP/aServerPackages=TAMv45_Alpha\nServerPackages=LocalNetBench\nServerPackages=NBChoiceProbe' \
    -e '/^EditPackages=AssaultBP/aEditPackages=TAMv45_Alpha\nEditPackages=TUSHexedNET\nEditPackages=TRUnet\nEditPackages=TUSNetSelect\nEditPackages=LocalNetBench\nEditPackages=NBChoiceProbe' \
    Default.ini > UT2004.ini
cat "$nb/netcodes/TAMv45_Alpha.server.ini" >> UT2004.ini
printf '\nEnableNewNet=True\nbPlayersMustBeReady=False\n' >> UT2004.ini
printf '\n[TUSNetSelect.NetChoice]\nbPreferTru=%s\nbPreferHex=%s\n' "$tru" "$hex" >> BenchUser.ini
cp BenchUser.ini Target.ini
rm -f LocalNetBench.u NBChoiceProbe.u
./ucc-bin make -nohomedir > make.log || { tail -6 make.log; exit 1; }
test -s NBChoiceProbe.u
case $seed in
    *0) impair=() ;;
    *1) impair=(delay 25ms 8ms distribution normal loss 0.5%) ;;
    *2) impair=(delay 30ms 15ms distribution pareto loss 1% 25%) ;;
    *3)
        rtt=${RTT_MS:-120}
        [[ $rtt =~ ^(20|60|100|120|150)$ ]] || exit 1
        impair=(delay "$((rtt/2))ms") ;;
esac
[[ -z ${RTT_MS:-} || $seed == *3 ]] || exit 1
if ((${#impair[@]})); then
    # Existing profiles shape only client egress. Profile 3 adds symmetric delay.
    tc qdisc add dev lo root handle 1: prio priomap 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
    tc qdisc add dev lo parent 1:3 handle 30: netem "${impair[@]}" seed "$seed"
    tc filter add dev lo parent 1: protocol ip prio 1 u32 match ip protocol 17 0xff match ip dport 28563 0xffff flowid 1:3
    if [[ $seed == *3 ]]; then
        tc filter add dev lo parent 1: protocol ip prio 2 u32 match ip protocol 17 0xff match ip sport 28563 0xffff flowid 1:3
    fi
fi
printf '[NBChoiceProbe.NBChoice]\nVariant=%s\nbCores=%s\n' "$variant" "$cores" > NBChoiceProbe.ini
url="DM-NetBench?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,NBChoiceProbe.NBChoice,LocalNetBench.NBMut?TimeLimit=0?GoalScore=0?MinPlayers=0?NumBots=0?NBAim=$aim?NBWeapon=$weapon?NBSeed=$seed?NBHumanTarget=1"
if [[ -n $move_seed ]]; then
    url+="?NBMove=$move_seed"
fi
server_tail=22
target_tail=13
if [[ $scenario != move ]]; then
    # Allow the last projectile to finish, but stop before TAM starts another round.
    server_tail=10
    target_tail=6
    echo "mode=game aim=$aim weapon=$weapon limit=$limit secs=$seconds netem=${impair[*]} seed=$seed tick=$tick map=DM-NetBench fps=250 netspeed=25000 target=${impair[*]:-none} bench_instance=local family=$family move=$move_seed coreLead=$lead" > "$out/run.txt"
fi
timeout "$((seconds+server_tail))" ./ucc-bin server "$url" -nohomedir multihome=127.0.0.1 port=28563 log=server.log >server.out 2>&1 &
server=$!
sleep 2
timeout "$((seconds+target_tail))" ./ut2004-bin '127.0.0.1:28563?Name=BenchTarget' ini=BenchClient.ini userini=Target.ini -nohomedir log=target.log >target.out 2>&1 &
target=$!
sleep 4
timeout "$seconds" ./ut2004-bin '127.0.0.1:28563?Name=Bench' ini=BenchClient.ini userini=BenchUser.ini -nohomedir log=client.log >client.out 2>&1 &
client=$!
measure_net() {
    local name port
    sleep 20
    for name in Bench BenchTarget; do
        port=$(sed -n "s/.*NBPORT name=$name addr=127\\.0\\.0\\.1:\\([0-9]*\\).*/\\1/p" server.log | tail -1)
        [[ $port =~ ^[0-9]+$ ]] || { echo "Missing UDP port for $name" >&2; return 1; }
        nft add rule ip bench measure udp sport 28563 udp dport "$port" counter comment "\"${name}_rx\""
        nft add rule ip bench measure udp sport "$port" udp dport 28563 counter comment "\"${name}_tx\""
    done
    sleep "$((seconds-22))"
    nft list chain ip bench measure > "$out/traffic"
    for name in Bench_rx Bench_tx BenchTarget_rx BenchTarget_tx; do
        grep -E "packets [1-9][0-9]* bytes [1-9][0-9]* comment \"$name\"" "$out/traffic"
    done
    echo "seconds=$((seconds-22))" >> "$out/traffic"
}
failed=0
if [[ ${MEASURE_NET:-0} == 1 ]]; then
    measure_net &
    wait "$!" || failed=1
fi
for pid in "$client" "$target" "$server"; do
    wait "$pid" || test $? = 124 || failed=1
done
if ((failed)); then
    grep -aiE 'Error:|Failed to load|Critical:|Fatal error' {client,target,server}.{log,out} | tail -12
    exit 1
fi
tc -s qdisc show dev lo > "$out/qdisc"
for log in server client target; do
    grep -aE 'ScriptLog: NB[A-Z]+ |TRUNET shot |HexedNET (Shot|Trace):|TUSNET |Critical:|ScriptWarning: .*Function (TUSNetSelect|TRUnet|TUSHexedNET|NBChoiceProbe|LocalNetBench)\.' "$log.log" > "$out/$log.log" || {
        grep -aiE 'spawn|restart|join succeeded|match|team|spectat' server.log |tail -12
        grep -aiE 'Error:|Failed to load|Critical:' "$log.log" | tail -4
        exit 1
    }
done
pc=TUSNetSelect.ChoicePlayer
if [[ $scenario == move ]]; then
    grep -E "NBFAST ticks=[1-9][0-9]* deferred=[0-9]+ variant=$variant$" "$out/server.log" | tail -1
fi
if [[ $variant == B ]]; then pc=TAMv45_Alpha.AMPlayer; fi
if [[ $variant == D ]]; then
    grep -E 'NBFLIGHT starts=[1-9][0-9]* turns=[0-9]+ landings=[1-9][0-9]* advanced=[1-9][0-9]*' "$out/server.log" | tail -1
fi
for name in Bench BenchTarget; do
    grep -F "NBCHOICE name=$name pc=$pc pawn=TUSNetSelect.ChoicePawn weapon=${package}_SniperRifle " "$out/server.log" | tail -1
done
if [[ $scenario == move ]]; then
    grep -F 'role=obs' "$out/client.log" | tail -1
    grep -q 'role=self' "$out/target.log"
else
    grep -F 'NBSHOT ' "$out/client.log" | tail -1
    grep -F 'NBSTAT ' "$out/server.log" | tail -1
    grep -F "NBCCFG weapon=$weapon " "$out/client.log" | tail -1
    if [[ $scenario == combo ]]; then
        grep -q 'NBCOREAIM .*onCore=True' "$out/client.log"
        if [[ $lead == True ]]; then
            grep -q 'TUSNET start .*coreLead=True' "$out/server.log"
            for log in client server; do
                grep -q 'TUSNET beam .*core=.* own=True' "$out/$log.log"
            done
        fi
    fi
    # The counters behind "Your hitscan": index 0 and 1 are TRUnet's, 2 and 3 HexedNET's
    if [[ $family != tus && $weapon =~ ^(lg|shock)$ ]]; then
        gun=0
        if [[ $family == hex ]]; then gun=2; fi
        if [[ $weapon != lg ]]; then gun=$((gun+1)); fi
        grep "NBVERDICTS name=Bench .*shots=[1-9]" "$out/server.log" | tail -1
        grep -q "NBVERDICTS name=Bench gun=$gun shots=[1-9]" "$out/server.log"
        if grep "NBVERDICTS name=Bench gun=[^$gun] shots=[1-9]" "$out/server.log"; then exit 1; fi
        if [[ $scenario == core ]]; then
            grep -q "NBVERDICTS name=Bench gun=$gun .*core=[1-9][0-9]* block=[1-9]" "$out/server.log"
            grep -q "NBRATES name=Bench ticks=[1-9][0-9.]* low=[1-9][0-9.]* moves=[1-9]" "$out/client.log"
        fi
    fi
    if grep -q 'TUSNET start ' "$out/server.log"; then
        grep -q "TUSNET state .*requested=$active .*active=$active " "$out/server.log"
    fi
    if [[ $weapon == lg && $family == hex ]]; then
        grep -q 'HexedNET Shot: .*bas=True' "$out/server.log"
    elif [[ $weapon == lg && $family == tru ]]; then
        grep -q 'TRUNET shot .*new=1' "$out/server.log"
    elif [[ $weapon == shock ]]; then
        :   # beams only: the counters above say whether they arrived
    elif [[ $weapon != lg && $family == tru ]]; then
        grep -q 'NBPROJ .*cls=NewNet_ShockProjectile ' "$out/server.log"
        grep -q 'NBPROJ .*cls=NewNet_Fake_ShockProjectile ' "$out/client.log"
        if grep -q 'TUSNET start ' "$out/server.log"; then
            grep -q 'TUSNET core .*result=matched' "$out/client.log"
        fi
    elif [[ $weapon != lg ]]; then
        grep -q "NBPROJ .*cls=${package#*.}_ShockProjectile " "$out/server.log"
    fi
fi
if grep -E 'NBERR|Critical:|ScriptWarning:|[st]resets=[1-9]|tele=[1-9]' "$out"/*.log; then
    exit 1
fi
if [[ $scenario != move ]]; then
    if [[ $limit == True ]]; then
        grep -qi 'NBHEADLIMIT enabled=True' "$out/server.log"
    fi
    python3 -I "$nb/analyze.py" "$out" > "$out/report.txt"
fi
