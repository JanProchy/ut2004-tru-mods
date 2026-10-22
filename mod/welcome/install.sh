#!/usr/bin/env bash
#
# Nasadí TRUWelcome na živý server z /srv/ut-build-welcome (viz build.sh).
#   - <balíček>.u do /opt/ut2004/System, .uz2 na redirect
#   - TAMServer.ini: ServerActors=<balíček>.TRUWelcome + ServerPackages=<balíček> (starší TRUWelcome_* nahradí)
# Herní server se restartuje (ini se smí upravovat jen při zastaveném serveru), proto jen když je prázdný.
#
# Na serveru jako root:  bash install.sh TRUWelcome_v1 [--force]
set -euo pipefail
P="${1:?název balíčku, např. TRUWelcome_v1}"
SYS=/opt/ut2004/System
INI="$SYS/TAMServer.ini"
BUILT=/srv/ut-build-welcome/System/$P.u
REDIRECT=/var/www/ut2004-redirect
[[ $EUID -eq 0 ]] || { echo "Spusťte jako root." >&2; exit 1; }
[[ "$P" =~ ^TRUWelcome_[A-Za-z0-9]+$ ]] || { echo "Neplatný název balíčku." >&2; exit 1; }
[[ -f "$BUILT" && -f "$BUILT.uz2" ]] || { echo "Chybí $BUILT(.uz2), nejdřív build.sh $P." >&2; exit 1; }

players=$(python3 -I - <<'PY'
import socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
s.sendto(b"\x80\x00\x00\x00\x00", ("127.0.0.1", 7778)); d, _ = s.recvfrom(4096)
def compact(o):  # UE2 compact index (string length; 64+ chars take two bytes, negative = UTF-16)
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
  echo "Na serveru hraje $players hráčů, nasazení počká (nebo --force)." >&2; exit 2
fi

/usr/local/sbin/ut-config-snapshot "before: $P install" || true
systemctl stop ut2004
install -m 644 -o ut2004 -g ut2004 "$BUILT" "$SYS/$P.u"
install -m 644 "$BUILT.uz2" "$REDIRECT/"
python3 -I - "$INI" "$P" <<'PY'
import sys
p, pkg = sys.argv[1:]
lines = [l for l in open(p, encoding="latin-1").read().split("\n")
         if not l.strip().startswith(("ServerActors=TRUWelcome", "ServerPackages=TRUWelcome"))]
sec, last_actor, last_pkg = None, None, None
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("[") and s.endswith("]"):
        sec = s
    elif sec == "[Engine.GameEngine]":
        if s.startswith("ServerActors="): last_actor = i
        if s.startswith("ServerPackages="): last_pkg = i
if last_actor is None or last_pkg is None:
    sys.exit("no ServerActors/ServerPackages in [Engine.GameEngine]")
lines.insert(last_pkg + 1, f"ServerPackages={pkg}")
lines.insert(last_actor + 1, f"ServerActors={pkg}.TRUWelcome")
open(p, "w", encoding="latin-1").write("\n".join(lines))
print("TAMServer.ini:", pkg)
PY
systemctl start ut2004
sleep 10
systemctl is-active ut2004
grep -an "TRUWelcome" "$INI"
# staré verze z redirectu i System uklidit
for f in "$SYS"/TRUWelcome_*.u "$REDIRECT"/TRUWelcome_*.u.uz2; do
  [[ "$(basename "$f")" == "$P".* ]] || rm -f "$f"
done
/usr/local/sbin/ut-config-snapshot "$P installed (ServerActors + ServerPackages)" || true
