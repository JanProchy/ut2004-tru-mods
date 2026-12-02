#!/usr/bin/env bash
#
# Compiles NetcodePlus (Vapor's extracted WSUTComp NewNet layer) against a chosen WSUTComp package.
# Runs on the server as root in /srv/ut-build-ncp; does not touch /opt/ut2004.
#
#   bash build.sh <NetcodePlus src (has Classes/)> <WSUTComp package> <output package>
#   e.g. bash build.sh /tmp/ncp-src WSUTComp_V34 NetcodePlus_WS34
#
# The source names WSUTComp classes without a package (UTComp_ShockRifle, MutUTComp), so the
# WSUTComp package listed in EditPackages decides which version the build links against.
# The WSUTComp .u is taken from /opt/ut2004/System or the newest /srv/ut-build-*/System.

set -euo pipefail
SRC="$1"; WS="$2"; P="$3"
B="${BUILD_DIR:-/srv/ut-build-ncp}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$WS$P" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Invalid package name." >&2; exit 1; }
[[ -f "$SRC/Classes/MutNetcodePlus.uc" ]] || { echo "Missing $SRC/Classes/MutNetcodePlus.uc." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a /opt/ut2004/System "$B/System"
for d in Textures Sounds StaticMeshes Animations Music Maps; do
  if [[ -e /opt/ut2004/$d ]]; then ln -s /opt/ut2004/$d "$B/$d"; fi
done
rm -f "$B/System/$P".*
if [[ ! -f "$B/System/$WS.u" ]]; then
  f=$(ls -t /srv/ut-build-*/System/"$WS".u 2>/dev/null | grep -v "^$B/" | head -1 || true)
  [[ -n "$f" ]] || { echo "Missing $WS.u" >&2; exit 1; }
  cp "$f" "$B/System/"
fi
install -d "$B/$P"
cp -a "$SRC/Classes" "$B/$P/"

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" "$WS" "$P" <<'PY'
import sys
src, dst, *pkgs = sys.argv[1:]
lines = open(src, encoding="latin-1").read().split("\n")
sec, last, have = None, None, set()
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("["): sec = s
    if sec == "[Editor.EditorEngine]" and s.startswith("EditPackages="):
        last = i; have.add(s.split("=", 1)[1])
if "UTClassic" not in have:  # NCP_ClassicSniperRifle
    pkgs.insert(0, "UTClassic")
lines[last + 1:last + 1] = [f"EditPackages={p}" for p in pkgs]
open(dst, "w", encoding="latin-1").write("\n".join(lines))
PY
chown -R ut2004:ut2004 "$B"
cd "$B/System"
set +e
runuser -u ut2004 -- env HOME="$B" ./ucc-bin make -ini=make.ini -nohomedir > "$B/make.log" 2>&1
rc=$?
set -e
grep -aE "Error|Warning|Success|Failure|aborted" "$B/make.log" | grep -v "^Warning: Failed to load" | tail -40
[[ $rc -eq 0 && -f "$B/System/$P.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }
runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$P.u" -nohomedir >/dev/null 2>&1 || true
runuser -u ut2004 -- env HOME="$B" ./ucc-bin dumpint "$P.u" -nohomedir >/dev/null 2>&1 || true
ls -la "$B/System/$P".*
sha256sum "$B/System/$P.u"
