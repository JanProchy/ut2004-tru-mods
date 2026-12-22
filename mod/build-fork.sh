#!/usr/bin/env bash
#
# The Real Unreal WS3SPN/WSUTComp fork: fetches upstream (zenakuten, GPL-3.0) at a tag,
# applies patches/, overlays skin/ assets, and compiles under versioned package names (build-ws3spn.sh).
# The netcode is not part of the fork: it comes from the TRUnet core package (mod/trunet), which the
# fork compiles against. The classes the core owns (trunet/tools/from-fork.classes) are removed here.
# Run on the server as root from mod/:
#   bash build-fork.sh V35 TRUTAM_v23 TRUUTComp_v23 TRUnet_v20
# The core is taken from the live install if it is deployed there, otherwise from trunet/dist/
# (built here if missing). A released core is never rebuilt: every build gets a new GUID.
# Output: /srv/ut-build-mod/System/<package>.{u,u.uz2,ucl,int} and the core. Does not deploy.

set -euo pipefail
TAG="${1:?upstream tag}"; P3="${2:?TAM package}"; PU="${3:?UTComp package}"; CORE="${4:?core package, e.g. TRUnet_v18}"
UT_HOME="${UT_HOME:-/opt/ut2004}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC=$(mktemp -d /tmp/ws-fork.XXXXXX)
trap 'rm -rf "$SRC"' EXIT
git clone -q --depth 1 --branch "$TAG" https://github.com/zenakuten/WS3SPN "$SRC/s3"
git clone -q --depth 1 --branch "$TAG" https://github.com/zenakuten/WSUTComp "$SRC/su"
for repo in ws3spn:s3 wsutcomp:su; do
  dir="$HERE/patches/${repo%%:*}"; [[ -d "$dir" ]] || continue
  for p in "$dir"/*.patch; do
    [[ -e "$p" ]] || continue
    git -C "$SRC/${repo##*:}" apply --whitespace=nowarn "$p"
    echo "patch: $(basename "$p")"
  done
done
for repo in ws3spn:s3 wsutcomp:su; do
  dir="$HERE/skin/${repo%%:*}"; [[ -d "$dir" ]] || continue
  cp -r "$dir"/. "$SRC/${repo##*:}/"
  echo "skin: ${repo%%:*} ($(find "$dir" -type f | wc -l) files)"
done
removed=0
while read -r class || [[ -n "$class" ]]; do
  [[ -n "$class" && "$class" != \#* ]] || continue
  rm "$SRC/su/Classes/${class%.uc}.uc"; removed=$((removed + 1))
done < "$HERE/trunet/tools/from-fork.classes"
echo "core: $removed classes left to $CORE"
if [[ ! -f "$UT_HOME/System/$CORE.u" && ! -f "$HERE/trunet/dist/$CORE.u" ]]; then
  UT2004_HOME="$UT_HOME" bash "$HERE/trunet/build.sh" "$CORE"
fi
bash "$HERE/build-ws3spn.sh" "$SRC/s3" "$SRC/su" "$P3" "$PU" "$CORE"
