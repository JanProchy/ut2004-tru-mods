#!/usr/bin/env bash
#
# Adds Duel (1v1) to map vote: stock XGame.xDeathMatch + UTComp (our fork with TRUnet), no custom package.
#   - TAMServer.ini:
#       GameConfig DUEL in [xVoting.xVotingHandler] (DM prefix, alongside TAM, AM, iTAM): MutUTComp,
#         MutNoAdrenaline, MutNoSuperWeapon; URL options MaxPlayers=2, MinPlayers=0
#       [XGame.xDeathMatch]: TimeLimit=15, GoalScore=0, bWeaponStay=False, bForceRespawn=True
#       other GameConfig entries: Options "MaxPlayers=,MinPlayers=,TimeLimit=,GoalScore=,WeaponStay=" and AntiTCC placeholder mutator.
#         URL options carry over across map travel; without resetting them, TAM voted after Duel would stay at MaxPlayers=2.
#       [<UTComp package>.MutUTComp]: copy of [<TAM package>.TAM_Mutator] (brightskins, hitsounds, netcode),
#         plus warm-up (100% ready), no double damage, auto demo recording, and F5 map/restart voting.
#         Plain MutUTComp reads this section; TAM/AM/iTAM read TAM_Mutator.
#       [XInterface.MapListDeathMatch] (+ [Default DM MaplistRecord]): TAM pool plus DUEL_MAPS.
#         xVoting merges all mode map lists and filters by prefix, so maps added here
#         are also votable in TAM/AM/iTAM. Re-run after pool changes; script is idempotent.
# Restarts the game server (ini must only be edited while stopped), so refuses if players are online unless --force.
#
# On the server as root: bash install.sh [--test] [--force]
#   --test   run on the test instance (/opt/ut2004-test, ut2004-test.service, no config snapshot)
# Revert (remove Duel from map vote, keep ini sections):  bash install.sh --remove [--test] [--force]
set -euo pipefail
# duel maps votable besides the TAM pool (they show up in the TAM/AM/iTAM vote too, see below)
DUEL_MAPS="DM-Rankin-DML,DM-Rankin-NE2"
ROOT=/opt/ut2004; UNIT=ut2004; ENV=/etc/ut2004/server.env; QUERY=7778
TEST=0; FORCE=0; REMOVE=0
for a in "$@"; do
  case "$a" in
    --test) TEST=1; ROOT=/opt/ut2004-test; UNIT=ut2004-test; ENV=/etc/ut2004/test.env; QUERY=7798 ;;
    --force) FORCE=1 ;;
    --remove) REMOVE=1 ;;
    *) echo "Unknown option: $a" >&2; exit 1 ;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
