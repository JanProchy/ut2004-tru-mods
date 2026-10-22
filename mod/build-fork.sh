#!/usr/bin/env bash
#
# Fork WS3SPN/WSUTComp pro Real Unreal: stáhne upstream (zenakuten, GPL-3.0) na daném tagu,
# aplikuje patche z patches/, přepíše assety ze skin/ (rank ikony, scoreboard, menu) a sestaví pod našimi názvy balíčků (build-ws3spn.sh).
# Na serveru jako root ze složky mod/:
#   bash build-fork.sh V30 TRUTAM_v1 TRUUTComp_v1
# Výsledek: /srv/ut-build-mod/System/<název>.{u,u.uz2,ucl,int}. Nic se nenasazuje.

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
  echo "skin: ${repo%%:*} ($(find "$dir" -type f | wc -l) souborů)"
done
bash "$HERE/build-ws3spn.sh" "$SRC/s3" "$SRC/su" "$P3" "$PU"
