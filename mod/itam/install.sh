#!/usr/bin/env bash
#
# Adds iTAM to the live server map vote from /srv/ut-build-itam or BUILD_DIR (see build.sh).
#   - <package>.{u,ucl,int} into /opt/ut2004/System, .u.uz2 to redirect (~12 KB client download)
#   - TAMServer.ini:
#       GameConfig iTAM in [xVoting.xVotingHandler] (prefix DM, alongside TAM and AM)
#       [<package>.iTeamArenaMaster]: copy of TAM settings with FriendlyFireScale=0, Necro off,
#         PickupMode=0, and iTAM lives/respawn settings (renamed if already present)
#       [<package>.iTAM_MapList]: copy of TAM map pool (kept in sync by ut-agent)
#       [TRUBrowser_vN.TRUBrowser]: ForGames also for iTeamArenaMaster (server browser = Deathmatch)
#     Older TRUiTAM_* references in ini are renamed to the new package.
# Restarts the game server (ini must only be edited while stopped), so refuses if players are online unless --force.
#
# On the server as root: bash install.sh TRUiTAM_v1 [--force]
# Revert (remove iTAM from map vote, keep ini sections):  bash install.sh --remove [--force]
set -euo pipefail
P="${1:?package name, e.g. TRUiTAM_v6, or --remove}"
SYS=/opt/ut2004/System
INI="$SYS/TAMServer.ini"
ENV=/etc/ut2004/server.env
B="${BUILD_DIR:-/srv/ut-build-itam}/System"
REDIRECT=/var/www/ut2004-redirect
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
if [[ "$P" != "--remove" ]]; then
  [[ "$P" =~ ^TRUiTAM_[A-Za-z0-9]+$ ]] || { echo "Invalid package name." >&2; exit 1; }
  [[ -f "$B/$P.u" ]] || { echo "Missing $B/$P.u, run build.sh $P first." >&2; exit 1; }
fi
P3=$(sed -n 's/^UT_GAME="\{0,1\}\([A-Za-z0-9_]*\)\..*/\1/p' "$ENV")
[[ -n "$P3" ]] || { echo "UT_GAME v $ENV nenalezen." >&2; exit 1; }