INI="$ROOT/System/$(sed -n 's/^UT_INI="\{0,1\}\([^"]*\)"\{0,1\}/\1/p' "$ENV")"
P3=$(sed -n 's/^UT_GAME="\{0,1\}\([A-Za-z0-9_]*\)\..*/\1/p' "$ENV")
PU=$(grep -aoE '[A-Za-z0-9_]+\.UTComp_ClanArena' "$INI" | grep -E "^TRUUTComp_${P3#TRUTAM_}\.|^WSUTComp_" | head -1 | cut -d. -f1 || true)
[[ -n "$P3" && -n "$PU" && -f "$ROOT/System/$PU.u" ]] || { echo "Could not find TAM / UTComp packages (UT_GAME=$P3, UTComp=$PU)." >&2; exit 1; }

if systemctl is-active -q "$UNIT"; then
  players=$(QUERY=$QUERY python3 -I - <<'PY'
import os, socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
s.sendto(b"\x80\x00\x00\x00\x00", ("127.0.0.1", int(os.environ["QUERY"]))); d, _ = s.recvfrom(4096)
def compact(o):
    b0 = d[o]; o += 1; v = b0 & 0x3F; sh = 6
    if b0 & 0x40:
        while True:
            b = d[o]; o += 1; v |= (b & 0x7F) << sh; sh += 7
            if not b & 0x80: break
    return (-v if b0 & 0x80 else v), o
o = 18
for _ in range(3):  # server name, map, game type
    n, o = compact(o)
    o += n if n >= 0 else -2 * n
print(struct.unpack_from("<i", d, o)[0])
PY
  )
  if [[ "$players" != "0" && $FORCE -eq 0 ]]; then
    echo "$players player(s) online, aborting (pass --force to override)." >&2; exit 2
  fi
  WAS_ACTIVE=1
else
  WAS_ACTIVE=0
fi

ts=$(date +%Y%m%dT%H%M%S)
[[ $TEST -eq 1 ]] || /usr/local/sbin/ut-config-snapshot "before: Duel" || true
systemctl stop "$UNIT"
cp -p "$INI" "$INI.bak-$ts"
# a failed edit must not leave the server down: put the ini back and start again
trap 'cp -p "$INI.bak-$ts" "$INI"; [[ $WAS_ACTIVE -eq 1 ]] && systemctl start "$UNIT"' ERR
python3 -I - "$INI" "$P3" "$PU" "$ROOT/Maps" "$REMOVE" "$DUEL_MAPS" <<'PY'
import os, re, sys
path, tam, utcomp, maps_dir, remove, duel_maps = sys.argv[1:]
text = open(path, encoding="latin-1").read()

# sections as [name, [lines]] in file order; index 0 = lines before the first section
secs = [[None, []]]
for line in text.split("\n"):
    s = line.strip()
    if s.startswith("[") and s.endswith("]"):
        secs.append([s[1:-1], []])
    secs[-1][1].append(line)

def find(name):
    return next((x for x in secs if x[0] == name), None)

# URL options survive a map change (the engine builds the next URL from the last one), so whatever the Duel
# entry puts into the URL has to be taken back by every other entry:
#   - MaxPlayers / MinPlayers: the others get "MaxPlayers=,MinPlayers=,…" (an empty value = the ini value again;
#     stock GetIntOption / ParseOption, the TAM fork does not parse these itself)
#   - Mutator: xVoting adds "?Mutator=" only for a non-empty list, so an entry without mutators gets the
#     AntiTCC mutator as a placeholder (it runs as a ServerActor anyway; ut-agent hides it and keeps it there)
#   - time limit, goal score and weapon stay are not in the URL at all: [XGame.xDeathMatch] is the duel's own section
RESET = ["MaxPlayers=", "MinPlayers=", "TimeLimit=", "GoalScore=", "WeaponStay="]   # the last three: a server that still carries them from an older Duel entry
m = re.search(r"(?m)^ServerActors=(AntiTCC_[A-Za-z0-9]+\.[A-Za-z0-9_]+)\s*$", text)
PLACEHOLDER = m.group(1) if m else "Engine.Mutator"
GC = re.compile(r'^(GameConfig=\(GameClass="([^"]+)".*?,Mutators=)("[^"]*"|[^",]*)(,Options=)("[^"]*"|[^")]*)\)\s*$')

def others(line, duel):
    g = GC.match(line.strip())
    if not g or g.group(2) == "XGame.xDeathMatch":
        return line
    muts = [x for x in g.group(3).strip('"').split(",") if x and not re.fullmatch(r"AntiTCC_\w+\.\w+|Engine\.Mutator", x)]
    opts = [x for x in g.group(5).strip('"').split(",") if x and x not in RESET]
    if duel:
        muts, opts = muts or [PLACEHOLDER], opts + RESET
    return f'{g.group(1)}"{",".join(muts)}"{g.group(4)}"{",".join(opts)}")' if muts or opts else f"{g.group(1)}{g.group(4)})"

DUEL = 'GameConfig=(GameClass="XGame.xDeathMatch",Prefix="DM",Acronym="DUEL",GameName="Duel 1v1",'
vh = find("xVoting.xVotingHandler")
vh[1] = [others(l, remove == "0") for l in vh[1] if not l.strip().startswith('GameConfig=(GameClass="XGame.xDeathMatch"')]
if remove == "0":
    last = max(i for i, l in enumerate(vh[1]) if l.strip().startswith("GameConfig="))
    vh[1].insert(last + 1, DUEL + f'Mutators="{utcomp}.MutUTComp,XGame.MutNoAdrenaline,XWeapons.MutNoSuperWeapon",'
                                  'Options="MaxPlayers=2,MinPlayers=0")')
    dm = find("XGame.xDeathMatch")
    want = {"TimeLimit": "15", "GoalScore": "0", "bWeaponStay": "False", "bForceRespawn": "True"}
    for i, l in enumerate(dm[1]):
        k = l.split("=", 1)[0].strip()
        if "=" in l and k in want:
            dm[1][i] = f"{k}={want.pop(k)}"
    at = max(i for i, l in enumerate(dm[1]) if l.strip()) + 1
    dm[1][at:at] = [f"{k}={v}" for k, v in want.items()]

    # UTComp for plain DM: the TAM settings, then the duel differences
    over = {
        "bEnableWarmup": "True", "WarmUpTime": "0", "WarmupReadyPercentRequired": "100.000000",
        "bEnableAutoDemoRec": "True",
        "bEnableDoubleDamage": "False", "bEnableTimedOvertime": "False",
        "bEnableVoting": "True", "bAllowRestartVoteEvenIfMapVotingIsTurnedOff": "True",
        "bEnableMapVoting": "True", "bEnableGametypeVoting": "False", "bEnableBrightskinsVoting": "False",
        "bEnableHitsoundsVoting": "False", "bEnableWarmupVoting": "False", "bEnableTeamOverlayVoting": "False",
        "bEnablePowerupsOverlayVoting": "False", "bEnableTimedOvertimeVoting": "False",
        "bEnableEnhancedNetCodeVoting": "False",
    }
    src = find(f"{tam}.TAM_Mutator")
    lines = []
    for l in src[1][1:]:
        if "=" not in l or l.startswith(("VotingGametype=", "AlwaysUseThisMutator=")):
            continue
        k = l.split("=", 1)[0].strip()
        lines.append(f"{k}={over.pop(k)}" if k in over else l)
    lines += [f"{k}={v}" for k, v in over.items()]
    name = f"{utcomp}.MutUTComp"
    old = find(name)
    if old:
        pass   # already there: it has its own tab in ut-admin (Rules -> Duel), keep what is set
    else:
        secs.append([name, [f"[{name}]"] + lines + [""]])

    # Map vote list. xVoting (bUseMapList) merges the MapList class sections of every GameConfig into one list
    # and the client filters it by prefix only, so whatever is added here is votable in TAM/AM/iTAM as well:
    # the TAM pool plus the duel maps, nothing else. The map list manager record gets the same list.
    pool = [l.split("=", 1)[1].strip() for l in find(f"{tam}.MapListTeamArenaMaster")[1] if l.startswith("Maps=")]
    have = {m.lower() for m in pool}
    installed = {f[:-4].lower() for f in os.listdir(maps_dir) if f.lower().endswith(".ut2")}
    maps = pool + [m for m in duel_maps.split(",") if m.lower() not in have and m.lower() in installed]
    ml = find("XInterface.MapListDeathMatch")
    if ml is None:
        secs.append(["XInterface.MapListDeathMatch", []]); ml = secs[-1]
    ml[1] = ["[XInterface.MapListDeathMatch]", "MapNum=0"] + [f"Maps={m}" for m in maps] + [""]
    rec = next((x for x in secs if x[0] and x[0].replace("\x1b", "").replace(" ", "") == "DefaultDMMaplistRecord"), None)
    if rec is not None:
        head = [l for l in rec[1] if not l.startswith("DefaultMaps=") and l.strip()]
        rec[1] = head + [f"DefaultMaps={m}" for m in maps] + [""]
    print(f"Duel: {len(maps)} maps ({len(maps) - len(pool)} besides the TAM pool), UTComp section [{name}]")
else:
    print("Duel removed from the map vote")

open(path, "w", encoding="latin-1").write("\n".join(l for x in secs for l in x[1]))
PY
chown ut2004:ut2004 "$INI"
if [[ $WAS_ACTIVE -eq 1 ]]; then
  systemctl start "$UNIT"
  sleep 12
  systemctl is-active "$UNIT"
fi
grep -an 'GameConfig=' "$INI" || true
[[ $TEST -eq 1 ]] || /usr/local/sbin/ut-config-snapshot "Duel" || true
