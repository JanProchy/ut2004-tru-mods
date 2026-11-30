#!/usr/bin/env bash
#
# The Real Unreal WS3SPN/WSUTComp fork: fetches upstream (zenakuten, GPL-3.0) at a tag,
# applies patches/, overlays skin/ assets, and compiles under versioned package names (build-ws3spn.sh).
# Run on the server as root from mod/:
#   bash build-fork.sh V30 TRUTAM_v1 TRUUTComp_v1
# Output: /srv/ut-build-mod/System/<package>.{u,u.uz2,ucl,int}. Does not deploy.

set -euo pipefail
TAG="$1"; P3="$2"; PU="$3"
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
bash "$HERE/build-ws3spn.sh" "$SRC/s3" "$SRC/su" "$P3" "$PU"
