#!/usr/bin/env bash
#
# Builds one TRUnet core release and both hosts on it: the core once, the fork (TRUTAM + TRUUTComp) and the TUS bundle
# (TUSNetSelect + TUSHexedNET) against that same file, then checks that every output holds the identical core.
#
#   bash build-trunet-release.sh <core> <TAM package> <UTComp package> <TAMv45_Alpha.u>
#     e.g. (server, as root)  BUILD_DIR=/srv/ut-build-trunet16 TUS_OUT=/srv/ut-netbench-tru16/System \
#            bash build-trunet-release.sh TRUnet_v16 TRUTAM_v20 TRUUTComp_v20 /srv/ut-build-thirdparty/System/TAMv45_Alpha.u
#     local test build: UT_HOME=<UT2004> BUILD_DIR=<new dir> TUS_OUT=<new dir> RUN_USER= COMPIMPORT_DIR=<dir> ...
#
# UT_HOME (default /opt/ut2004), BUILD_DIR, RUN_USER, COMPIMPORT_DIR and TAG (default V34) go to build-fork.sh;
# TUS_OUT is the bundle's output (mod/tus-hexednet/build.sh OUTPUT_DIR). BUILD_DIR is wiped by build-fork.sh first.
# The core comes from UT_HOME/System when it is deployed there (its .uz2 from System or REDIRECT_DIR, default
# /var/www/ut2004-redirect), else from trunet/dist (built here once if missing).
set -euo pipefail
CORE="${1:?core package, e.g. TRUnet_v16}"; P3="${2:?TAM package}"; PU="${3:?UTComp package}"; TAM="${4:?TAMv45_Alpha.u}"
UT_HOME="${UT_HOME:-/opt/ut2004}"
B="${BUILD_DIR:-/srv/ut-build-mod}"
OUT="${TUS_OUT:?TUS_OUT: output directory of the TUS bundle}"
HERE="$(cd "$(dirname "$0")" && pwd)"
[[ "$CORE" =~ ^TRUnet_[tv][0-9]+$ ]] || { echo "core: TRUnet_tN or TRUnet_vN" >&2; exit 1; }
DIST="$HERE/trunet/dist"

# 1. the core, once
if [[ -f "$UT_HOME/System/$CORE.u" ]]; then
  if [[ -f "$DIST/$CORE.u" ]] && ! cmp -s "$DIST/$CORE.u" "$UT_HOME/System/$CORE.u"; then
    echo "$CORE.u in $UT_HOME/System differs from $DIST: a deployed core keeps its file, use a new name." >&2; exit 1
  fi
  mkdir -p "$DIST"
  cp "$UT_HOME/System/$CORE.u" "$DIST/"
  # deploy-fork.sh puts the compressed core on the redirect, not in System
  for z in "$UT_HOME/System/$CORE.u.uz2" "${REDIRECT_DIR:-/var/www/ut2004-redirect}/$CORE.u.uz2"; do
    [[ -f "$z" ]] && { cp "$z" "$DIST/"; break; }
  done
  echo "core: $CORE from $UT_HOME/System"
elif [[ ! -f "$DIST/$CORE.u" ]]; then
  UT2004_HOME="$UT_HOME" bash "$HERE/trunet/build.sh" "$CORE"
else
  echo "core: $CORE from $DIST"
fi
[[ -f "$DIST/$CORE.u.uz2" ]] || { echo "Missing $DIST/$CORE.u.uz2" >&2; exit 1; }

# 2. the fork against it
BUILD_DIR="$B" UT_HOME="$UT_HOME" bash "$HERE/build-fork.sh" "${TAG:-V34}" "$P3" "$PU" "$CORE"

# 3. the TUS bundle against the same file (its build refuses to build a missing release core itself)
TRUNET_PACKAGE="$CORE" OUTPUT_DIR="$OUT" UT2004_HOME="$UT_HOME" bash "$HERE/tus-hexednet/build.sh" "$TAM"

# 4. one core everywhere, and both hosts import it
want=$(sha256sum < "$DIST/$CORE.u" | cut -d' ' -f1)
for f in "$B/System/$CORE.u" "$OUT/$CORE.u"; do
  [[ "$(sha256sum < "$f" | cut -d' ' -f1)" == "$want" ]] || { echo "$f is not the core that was built ($want)" >&2; exit 1; }
done
for f in "$B/System/$PU.u" "$OUT/TUSNetSelect.u"; do
  grep -aq "$CORE" "$f" || { echo "$f does not import $CORE" >&2; exit 1; }
done
echo "release $CORE sha256 $want"
sha256sum "$DIST/$CORE.u" "$B/System/$CORE.u" "$B/System/$PU.u" "$B/System/$P3.u" \
  "$OUT/$CORE.u" "$OUT/TUSNetSelect.u" "$OUT/TUSHexedNET.u"
