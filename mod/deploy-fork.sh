#!/usr/bin/env bash
#
# Nasadí náš build WS3SPN/WSUTComp (z /srv/ut-build-mod, viz build-fork.sh) na živý server.
#   - .u/.ucl/.int do /opt/ut2004/System, .u.uz2 na redirect (původní WS3SPN_V30 soubory zůstávají kvůli návratu)
#   - TAMServer.ini: všechny odkazy na dosavadní balíčky (sekce, GameConfig, maplisty, mutátory) přejmenuje,
#     ShortName = "The Real Unreal"
#   - server.env: UT_GAME
# Server se restartuje, proto jen když je prázdný (jinak --force). Zálohy *.bak-<čas>, snapshoty konfigurace.
#
# Na serveru jako root:  bash deploy-fork.sh TRUTAM_v1 TRUUTComp_v1 [--force]
# Návrat:                bash deploy-fork.sh WS3SPN_V30 WSUTComp_V30   (soubory upstreamu zůstávají v System)
set -euo pipefail
P3="${1:?TAM balíček, např. TRUTAM_v1}"; PU="${2:?UTComp balíček, např. TRUUTComp_v1}"
SYS=/opt/ut2004/System
INI=$SYS/TAMServer.ini
ENV=/etc/ut2004/server.env
B=/srv/ut-build-mod/System
REDIRECT=/var/www/ut2004-redirect
[[ $EUID -eq 0 ]] || { echo "Spusťte jako root." >&2; exit 1; }
[[ "$P3$PU" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Neplatný název balíčku." >&2; exit 1; }

OLD3=$(sed -n 's/^UT_GAME="\{0,1\}\([A-Za-z0-9_]*\)\..*/\1/p' "$ENV")
# UTComp balíček: podle odkazů na jeho herní typ (UTComp_ClanArena) v ini
OLDU=$(grep -aoE '[A-Za-z0-9_]+\.UTComp_ClanArena' "$INI" | head -1 | cut -d. -f1 || true)
[[ -n "$OLD3" && -n "$OLDU" ]] || { echo "Nenašel jsem dosavadní balíčky (UT_GAME / *.UTComp_ClanArena)." >&2; exit 1; }
echo "dosavadní: $OLD3 + $OLDU  →  nové: $P3 + $PU"
[[ "$OLD3" != "$P3" ]] || { echo "Už nasazeno." >&2; exit 1; }

for p in "$P3" "$PU"; do
  [[ -f "$SYS/$p.u" || -f "$B/$p.u" ]] || { echo "Chybí $p.u (ani v $SYS, ani v $B)." >&2; exit 1; }
done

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
  echo "Na serveru hraje $players hráčů, nasazení počká (nebo --force)." >&2; exit 2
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
python3 -I - "$INI" "$OLD3" "$P3" "$OLDU" "$PU" <<'PY'
import re, sys
p, o3, n3, ou, nu = sys.argv[1:]
s = open(p, encoding="latin-1").read()
n = len(re.findall(rf"\b{o3}\b", s)) + len(re.findall(rf"\b{ou}\b", s))
s = re.sub(rf"\b{o3}\b", n3, s); s = re.sub(rf"\b{ou}\b", nu, s)
s = re.sub(r"(?m)^ShortName=.*$", "ShortName=The Real Unreal", s)
open(p, "w", encoding="latin-1").write(s)
print(f"TAMServer.ini: {n} odkazů přejmenováno")
PY
sed -i "s/^UT_GAME=\"\{0,1\}$OLD3\./UT_GAME=\"$P3./" "$ENV"
grep -n '^UT_GAME' "$ENV"
systemctl start ut2004
for _ in $(seq 1 30); do
  journalctl -u ut2004 --since "-2min" -o cat | grep -q "Game class is 'TeamArenaMaster'" && break
  sleep 2
done
journalctl -u ut2004 --since "-2min" -o cat | grep -aE "Browse:|Game class|Critical|Failed to load" | tail -5
systemctl is-active ut2004
/usr/local/sbin/ut-config-snapshot "$P3 + $PU deployed" || true
