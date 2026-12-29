#!/usr/bin/env bash
# How much damage can one Lightning Gun shot do to one player? Forces near misses on a dedicated server without
# clients (LGArcProbe.uc) and checks that the side arcs never add up on one player.
# Usage: UT2004_HOME=/path/to/UT2004 ./lg-arcs.sh <dir with TRUnet.u built by ../build.sh> [log file to keep]
# Takes about a minute. PORT= to run two at once. Exit 1 = an arc rule is broken. TRUnet 1.11 and older fail.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?}")
built=$(realpath "${1:?}")
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music; do
    ln -s "$ut/$dir" "$work/$dir"
done
mkdir -p "$work/Maps" "$work/LGArcs/Classes"
ln -s "$ut"/Maps/* "$work/Maps/"
ln -sf "$here/../../../tools/netbench/map/DM-NetBench.ut2" "$work/Maps/"
cp "$here"/LGArc*.uc "$work/LGArcs/Classes/"
cp "$built/TRUnet.u" "$work/System/"
cd "$work/System"
export HOME=$work
sed -i -E '/^ServerActors=/d; /^EditPackages=AssaultBP/aEditPackages=TRUnet\nEditPackages=LGArcs
s/^(NetServerMaxTickRate|LanServerMaxTickRate)=.*/\1=90/' UT2004.ini
grep -q '^NetServerMaxTickRate=90' UT2004.ini
rm -f LGArcs.u
./ucc-bin make -nohomedir > make.log 2>&1 || { tail -7 make.log; exit 1; }
test -s LGArcs.u || { tail -7 make.log; exit 1; }
timeout "${LIMIT:-100}" ./ucc-bin server 'DM-NetBench?game=XGame.xDeathMatch?MinPlayers=0?mutator=LGArcs.LGArcProbe' \
    -nohomedir multihome=127.0.0.1 port="${PORT:-28591}" log=server.log > server.out 2>&1 &
server=$!
while kill -0 $server 2>/dev/null && ! grep -aqE 'LGARC (end|error)' server.out; do sleep 1; done
kill $server 2>/dev/null || true
wait $server 2>/dev/null || true
[[ -z ${2:-} ]] || cp server.out "$OLDPWD/$2" 2>/dev/null || cp server.out "$2"
if ! grep -aq 'LGARC end' server.out; then
    grep -aE 'LGARC|Critical|Error' server.out | head -20
    echo 'FAIL: the probe did not finish'
    exit 1
fi
if grep -aE 'ScriptWarning: .*Function (TRUnet|LGArcs)\.' server.out | sort | uniq -c | head | grep .; then
    echo 'FAIL: script warnings'
    exit 1
fi
grep -a 'LGARC start' server.out
python3 -I - server.out <<'PY'
import re
import sys

row = re.compile(r'LGARC case (\S+) tick \d+ ms shots (\d+) searched (\d+) target \S+ ([\d ]+?) bystander \S+ ([\d ]+)')
# Most damage one shot may do to the player it was aimed at, and to the one next to them
limit = {'reversed': (0, 35), 'reversed-bystander': (0, 35), 'near-miss': (35, 35), 'claim-refused': (35, 35),
         'direct': (70, 35), 'direct-bystander': (70, 35)}
seen, bad = {}, []
print(f"{'case':20}{'shots':>7}{'search':>8} | {'target 0':>9}{'35':>7}{'70':>7}{'105':>7} | {'bystander 0':>12}{'35':>7}{'70':>7}{'105':>7}")
for m in map(row.search, open(sys.argv[1], encoding='latin1')):
    if not m:
        continue
    name, shots, searched = m[1], int(m[2]), int(m[3])
    target, by = ([int(x) for x in m[i].split()] for i in (4, 5))
    seen[name] = target, by
    print(f"{name:20}{shots:7}{searched:8} | {target[0]:9}{target[1]:7}{target[2]:7}{target[3]:7} | {by[0]:12}{by[1]:7}{by[2]:7}{by[3]:7}")
    if target[4] or by[4]:
        bad.append(f'{name}: unexpected damage values')
    if name in limit:
        for who, hits, most in (('target', target, limit[name][0]), ('bystander', by, limit[name][1])):
            over = sum(hits[most // 35 + 1:4])
            if over:
                bad.append(f'{name}: {over} shots did more than {most} to the {who}')
    # the test is worth nothing when it did not set up what it says
    if name.startswith('reversed') and searched < 0.99 * shots:
        bad.append(f'{name}: only {searched} of {shots} shots went through the time search')
    if name in ('near-miss', 'claim-refused') and searched:
        bad.append(f'{name}: {searched} shots were changed by the time search')
    if name.startswith('direct') and target[2] != shots:
        bad.append(f'{name}: {shots - target[2]} shots did not do exactly 70')
    if name.endswith('bystander') and not by[1]:
        bad.append(f'{name}: arcs no longer reach another player')
    if name in ('near-miss', 'claim-refused') and not target[1]:
        bad.append(f'{name}: an arc no longer reaches the player')
for name in set(limit) - set(seen):
    bad.append(f'{name}: no result')
print('\n'.join('FAIL ' + b for b in bad) or 'PASS')
sys.exit(bool(bad))
PY
