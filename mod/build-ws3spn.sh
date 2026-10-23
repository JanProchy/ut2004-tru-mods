#!/usr/bin/env bash
#
# Sestaví WSUTComp + WS3SPN ze zdrojáků (zenakuten, GPL-3.0) pod zvolenými názvy balíčků.
# Běží na serveru jako root v oddělené kopii /srv/ut-build-mod, živé instalace se nedotkne.
#
#   bash build-ws3spn.sh <WS3SPN zdroj> <WSUTComp zdroj> <název WS3SPN balíčku> <název WSUTComp balíčku>
#   např. bash build-ws3spn.sh /tmp/s3 /tmp/su WS3SPN_V30 WSUTComp_V30
#
# Zdrojové balíčky se v kódu jmenují WS3SPN a WSUTComp; skript je přejmenuje (celé slovo) na cílové
# názvy, stejně jako to dělá upstream pro verzované releasy (WS3SPN_V30 apod.).

set -euo pipefail
S3="$1"; SU="$2"; P3="$3"; PU="$4"
B="${BUILD_DIR:-/srv/ut-build-mod}"   # BUILD_DIR=… pro paralelní build vedle jiného
[[ $EUID -eq 0 ]] || { echo "Spusťte jako root." >&2; exit 1; }
[[ "$P3$PU" =~ ^[A-Za-z0-9_]+$ ]] || { echo "Neplatný název balíčku." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a /opt/ut2004/System "$B/System"
for d in Textures Sounds StaticMeshes Animations Music Maps; do
  if [[ -e /opt/ut2004/$d ]]; then ln -s /opt/ut2004/$d "$B/$d"; fi
done
rm -f "$B/System/$P3".* "$B/System/$PU".*
# TRUUTComp patch 0004 imports TRUCompImport_v1 (readers of other UTComps' settings, mod/compimport):
# take them from the live install, or from their own build if they are not deployed yet
for f in TRUCompImport_v1 TRUCompImportOmni_v1 TRUCompImportUTComp_v1 TRUCompImportV4_v1; do
  [[ -f "$B/System/$f.u" ]] || cp /srv/ut-build-compimport/System/"$f".u "$B/System/" \
    || { echo "Chybí $f.u (sudo bash compimport/build.sh)" >&2; exit 1; }
done

copy_pkg() {  # src dst-name
  local src="$1" dst="$B/$2"
  install -d "$dst"
  for d in Classes Textures Sounds StaticMesh StaticMeshes Help; do
    if [[ -d "$src/$d" ]]; then cp -a "$src/$d" "$dst/"; fi
  done
}
copy_pkg "$S3" "$P3"
copy_pkg "$SU" "$PU"
# Klientský config UTComp (Config(WSUTComp): F5 nastavení hráčů) dostane stálý název bez verze
# (TRUUTComp_v2 → TRUUTComp.ini), jinak by si hráči s každou novou verzí balíčku nastavení vyresetovali.
# Sekce v něm jsou PerObjectConfig ([ClientSettings UTComp_Settings]) a název balíčku neobsahují.
PU_CFG="${PU%_[vVtT][0-9]*}"
find "$B/$PU/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/([Cc]onfig\s*\(\s*)WSUTComp(\s*\))/\${1}$PU_CFG\${2}/g"
# rename package references (whole word only, so WS3SPN_V30-like names are not touched twice)
find "$B/$P3/Classes" "$B/$PU/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/\bWS3SPN\b/$P3/g; s/\bWSUTComp\b/$PU/g"

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" TRUCompImport_v1 "$PU" "$P3" <<'PY'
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
[[ $rc -eq 0 && -f "$B/System/$P3.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }
for p in "$PU" "$P3"; do
  runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$p.u" -nohomedir >/dev/null 2>&1 || true
  runuser -u ut2004 -- env HOME="$B" ./ucc-bin dumpint "$p.u" -nohomedir >/dev/null 2>&1 || true
done
ls -la "$B/System/$PU".* "$B/System/$P3".* 2>/dev/null
sha256sum "$B/System/$PU.u" "$B/System/$P3.u"
