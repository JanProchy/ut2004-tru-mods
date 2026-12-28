#!/usr/bin/env bash
# Rebuilds /netcode/ from the standard suite and deploys it when the page changed (systemd user timer
# ut-netbench-publish, every 30 min; by hand: bash publish.sh [--force]). It also moves the Netcodes tab's version
# reports from the web server to ut-admin (reports-sync.py).
# The page code comes from docs/netbench-showcase.html of this checkout, the data (RAW, WEAPONS) from the last published
# copy (state dir), then showcase-lag.py and showcase-weapons.py --suite swap in every netcode whose suite part is complete.
# The git file is not touched. Deploy: public-web/deploy/deploy.sh of ut2004-server with NETCODE_HTML = the new copy.
# A second suite (SUITE2, default std2) gets a page of its own from the same page code and its own data only
# (/netcode/admin/std2/; public as /netcode/std2/ once <state dir>/std2.public exists). It never holds up the main page:
# when it cannot be built, its last published copy stays.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
SUITE="${SUITE:-std1}"
SERVER="${UT2004_SERVER_DIR:-$(cd "$REPO/.." && pwd)/ut2004-server}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/ut-netbench"
PUB="$STATE/netbench-showcase.html"
NEW="$STATE/netbench-showcase.new.html"
SUITE2="${SUITE2-std2}"
PUB2="$STATE/netbench-showcase.$SUITE2.html"
NEW2="$STATE/netbench-showcase.$SUITE2.new.html"
mkdir -p "$STATE"

# stage <suite> <published copy> <new copy>: the page code with the suite's data, checked. Run as its own process
# (publish.sh --stage ...), so any failing step stops it.
stage() {
local suite="$1" PUB="$2" NEW="$3"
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
                (r"/\* LIE:BEGIN[^\n]*\*/\n.*?\n/\* LIE:END \*/", re.S),
                (r"/\* INGRESS:BEGIN[^\n]*\*/\n.*?\n/\* INGRESS:END \*/", re.S),
                (r"/\* HIGHPING:BEGIN[^\n]*\*/\n.*?\n/\* HIGHPING:END \*/", re.S)):
    m = re.search(pat, pub, fl)
    if m and not re.search(pat, s, fl):
        # the page code lost (or renamed) a data block: publishing would drop that data from /netcode/
        sys.exit(f"publish: the published page has a data block this page code has no slot for ({pat[:40]}...); "
                 "fix docs/netbench-showcase.html, nothing was deployed")
    if m:
        s = re.sub(pat, lambda _: m.group(0), s, count=1, flags=fl)
new.write_text(s)
EOF
elif [[ "$suite" != std1 ]]; then
  # the page code carries std1's runs: a suite's first page starts without any
  python3 -I - "$NEW" <<'EOF'
import json, re, sys
from pathlib import Path
new = Path(sys.argv[1])
s = new.read_text()
m = re.search(r"^const RAW = (\{.*\});$", s, re.M)
raw = json.loads(m.group(1))
raw["runs"], raw["src"] = [], {}
raw.pop("telV7", None)   # TRUnet's rewind counters of std1: showcase-lag.py writes this suite's once it has the runs
new.write_text(s[:m.start()] + "const RAW = " + json.dumps(raw, separators=(",", ":"), ensure_ascii=False) + ";" + s[m.end():])
EOF
fi
# Network from the suite's own rows or from a study: decided once, so a run that finishes mid-build cannot give the
# stages different answers (suite.network_source)
NETBENCH_NETWORK_SOURCE="$(python3 -I "$HERE/suite.py" network-source --suite "$suite")"
export NETBENCH_NETWORK_SOURCE
python3 -I "$HERE/showcase-lag.py" --suite "$suite" --html "$NEW"
python3 -I "$HERE/showcase-weapons.py" --suite "$suite" --html "$NEW"
python3 -I "$HERE/showcase-lie.py" --suite "$suite" --html "$NEW"
python3 -I "$HERE/showcase-ingress.py" --suite "$suite" --html "$NEW"
python3 -I "$HERE/showcase-highping.py" --suite "$suite" --html "$NEW"
# Network comes only from matched connections; without them nothing is ranked. std1: its own net-* rows (the cal7
# study as suite rows) once every netcode of the page has them all, until then the studies measured on its map
# (network-study.json). Another suite: its own net-* rows (docs/netbench/retest-dm-netbench.md), never std1's studies.
if [[ "$suite" == std1 ]]; then
  if ! python3 -I "$HERE/network_publish.py" --suite "$suite" --html "$NEW"; then
    logger -p user.err -t ut-netbench-publish "Publication blocked. A netcode lacks a paired Network study, changed version, or the Network scoring changed (network_publish.py)." || true
    exit 1
  fi
