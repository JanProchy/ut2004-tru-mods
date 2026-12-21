#!/usr/bin/env bash
#
# Compiles WSUTComp + WS3SPN from source (zenakuten, GPL-3.0) under custom package names.
# Runs on the server as root in /srv/ut-build-mod; does not touch /opt/ut2004.
#
#   bash build-ws3spn.sh <WS3SPN src> <WSUTComp src> <WS3SPN package> <WSUTComp package> <TRUnet core package>
#   e.g. bash build-ws3spn.sh /tmp/s3 /tmp/su TRUTAM_v20 TRUUTComp_v20 TRUnet_v16
#
# The sources are compiled against the TRUnet core (mod/trunet). Its .u comes from the live install if it
# is there, otherwise from mod/trunet/dist; if both exist they must be the same file.
# For a build outside the server: UT_HOME=<UT2004 dir> BUILD_DIR=<dir> RUN_USER= (empty: current user).
#
# Upstream sources use WS3SPN and WSUTComp; this script renames whole-word references to the target
# package names, just like upstream versioned releases (WS3SPN_V30, etc.).

set -euo pipefail
S3="$1"; SU="$2"; P3="$3"; PU="$4"; CORE="${5:?core package, e.g. TRUnet_v16}"
HERE="$(cd "$(dirname "$0")" && pwd)"
UT_HOME="${UT_HOME:-/opt/ut2004}"
RUN_USER="${RUN_USER-ut2004}"
as_user() { if [[ -n "$RUN_USER" ]]; then runuser -u "$RUN_USER" -- "$@"; else "$@"; fi; }
B="${BUILD_DIR:-/srv/ut-build-mod}"   # override BUILD_DIR for parallel builds
[[ -z "$RUN_USER" || $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P3$PU$CORE" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Invalid package name." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a "$UT_HOME/System" "$B/System"
for d in Textures Sounds StaticMeshes Animations Music Maps; do
  if [[ -e "$UT_HOME/$d" ]]; then ln -s "$UT_HOME/$d" "$B/$d"; fi
done
rm -f "$B/System/$P3".* "$B/System/$PU".*
# TRUUTComp patch 0004 imports TRUCompImport_v1 (readers of other UTComps' settings, mod/compimport):
# take them from the live install, or from their own build if they are not deployed yet
for f in TRUCompImport_v1 TRUCompImportOmni_v1 TRUCompImportUTComp_v1 TRUCompImportV4_v1; do
  [[ -f "$B/System/$f.u" ]] || cp "${COMPIMPORT_DIR:-/srv/ut-build-compimport/System}/$f.u" "$B/System/" \
    || { echo "Missing $f.u (run: sudo bash compimport/build.sh)" >&2; exit 1; }
done
# TRUnet core: one binary for every host, so never a second build of a name that is already deployed
built="$HERE/trunet/dist/$CORE.u"
if [[ -f "$B/System/$CORE.u" ]]; then
  if [[ -f "$built" ]] && ! cmp -s "$built" "$B/System/$CORE.u"; then
    echo "$CORE.u in $UT_HOME/System differs from $built. A deployed core keeps its name: use a new core name." >&2; exit 1
  fi
  echo "core: $CORE from $UT_HOME/System"
else
  [[ -f "$built" ]] || { echo "Missing $built (run: UT2004_HOME=$UT_HOME bash trunet/build.sh $CORE)" >&2; exit 1; }
  cp "$built" "$built.uz2" "$B/System/"
  echo "core: $CORE from $built"
fi

copy_pkg() {  # src dst-name
  local src="$1" dst="$B/$2"
  install -d "$dst"
  for d in Classes Textures Sounds StaticMesh StaticMeshes Help; do
    if [[ -d "$src/$d" ]]; then cp -a "$src/$d" "$dst/"; fi
  done
}
copy_pkg "$S3" "$P3"
copy_pkg "$SU" "$PU"
# Client UTComp config (Config(WSUTComp): F5 settings) gets a version-independent filename
# (TRUUTComp_v2 -> TRUUTComp.ini) so player settings persist across package upgrades.
# Sections are PerObjectConfig ([ClientSettings UTComp_Settings]) and omit the package name.
PU_CFG="${PU%_[vVtT][0-9]*}"
find "$B/$PU/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/([Cc]onfig\s*\(\s*)WSUTComp(\s*\))/\${1}$PU_CFG\${2}/g"
# rename package references (whole word only, so WS3SPN_V30-like names are not touched twice)
find "$B/$P3/Classes" "$B/$PU/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/\bWS3SPN\b/$P3/g; s/\bWSUTComp\b/$PU/g; s/\bTRUnet\./$CORE./g"

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" TRUCompImport_v1 "$CORE" "$PU" "$P3" <<'PY'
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
[[ -z "$RUN_USER" ]] || chown -R "$RUN_USER:$RUN_USER" "$B"
cd "$B/System"
set +e
as_user env HOME="$B" ./ucc-bin make -ini=make.ini -nohomedir > "$B/make.log" 2>&1
rc=$?
set -e
grep -aE "Error|Warning|Success|Failure|aborted" "$B/make.log" | grep -v "^Warning: Failed to load" | tail -25
[[ $rc -eq 0 && -f "$B/System/$P3.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }
for p in "$PU" "$P3"; do
  as_user env HOME="$B" ./ucc-bin compress "$p.u" -nohomedir >/dev/null 2>&1 || true
  as_user env HOME="$B" ./ucc-bin dumpint "$p.u" -nohomedir >/dev/null 2>&1 || true
done
ls -la "$B/System/$CORE".* "$B/System/$PU".* "$B/System/$P3".* 2>/dev/null
sha256sum "$B/System/$CORE.u" "$B/System/$PU.u" "$B/System/$P3.u"
