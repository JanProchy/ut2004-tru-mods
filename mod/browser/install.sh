#!/usr/bin/env bash
#
# Nasadí TRUBrowser na živý server z /srv/ut-build-browser (viz build.sh).
#   - <balíček>.u do /opt/ut2004/System (jen server: žádný redirect, žádné ServerPackages)
#   - TAMServer.ini: ServerActors=<balíček>.TRUBrowser (starší TRUBrowser_* nahradí)
# Herní server se restartuje (ini se smí upravovat jen při zastaveném serveru), proto jen když je prázdný.
#
# Na serveru jako root:  bash install.sh TRUBrowser_v1 [--force]
# Návrat (server zase jako TeamArenaMaster):  bash install.sh --remove [--force]
set -euo pipefail
P="${1:?název balíčku, např. TRUBrowser_v1, nebo --remove}"
SYS=/opt/ut2004/System
INI="$SYS/TAMServer.ini"
BUILT=/srv/ut-build-browser/System/$P.u
[[ $EUID -eq 0 ]] || { echo "Spusťte jako root." >&2; exit 1; }
if [[ "$P" != "--remove" ]]; then
  [[ "$P" =~ ^TRUBrowser_[A-Za-z0-9]+$ ]] || { echo "Neplatný název balíčku." >&2; exit 1; }
  [[ -f "$BUILT" ]] || { echo "Chybí $BUILT, nejdřív build.sh $P." >&2; exit 1; }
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
for _ in range(3):  # server name, map, game type
    n, o = compact(o)
    o += n if n >= 0 else -2 * n
print(struct.unpack_from("<i", d, o)[0])
PY
)
if [[ "$players" != "0" && "${2:-}" != "--force" ]]; then
  echo "Na serveru hraje $players hráčů, nasazení počká (nebo --force)." >&2; exit 2
fi

/usr/local/sbin/ut-config-snapshot "before: TRUBrowser $P" || true
systemctl stop ut2004
[[ "$P" == "--remove" ]] || install -m 644 -o ut2004 -g ut2004 "$BUILT" "$SYS/$P.u"
python3 -I - "$INI" "$P" <<'PY'
import sys
p, pkg = sys.argv[1:]
lines = [l for l in open(p, encoding="latin-1").read().split("\n") if not l.strip().startswith("ServerActors=TRUBrowser")]
if pkg != "--remove":
    sec, last_actor = None, None
    for i, l in enumerate(lines):
        s = l.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s
        elif sec == "[Engine.GameEngine]" and s.startswith("ServerActors="):
            last_actor = i
    if last_actor is None:
        sys.exit("no ServerActors in [Engine.GameEngine]")
    lines.insert(last_actor + 1, f"ServerActors={pkg}.TRUBrowser")
open(p, "w", encoding="latin-1").write("\n".join(lines))
print("TAMServer.ini:", pkg)
PY
systemctl start ut2004
sleep 12
systemctl is-active ut2004
grep -an "TRUBrowser" "$INI" || true
journalctl -u ut2004 --since "-1min" --no-pager | grep -a "TRUBrowser:" || true
for f in "$SYS"/TRUBrowser_*.u; do
  [[ -e "$f" && "$(basename "$f")" != "$P.u" ]] && rm -f "$f"
done
/usr/local/sbin/ut-config-snapshot "TRUBrowser $P" || true