else
  # a suite that measures Network itself (net-* rows): the netcodes with all four connections per cell get it
  python3 -I "$HERE/network_publish.py" --suite "$suite" --html "$NEW"
  # every data block must be this suite's: a step that left the page code's std1 data in place stops the page
  python3 -I - "$NEW" "$suite" <<'EOF'
import json, re, sys
from pathlib import Path
s, suite = Path(sys.argv[1]).read_text(), sys.argv[2]
raw = json.loads(re.search(r"^const RAW = (\{.*\});$", s, re.M).group(1))
weapons = json.loads(re.search(r"^const WEAPONS = (\{.*\});$", s, re.M).group(1))
if (raw.get("suite") or {}).get("name") != suite or weapons.get("suite") != suite or not raw.get("runs"):
    sys.exit(f"publish: the {suite} page still holds another suite's data, not published")
EOF
fi
# the version before each current one, for "Compare with previous version" (rebuilt every time, never carried over)
python3 -I "$HERE/showcase-versions.py" --suite "$suite" --html "$NEW"
}
if [[ "${1:-}" == --stage ]]; then stage "$2" "$3" "$4"; exit 0; fi

exec 9>"$STATE/publish.lock"
flock -n 9 || { echo "publish: another run is busy"; exit 0; }
# "newer version out?" reports of the Netcodes tab -> ut-admin (never fails the publish)
python3 -I "$HERE/reports-sync.py" || true

