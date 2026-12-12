#!/usr/bin/env bash
# Rebuilds /netcode/ from the standard suite and deploys it when the page changed (systemd user timer
# ut-netbench-publish, every 30 min; by hand: bash publish.sh [--force]). It also moves the Netcodes tab's version
# reports from the web server to ut-admin (reports-sync.py).
# The page code comes from docs/netbench-showcase.html of this checkout, the data (RAW, WEAPONS) from the last published
# copy (state dir), then showcase-lag.py and showcase-weapons.py --suite swap in every netcode whose suite part is complete.
# The git file is not touched. Deploy: public-web/deploy/deploy.sh of ut2004-server with NETCODE_HTML = the new copy.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
SUITE="${SUITE:-std1}"
SERVER="${UT2004_SERVER_DIR:-$(cd "$REPO/.." && pwd)/ut2004-server}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ut-netbench"
PUB="$STATE/netbench-showcase.html"
NEW="$STATE/netbench-showcase.new.html"
mkdir -p "$STATE"
exec 9>"$STATE/publish.lock"
flock -n 9 || { echo "publish: another run is busy"; exit 0; }
# "newer version out?" reports of the Netcodes tab -> ut-admin (never fails the publish)
python3 -I "$HERE/reports-sync.py" || true

cp "$REPO/docs/netbench-showcase.html" "$NEW"
if [[ -s "$PUB" ]]; then
  # carry the published data over to the (possibly newer) page code
  python3 -I - "$PUB" "$NEW" <<'EOF'
import re, sys
from pathlib import Path
pub, new = Path(sys.argv[1]).read_text(), Path(sys.argv[2])
s = new.read_text()
# RAW is one line: without re.S, so the match can't run on into the page code below it
for pat, fl in ((r"^const RAW = \{.*\};$", re.M),
                (r"/\* WEAPONS:BEGIN[^\n]*\*/\n.*?\n/\* WEAPONS:END \*/", re.S),
                (r"/\* LIE:BEGIN[^\n]*\*/\n.*?\n/\* LIE:END \*/", re.S)):
    m = re.search(pat, pub, fl)
    if m and re.search(pat, s, fl):
        s = re.sub(pat, lambda _: m.group(0), s, count=1, flags=fl)
new.write_text(s)
EOF
fi
python3 -I "$HERE/showcase-lag.py" --suite "$SUITE" --html "$NEW"
python3 -I "$HERE/showcase-weapons.py" --suite "$SUITE" --html "$NEW"
python3 -I "$HERE/showcase-lie.py" --html "$NEW" || true
if [[ "${1:-}" != --force && -s "$PUB" ]] && cmp -s "$NEW" "$PUB"; then
  echo "publish: no change"
  rm -f "$NEW"
  exit 0
fi
NETCODE_HTML="$NEW" bash "$SERVER/public-web/deploy/deploy.sh"
mv "$NEW" "$PUB"
echo "publish: deployed $(date -u +%FT%TZ)"
