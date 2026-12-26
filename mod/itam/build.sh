#!/usr/bin/env bash
# Compiles TRUiTAM under the chosen package name in /srv/ut-build-itam; does not touch /opt/ut2004.
# Compiles against the deployed fork (TRUTAM_vN + TRUUTComp_vN from UT_GAME and TAMServer.ini), so
# each fork upgrade requires a rebuilt TRUiTAM package.
# Run on the server as root:  bash build.sh <package> [<TAM package> <UTComp package>]
#   e.g. bash build.sh TRUiTAM_v6           (uses live server fork)
#   Before the fork is deployed, against its build:
#   FORK_SYSTEM=/srv/ut-build-trunet21/System BUILD_DIR=/srv/ut-build-itam19 bash build.sh TRUiTAM_v19 TRUTAM_v24 TRUUTComp_v24
# Output: <BUILD_DIR, default /srv/ut-build-itam>/System/<package>.{u,u.uz2,ucl,int}
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${1:?package name, e.g. TRUiTAM_v6}"
SYS="${FORK_SYSTEM:-/opt/ut2004/System}"
B="${BUILD_DIR:-/srv/ut-build-itam}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P" =~ ^TRUiTAM_[A-Za-z0-9]+$ ]] || { echo "Invalid package name (expected TRUiTAM_...)." >&2; exit 1; }
P3="${2:-$(sed -n 's/^UT_GAME="\{0,1\}\([A-Za-z0-9_]*\)\..*/\1/p' /etc/ut2004/server.env)}"
PU="${3:-$(grep -aoE '[A-Za-z0-9_]+\.UTComp_ClanArena' "$SYS/TAMServer.ini" | head -1 | cut -d. -f1)}"
for p in "$P3" "$PU"; do
  [[ "$p" =~ ^[A-Za-z0-9_]+$ && -f "$SYS/$p.u" ]] || { echo "Missing $SYS/$p.u" >&2; exit 1; }
done
echo "TRUiTAM $P proti $P3 + $PU"

rm -rf "$B"; install -d "$B"
cp -a "$SYS" "$B/System"
for d in Textures Sounds StaticMeshes Animations Music; do [[ -e /opt/ut2004/$d ]] && ln -s /opt/ut2004/$d "$B/$d"; done
rm -f "$B/System/$P".*
cp -r "$HERE/TRUiTAM" "$B/$P"
# package name in string references ("TRUiTAM.iTAM_MapList") → the built package
find "$B/$P/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/\bTRUiTAM\b/$P/g"

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" "$PU" "$P3" "$P" <<'PY'
import sys
src, dst, *pkgs = sys.argv[1:]
lines = open(src, encoding="latin-1").read().split("\n")
sec, last = None, None
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("["): sec = s
    if sec == "[Editor.EditorEngine]" and s.startswith("EditPackages="): last = i
lines[last + 1:last + 1] = [f"EditPackages={p}" for p in pkgs]
open(dst, "w", encoding="latin-1").write("\n".join(lines))
PY
chown -R ut2004:ut2004 "$B"
cd "$B/System"
set +e
runuser -u ut2004 -- env HOME="$B" ./ucc-bin make -ini=make.ini -nohomedir > "$B/make.log" 2>&1
rc=$?
set -e
grep -aE "Error|Warning|Success|Failure|aborted" "$B/make.log" | grep -v "^Warning: Failed to load" | tail -25
[[ $rc -eq 0 && -f "$B/System/$P.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }
runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$P.u" -nohomedir >/dev/null 2>&1 || true
runuser -u ut2004 -- env HOME="$B" ./ucc-bin dumpint "$P.u" -nohomedir >/dev/null 2>&1 || true
ls -la "$B/System/$P".*
sha256sum "$B/System/$P.u"
