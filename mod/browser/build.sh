#!/usr/bin/env bash
# Compiles TRUBrowser under the chosen package name in an isolated copy /srv/ut-build-browser.
# Run on the server as root:  bash build.sh <package>     e.g. bash build.sh TRUBrowser_v2
# Output: /srv/ut-build-browser/System/<package>.u (server-only; clients never download it)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${1:?package name, e.g. TRUBrowser_v2}"
B=/srv/ut-build-browser
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P" =~ ^TRUBrowser[A-Za-z0-9_]+$ ]] || { echo "Invalid package name (expected TRUBrowser...)." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a /opt/ut2004/System "$B/System"
for d in Textures Sounds StaticMeshes Animations Music; do [[ -e /opt/ut2004/$d ]] && ln -s /opt/ut2004/$d "$B/$d"; done
rm -f "$B/System/$P".*
cp -r "$HERE/TRUBrowser" "$B/$P"

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" "$P" <<'PY'
import sys
src, dst, pkg = sys.argv[1:]
lines = open(src, encoding="latin-1").read().split("\n")
sec, last = None, None
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("["): sec = s
    if sec == "[Editor.EditorEngine]" and s.startswith("EditPackages="): last = i
lines.insert(last + 1, f"EditPackages={pkg}")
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
ls -la "$B/System/$P".*
sha256sum "$B/System/$P.u"
