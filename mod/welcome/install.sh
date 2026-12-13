#!/usr/bin/env bash
#
# Deploys TRUWelcome to the live servers from /srv/ut-build-welcome (see build.sh): TAM, Duel and TDM.
#   - <package>.u into each instance's System, .uz2 to redirect
#   - <ini>: ServerActors=<package>.TRUWelcome + ServerPackages=<package> (replaces older TRUWelcome_*)
# Restarts each game server (ini must only be edited while stopped), so skips an instance with players
# online unless --force.
#
# On the server as root: bash install.sh TRUWelcome_v1 [--force]
set -euo pipefail
P="${1:?package name, e.g. TRUWelcome_v5}"
BUILT=/srv/ut-build-welcome/System/$P.u
REDIRECT=/var/www/ut2004-redirect
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P" =~ ^TRUWelcome_[A-Za-z0-9]+$ ]] || { echo "Invalid package name." >&2; exit 1; }
[[ -f "$BUILT" && -f "$BUILT.uz2" ]] || { echo "Missing $BUILT(.uz2), run build.sh $P first." >&2; exit 1; }

FORCE="${2:-}"
install -m 644 "$BUILT.uz2" "$REDIRECT/"

# instance: System dir, ini, systemd unit, query port (game port + 1)
INSTANCES=(
  "/opt/ut2004/System TAMServer.ini ut2004 7778"
  "/opt/ut2004-duel/System DuelServer.ini ut2004-duel 7878"
  "/opt/ut2004-tdm/System TDMServer.ini ut2004-tdm 7978"
)

players() {
python3 -I - "$1" <<'PY2'
import socket, struct, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
s.sendto(b"\x80\x00\x00\x00\x00", ("127.0.0.1", int(sys.argv[1]))); d, _ = s.recvfrom(4096)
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
PY2
}

for inst in "${INSTANCES[@]}"; do
  read -r SYS INIFILE UNIT QPORT <<<"$inst"
  INI="$SYS/$INIFILE"
  [[ -f "$INI" ]] || { echo "$UNIT: no $INI, skipped"; continue; }
  if [[ -f "$SYS/$P.u" ]] && grep -qa "^ServerPackages=$P\$" "$INI"; then
    echo "$UNIT: $P already installed"; continue
  fi
  n=$(players "$QPORT" || echo "?")
  if [[ "$n" != "0" && "$FORCE" != "--force" ]]; then
    echo "$UNIT: $n player(s) online, skipped (pass --force to override)." >&2; continue
  fi
  /usr/local/sbin/ut-config-snapshot "before: $P install ($UNIT)" || true
  systemctl stop "$UNIT"
  install -m 644 -o ut2004 -g ut2004 "$BUILT" "$SYS/$P.u"
  python3 -I - "$INI" "$P" <<'PY2'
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
print(p, "->", pkg)
PY2
  systemctl start "$UNIT"
  sleep 10
  echo "$UNIT: $(systemctl is-active "$UNIT")"
  grep -an "TRUWelcome" "$INI"
  for f in "$SYS"/TRUWelcome_*.u; do
    [[ "$(basename "$f")" == "$P".* ]] || rm -f "$f"
  done
  /usr/local/sbin/ut-config-snapshot "$P installed ($UNIT)" || true
done
# old versions on the redirect: only once no instance loads them any more
for f in "$REDIRECT"/TRUWelcome_*.u.uz2; do
  [[ "$(basename "$f")" == "$P".* ]] && continue
  v=$(basename "$f" .u.uz2)
  grep -qa "ServerPackages=$v\$" /opt/ut2004*/System/*Server.ini 2>/dev/null || rm -f "$f"
done