players=$(python3 -I - <<'PY'
import socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
s.sendto(b"\x80\x00\x00\x00\x00", ("127.0.0.1", 7778)); d, _ = s.recvfrom(4096)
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
if [[ "$players" != "0" && "${2:-}" != "--force" ]]; then
  echo "$players player(s) online, aborting (pass --force to override)." >&2; exit 2
fi

ts=$(date +%Y%m%dT%H%M%S)
/usr/local/sbin/ut-config-snapshot "before: iTAM $P" || true
systemctl stop ut2004
cp -p "$INI" "$INI.bak-$ts"
if [[ "$P" != "--remove" ]]; then
  for f in "$B/$P.u" "$B/$P.ucl" "$B/$P.int"; do [[ -f "$f" ]] && install -m 644 -o ut2004 -g ut2004 "$f" "$SYS/"; done
  install -m 644 "$B/$P.u.uz2" "$REDIRECT/"
  # older versions out before the start, otherwise the map list manager registers them again from their .ucl
  for f in "$SYS"/TRUiTAM_*.u; do
    [[ -e "$f" && "$(basename "$f")" != "$P.u" ]] && rm -f "$f" "${f%.u}.ucl" "${f%.u}.int"
  done
fi
# a server that starts in iTAM follows the new package (or falls back to TAM when iTAM is removed)
if [[ "$P" == "--remove" ]]; then
  sed -i '/^UT_START_GAME="\{0,1\}TRUiTAM_/d' "$ENV"
else
  sed -i "s/^UT_START_GAME=\"\{0,1\}TRUiTAM_[A-Za-z0-9]*\./UT_START_GAME=\"$P./" "$ENV"
fi
python3 -I - "$INI" "$P" "$P3" <<'PY'
import re, sys
path, pkg, tam = sys.argv[1:]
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

def keyvals(sec):
    return [l for l in sec[1][1:] if "=" in l]

if pkg == "--remove":
    vh = find("xVoting.xVotingHandler")
    vh[1] = [l for l in vh[1] if not re.match(r"\s*GameConfig=\(GameClass=\"TRUiTAM_", l)]
else:
    # upgrade: older TRUiTAM_* references follow the new package
    # map list manager records of another iTAM version registered next to this one (Default iTAM0 …)
    def stale(x):
        return x[0] and x[0].endswith(" MaplistRecord") and any(
            re.match(r"\s*DefaultGameType=TRUiTAM_", l) and pkg not in l for l in x[1])
    stale_titles = {l.split("=", 1)[1].strip() for x in secs if stale(x) for l in x[1] if l.startswith("DefaultTitle=")}
    secs[:] = [x for x in secs if not stale(x)]
    for x in secs:
        x[1] = [l for l in x[1] if not (re.match(r'\s*Games=\(GameType="TRUiTAM_', l) and f'"{pkg}.' not in l
                                         and any(f'"{t}"' in l for t in stale_titles))]
    for x in secs:
        if x[0]:
            x[0] = re.sub(r"\bTRUiTAM_[A-Za-z0-9]+\b", pkg, x[0])
        x[1] = [re.sub(r"\bTRUiTAM_[A-Za-z0-9]+\b", pkg, l) for l in x[1]]

    vh = find("xVoting.xVotingHandler")
    if not any(f'GameClass="{pkg}.iTeamArenaMaster"' in l for l in vh[1]):
        last = max(i for i, l in enumerate(vh[1]) if l.strip().startswith("GameConfig="))
        vh[1].insert(last + 1, f'GameConfig=(GameClass="{pkg}.iTeamArenaMaster",Prefix="DM",Acronym="iTAM",'
                                'GameName="Instagib TAM",Mutators=,Options=)')

    def add_section(name, lines):
        # before the trailing blank lines of the file
        secs.append([name, [f"[{name}]"] + lines + [""]])

    if not find(f"{pkg}.iTeamArenaMaster"):
        src = find(f"{tam}.TeamArenaMaster")
        over = {"FriendlyFireScale": "0.000000", "bDisableNecro": "True", "bDisableNecroMessage": "True",
                "PickupMode": "0", "LivesPerRound": "5", "RespawnDelay": "1.000000",
                "RespawnProtection": "2.000000", "bSuddenDeathOvertime": "True"}
        lines = []
        for l in keyvals(src):
            k = l.split("=", 1)[0].strip()
            lines.append(f"{k}={over.pop(k)}" if k in over else l)
        lines += [f"{k}={v}" for k, v in over.items()]
        add_section(f"{pkg}.iTeamArenaMaster", lines)

    if not find(f"{pkg}.iTAM_MapList"):
        src = find(f"{tam}.MapListTeamArenaMaster")
        add_section(f"{pkg}.iTAM_MapList", ["MapNum=0"] + [l for l in keyvals(src) if l.startswith("Maps=")])

    actor = re.search(r"(?m)^ServerActors=(TRUBrowser_[A-Za-z0-9]+)\.TRUBrowser\s*$", text)
    if actor:
        name = f"{actor.group(1)}.TRUBrowser"
        tb = find(name)
        if not tb:
            add_section(name, ["ReportAs=xDeathMatch", "ForGames=TeamArenaMaster", "ForGames=ArenaMaster",
                               "ForGames=iTeamArenaMaster"])
        elif "ForGames=iTeamArenaMaster" not in [l.strip() for l in tb[1]]:
            last = max(i for i, l in enumerate(tb[1]) if l.strip())
            tb[1].insert(last + 1, "ForGames=iTeamArenaMaster")

out = "\n".join(l for x in secs for l in x[1])
open(path, "w", encoding="latin-1").write(out)
print("TAMServer.ini:", pkg)
PY
systemctl start ut2004
sleep 12
systemctl is-active ut2004
grep -an "TRUiTAM\|ForGames" "$INI" | grep -v "^.*Maps=" | head -20 || true
/usr/local/sbin/ut-config-snapshot "iTAM $P" || true