# the page's embedded score spec must match tools/netbench/scoring.json (scoring.py sync-html), else stop here
python3 -I "$HERE/scoring.py" sync-html --check "$REPO/docs/netbench-showcase.html"
# Netcode metadata overrides from ut-admin (name, short, color, author, version, principle, desc)
META_FILE="$STATE/meta.json"
python3 -I - "$META_FILE" <<'EOF'
import json, os, sys, urllib.request
from pathlib import Path
meta_f = Path(sys.argv[1])
url = os.environ.get("UT_ADMIN_URL", "").rstrip("/")
tok_f = Path(os.environ.get("RUNNER_TOKEN_FILE", Path.home() / ".config/ut-netbench/runner_token"))
if url and tok_f.exists():
    try:
        req = urllib.request.Request(f"{url}/api/runner/meta", headers={"Authorization": f"Bearer {tok_f.read_text().strip()}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            meta = json.loads(r.read().decode()).get("meta")
            if isinstance(meta, dict):
                meta_f.write_text(json.dumps(meta, ensure_ascii=False))
    except Exception as e:
        print(f"publish: meta fetch failed (keeping previous overrides): {e}", file=sys.stderr)
EOF
export NETCODE_META_FILE="$META_FILE"
bash "$0" --stage "$SUITE" "$PUB" "$NEW"
# the second suite's page: a new copy, or the last published one when it cannot be built now
HTML2=""
if [[ -n "$SUITE2" ]]; then
  if bash "$0" --stage "$SUITE2" "$PUB2" "$NEW2" > "$STATE/$SUITE2.log" 2>&1; then
    HTML2="$NEW2"
  else
    echo "publish: the $SUITE2 page was not rebuilt (see $STATE/$SUITE2.log): $(tail -n 1 "$STATE/$SUITE2.log")" >&2
    rm -f "$NEW2"
    [[ -s "$PUB2" ]] && HTML2="$PUB2"
  fi
fi
STD2_PUBLIC=""; [[ -e "$STATE/std2.public" ]] && STD2_PUBLIC=1
python3 -I "$HERE/suite.py" sync || true
# Require fresh visibility for every deployment, including suite-only changes.
PRIV_FILE="$STATE/private.txt"
PRIV_NEW="$STATE/private.new.txt"
STUDIES_FILE="$STATE/studies.json"
STUDIES_NEW="$STATE/studies.new.json"
python3 -I "$HERE/publication_feed.py" "$PRIV_FILE" "$PRIV_NEW" "$STUDIES_NEW"
# Is the live /netcode/ the page this publisher last deployed? A public-web deploy of another copy (the git file, an
# old state file) would otherwise stay live until the data changes: deploy.sh records the source page's sha256.
# No deploy.json live (a deploy.sh without it) counts as stale too; an ssh error (LIVE_JSON empty) does not.
F=/srv/therealunreal/site/netcode/admin/deploy.json
LIVE_JSON="$(ssh -n "${DEPLOY_HOST:-web}" "if [ -f $F ]; then cat $F; else printf '{}'; fi" 2>/dev/null || true)"
LIVE_SHA="$(printf '%s' "$LIVE_JSON" | python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("source_sha256") or "")' 2>/dev/null || true)"
PUB_SHA="$([[ -s "$PUB" ]] && sha256sum "$PUB" | cut -d' ' -f1 || true)"
STALE_LIVE=""
LIVE_STUDIES="$(printf '%s' "$LIVE_JSON" | python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("studies_sha256") or "")' 2>/dev/null || true)"
if [[ -n "$LIVE_JSON" && "$LIVE_STUDIES" != "$(sha256sum "$STUDIES_NEW" | cut -d' ' -f1)" ]]; then
  STALE_LIVE=1
fi
if [[ -n "$PUB_SHA" && -n "$LIVE_JSON" && "$LIVE_SHA" != "$PUB_SHA" ]]; then
  STALE_LIVE=1
  echo "publish: the live /netcode/ was not built from the last published page (another deploy?), redeploying"
fi
SAME2=1
if [[ -n "$HTML2" && "$HTML2" == "$NEW2" ]] && ! cmp -s "$NEW2" "$PUB2"; then SAME2=""; fi
# The second page as it is live (deploy.json): another copy, none at all, or another public switch than std2.public
# is redeployed too. An ssh error (LIVE_JSON empty) is not.
if [[ -n "$LIVE_JSON" ]]; then
  LIVE2="$(printf '%s' "$LIVE_JSON" | python3 -I -c 'import json,sys; d=json.load(sys.stdin); print(d.get("std2_sha256") or "", "1" if d.get("std2_public") else "")' 2>/dev/null || true)"
  WANT2="$([[ -s "$PUB2" ]] && sha256sum "$PUB2" | cut -d' ' -f1 || true)"
  if [[ "$LIVE2" != "$WANT2 $STD2_PUBLIC" ]]; then
    SAME2=""
    echo "publish: the live $SUITE2 page or its public switch differs from this publisher's, redeploying"
  fi
fi
if [[ "${1:-}" != --force && -z "$STALE_LIVE" && -n "$SAME2" && -s "$PUB" && -f "$PRIV_FILE" ]] && cmp -s "$NEW" "$PUB" && cmp -s "$PRIV_NEW" "$PRIV_FILE" && cmp -s "$STUDIES_NEW" "$STUDIES_FILE"; then
  # STD2 advances independently of the published STD1 ranking.
  if [[ -f "$SERVER/public-web/comparison.py" ]]; then
    TRU_MODS_DIR="$REPO" python3 -I "$SERVER/public-web/comparison.py" > "$STATE/comparison.json"
    ssh "${DEPLOY_HOST:-web}" 'set -e; cd /srv/therealunreal/site/netcode/admin/std1-vs-std2
      cat > .results.new && chmod 644 .results.new && mv .results.new results.json' < "$STATE/comparison.json"
  fi
  echo "publish: no change"
  rm -f "$NEW" "$NEW2" "$PRIV_NEW" "$STUDIES_NEW"
  exit 0
fi
# deploy.sh refuses a page with less data than the live one (netcode-guard.py); then nothing changes here either
DEPLOY_VIA=publish NETCODE_STUDIES="$STUDIES_NEW" NETCODE_PRIVATE="$(tr -d '\n' < "$PRIV_NEW")" NETCODE_HTML="$NEW" NETCODE_HTML_STD2="$HTML2" NETCODE_STD2_PUBLIC="$STD2_PUBLIC" \
  bash "$SERVER/public-web/deploy/deploy.sh"
# history of published pages (the /netcode/ data lives only in them): last 60, restore = copy one back to $PUB
if [[ -s "$PUB" ]] && ! cmp -s "$NEW" "$PUB"; then
  mkdir -p "$STATE/history"
  gzip -c "$PUB" > "$STATE/history/netbench-showcase.$(date -u +%Y%m%dT%H%M%SZ).html.gz"
  ls -1 "$STATE"/history/netbench-showcase.*.html.gz | head -n -60 | xargs -r -d '\n' rm -f --
fi
mv "$NEW" "$PUB"
if [[ -n "$HTML2" && "$HTML2" == "$NEW2" ]]; then mv "$NEW2" "$PUB2"; fi
mv "$PRIV_NEW" "$PRIV_FILE"
mv "$STUDIES_NEW" "$STUDIES_FILE"
echo "publish: deployed $(date -u +%FT%TZ)"
