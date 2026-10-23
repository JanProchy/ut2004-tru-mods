#!/usr/bin/env bash
# Sestaví čtecí balíčky TRUCompImport (nastavení jiných UTCompů pro první spuštění TRUUTComp) v oddělené
# kopii /srv/ut-build-compimport, živé instalace se nedotkne. Na nasazeném forku nezávisí.
# Na serveru jako root:  bash build.sh
# Výstup: /srv/ut-build-compimport/System/TRUCompImport*_v1.{u,u.uz2,ucl,int}
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SYS=/opt/ut2004/System
B=/srv/ut-build-compimport
PKGS=(TRUCompImport_v1 TRUCompImportOmni_v1 TRUCompImportUTComp_v1 TRUCompImportV4_v1)   # základ první
[[ $EUID -eq 0 ]] || { echo "Spusťte jako root." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a "$SYS" "$B/System"
for d in Textures Sounds StaticMeshes Animations Music; do [[ -e /opt/ut2004/$d ]] && ln -s /opt/ut2004/$d "$B/$d"; done
for p in "${PKGS[@]}"; do rm -f "$B/System/$p".*; cp -r "$HERE/$p" "$B/$p"; done

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" "${PKGS[@]}" <<'PY'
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
for p in "${PKGS[@]}"; do [[ $rc -eq 0 && -f "$B/System/$p.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }; done
for p in "${PKGS[@]}"; do
  runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$p.u" -nohomedir >/dev/null 2>&1 || true
done
ls -la "$B/System/"TRUCompImport*
