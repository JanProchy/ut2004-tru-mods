#!/usr/bin/env bash
# Compiles TRUNetBench (hit registration benchmark) under the chosen package name in /srv/ut-build-bench.
# Run on the server as root:  bash build.sh <package>     e.g. bash build.sh TRUNetBench_t1
# SRC_DIR: another source folder, e.g. SRC_DIR=$PWD/TRUNetBenchTusProbe BUILD_DIR=/srv/ut-build-tusprobe bash build.sh TRUNetBenchTusProbe
# Output: /srv/ut-build-bench/System/<package>.u and .u.uz2 (redirect)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
P="${1:?package name, e.g. TRUNetBench_t1}"
B="${BUILD_DIR:-/srv/ut-build-bench}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P" =~ ^TRUNetBench[A-Za-z0-9_]+$ ]] || { echo "Invalid package name (expected TRUNetBench...)." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a /opt/ut2004/System "$B/System"
for d in Textures Sounds StaticMeshes Animations Music; do [[ -e /opt/ut2004/$d ]] && ln -s /opt/ut2004/$d "$B/$d"; done
rm -f "$B/System/$P".*
cp -r "${SRC_DIR:-$HERE/TRUNetBench}" "$B/$P"
# rename package object refs; keep config(TRUNetBench) so ini filename stays stable
find "$B/$P/Classes" -name '*.uc' -print0 | xargs -0 perl -pi -e "s/'TRUNetBench\./'$P./g"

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
runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$P.u" -nohomedir >/dev/null 2>&1
ls -la "$B/System/$P".*
sha256sum "$B/System/$P.u"
