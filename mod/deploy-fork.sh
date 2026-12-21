#!/usr/bin/env bash
#
# Deploys our WS3SPN/WSUTComp build (from /srv/ut-build-mod or BUILD_DIR, see build-fork.sh) to the live server.
#   - .u/.ucl/.int into /opt/ut2004/System, .u.uz2 to redirect (original WS3SPN_V30 files stay for rollback)
#   - the TRUnet core package the UTComp package was compiled against (read from its import table) goes with it;
#     a core that is already installed is left alone and must be the same file
#   - TAMServer.ini: renames all references to the previous packages (sections, GameConfig, maplists, mutators),
#     ShortName = "The Real Unreal"
#   - server.env: UT_GAME
# Restarts the server, so refuses if players are online unless --force. Creates *.bak-<ts> backups and config snapshots.
#
# On the server as root: bash deploy-fork.sh TRUTAM_v1 TRUUTComp_v1 [--force]
# Rollback:              bash deploy-fork.sh WS3SPN_V30 WSUTComp_V30   (upstream files stay in System)
set -euo pipefail
P3="${1:?TAM package, e.g. TRUTAM_v8}"; PU="${2:?UTComp package, e.g. TRUUTComp_v8}"
SYS=/opt/ut2004/System
INI=$SYS/TAMServer.ini
ENV=/etc/ut2004/server.env
B="${BUILD_DIR:-/srv/ut-build-mod}/System"   # the build that was measured, e.g. BUILD_DIR=/srv/ut-build-trunet16
REDIRECT=/var/www/ut2004-redirect
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P3$PU" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Invalid package name." >&2; exit 1; }

OLD3=$(sed -n 's/^UT_GAME="\{0,1\}\([A-Za-z0-9_]*\)\..*/\1/p' "$ENV")
# UTComp package: detected via UTComp_ClanArena reference in ini
OLDU=$(grep -aoE '[A-Za-z0-9_]+\.UTComp_ClanArena' "$INI" | head -1 | cut -d. -f1 || true)
[[ -n "$OLD3" && -n "$OLDU" ]] || { echo "Could not find current packages (UT_GAME / *.UTComp_ClanArena)." >&2; exit 1; }
echo "current: $OLD3 + $OLDU  ->  new: $P3 + $PU"
[[ "$OLD3" != "$P3" ]] || { echo "Already deployed." >&2; exit 1; }

for p in "$P3" "$PU"; do
  [[ -f "$SYS/$p.u" || -f "$B/$p.u" ]] || { echo "Missing $p.u (not in $SYS or $B)." >&2; exit 1; }
done
# Core package the fork imports (none for builds older than the core split and for upstream packages).
pu_file="$B/$PU.u"; [[ -f "$pu_file" ]] || pu_file="$SYS/$PU.u"
CORE=$(python3 -I - "$pu_file" <<'PY'
import re, sys
names = set(re.findall(rb"(?<![A-Za-z0-9_])(TRUnet(?:_[vt][0-9]+)?)\x00", open(sys.argv[1], "rb").read()))
if len(names) > 1: sys.exit("more than one core name in the package: %r" % sorted(names))
print("".join(n.decode() for n in names))
PY
)
if [[ -n "$CORE" ]]; then
  echo "core: $CORE"
  [[ -f "$SYS/$CORE.u" || -f "$B/$CORE.u" ]] || { echo "Missing $CORE.u (not in $SYS or $B)." >&2; exit 1; }
  if [[ -f "$SYS/$CORE.u" && -f "$B/$CORE.u" ]] && ! cmp -s "$SYS/$CORE.u" "$B/$CORE.u"; then
    echo "$CORE.u in $SYS differs from the one in $B. A deployed core keeps its name: build under a new core name." >&2; exit 1
  fi
  [[ -f "$SYS/$CORE.u" || -f "$B/$CORE.u.uz2" ]] || { echo "Missing $B/$CORE.u.uz2 for the redirect." >&2; exit 1; }
fi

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
for _ in range(3):
    n, o = compact(o); o += n if n >= 0 else -2 * n
print(struct.unpack_from("<i", d, o)[0])
PY
)
if [[ "$players" != "0" && "${3:-}" != "--force" ]]; then
  echo "$players player(s) online, aborting (pass --force to override)." >&2; exit 2
fi

ts=$(date +%Y%m%dT%H%M%S)
/usr/local/sbin/ut-config-snapshot "before: $P3 + $PU" || true
systemctl stop ut2004
cp -p "$INI" "$INI.bak-$ts"; cp -p "$ENV" "$ENV.bak-$ts"
for p in "$P3" "$PU"; do
  if [[ -f "$B/$p.u" ]]; then
    for f in "$B/$p.u" "$B/$p.ucl" "$B/$p.int"; do [[ -f "$f" ]] && install -m 644 -o ut2004 -g ut2004 "$f" "$SYS/"; done
    [[ -f "$B/$p.u.uz2" ]] && install -m 644 "$B/$p.u.uz2" "$REDIRECT/"
  fi
done
if [[ -n "$CORE" && ! -f "$SYS/$CORE.u" ]]; then
  install -m 644 -o ut2004 -g ut2004 "$B/$CORE.u" "$SYS/"
  install -m 644 "$B/$CORE.u.uz2" "$REDIRECT/"
fi
python3 -I - "$INI" "$OLD3" "$P3" "$OLDU" "$PU" <<'PY'
import re, sys
p, o3, n3, ou, nu = sys.argv[1:]
s = open(p, encoding="latin-1").read()
n = len(re.findall(rf"\b{o3}\b", s)) + len(re.findall(rf"\b{ou}\b", s))
s = re.sub(rf"\b{o3}\b", n3, s); s = re.sub(rf"\b{ou}\b", nu, s)
s = re.sub(r"(?m)^ShortName=.*$", "ShortName=The Real Unreal", s)
open(p, "w", encoding="latin-1").write(s)
print(f"TAMServer.ini: renamed {n} references")
PY
sed -i "s/^UT_GAME=\"\{0,1\}$OLD3\./UT_GAME=\"$P3./" "$ENV"
sed -i "s/^UT_START_GAME=\"\{0,1\}$OLD3\./UT_START_GAME=\"$P3./" "$ENV"   # start mode TAM/AM (iTAM has its own package)
grep -n '^UT_GAME' "$ENV"
systemctl start ut2004
for _ in $(seq 1 30); do
  journalctl -u ut2004 --since "-2min" -o cat | grep -q "Game class is 'TeamArenaMaster'" && break
  sleep 2
done
journalctl -u ut2004 --since "-2min" -o cat | grep -aE "Browse:|Game class|Critical|Failed to load" | tail -5
systemctl is-active ut2004
/usr/local/sbin/ut-config-snapshot "$P3 + $PU deployed" || true
