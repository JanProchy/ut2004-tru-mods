#!/usr/bin/env bash
# Builds both packages into dist/:
#   TUSHexedNET.u   HexedNET at the commit in upstream.rev, plus patches/*.patch
#   TUSNetSelect.u  the menu bridge in selector/, compiled against TAM and TUSHexedNET
# Usage: UT2004_HOME=/path/to/UT2004 ./build.sh /path/to/TAMv45_Alpha.u
# Needs Linux, Git, Python 3 and a clean UT2004 (OldUnreal 3374) with System/ucc-bin.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?Set UT2004_HOME to a Linux UT2004 installation}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u (or its cache .uxx file)}")
cd "$(dirname "$0")"
here=$PWD
out=$(realpath -m "${OUTPUT_DIR:-$here/dist}")
rev=$(cat upstream.rev)
[[ $rev =~ ^[0-9a-f]{40}$ ]] || { echo 'upstream.rev must hold one full commit id' >&2; exit 1; }

# The bridge reaches into TAM's menu and pawn classes: build only against the TAM it was tested with.
tam_sha=1583dbc86d5255ed7813f3d0876cd792146840df2046acb68b2f6efe41f7c786
[[ $(sha256sum "$tam" | cut -d' ' -f1) == "$tam_sha" ]] || {
    echo 'Another TAM build. Check selector/ against it, run test/menu.sh, then update tam_sha.' >&2
    exit 1
}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# HexedNET source: the pinned commit, from GitHub or from a local clone in HEXEDNET_REPO.
repo=${HEXEDNET_REPO:-$work/upstream}
if [[ ! -v HEXEDNET_REPO ]]; then
    git init -q "$repo"
    git -C "$repo" fetch -q --depth=1 https://github.com/MariosK145/HexedNET.git "$rev"
fi
# The release is put together in $stage and copied to dist/ only when every step worked.
stage=$work/dist
mkdir -p "$work/TUSHexedNET" "$work/TUSNetSelect/Classes" "$stage"
git -C "$repo" archive --format=tar.gz "$rev" Classes LICENSE > "$work/HexedNET.tar.gz"
tar -xzf "$work/HexedNET.tar.gz" -C "$work/TUSHexedNET"
# A patch that no longer applies stops the build: upstream changed that code, review the patch.
# Its own repository: inside another checkout (TMPDIR in a work tree) git apply would skip the files silently.
git init -q "$work/TUSHexedNET"
for patch in patches/*.patch; do
    git -C "$work/TUSHexedNET" apply --verbose "$here/$patch"
done
cp selector/*.uc "$work/TUSNetSelect/Classes/"

cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
cd "$work/System"
rm -f TUSHexedNET.* TUSNetSelect.*
cp "$tam" TAMv45_Alpha.u
python3 -I - <<'PY'
from pathlib import Path
import re

# UCC on Linux cannot follow HexedNET's Windows include paths: paste the includes in.
classes = Path('../TUSHexedNET/Classes')
for path in classes.glob('*.uc'):
    src = path.read_text('latin1')
    src = re.sub(r'(?m)^[ \t]*#include[ \t]+Classes[\\/]Include[\\/]([\w.]+)[ \t]*$',
                 lambda m: (classes / 'Include' / m[1]).read_text('latin1'), src)
    if '#include' in src:
        raise SystemExit(f'Unresolved include in {path}')
    path.write_text(src, 'latin1')

# Two inis: HexedNET must compile without TAM loaded. TAM has types of the same name
# (PawnHistoryElement), and UCC would bind HexedNET's code to them.
ini = [line for line in Path('UT2004.ini').read_text('latin1').splitlines()
       if line not in ('EditPackages=TUSHexedNET', 'EditPackages=TUSNetSelect', 'EditPackages=TAMv45_Alpha')]
last = max(i for i, line in enumerate(ini) if line.startswith('EditPackages='))
classic = [] if 'EditPackages=UTClassic' in ini else ['EditPackages=UTClassic']
for name, packages in (('core.ini', classic + ['EditPackages=TUSHexedNET']),
                       ('bridge.ini', classic + ['EditPackages=TAMv45_Alpha', 'EditPackages=TUSHexedNET',
                                                 'EditPackages=TUSNetSelect'])):
    Path(name).write_text('\n'.join(ini[:last + 1] + packages + ini[last + 1:]) + '\n', 'latin1')
PY
export HOME="$work"
for step in core bridge; do
    ./ucc-bin make -ini=$step.ini -nohomedir > ../$step.log 2>&1 || { tail -50 ../$step.log; exit 1; }
    grep -a 'Success - 0 error(s), 0 warning(s)' ../$step.log || { grep -a 'Warning\|Error' ../$step.log; exit 1; }
done
if grep -aq TAMv45_Alpha TUSHexedNET.u; then echo 'TUSHexedNET.u must not depend on TAM' >&2; exit 1; fi
for package in TUSHexedNET TUSNetSelect; do
    ./ucc-bin compress "$package.u" -nohomedir > /dev/null
    test -s "$package.u.uz2"
    cp "$package.u" "$package.u.uz2" "$stage/"
done
cp TUSNetSelect.ucl "$stage/"

# GPLv3: the binary travels with HexedNET's source, its license and everything needed to rebuild it.
cp ../TUSHexedNET/LICENSE ../HexedNET.tar.gz "$here/TUSHexedNET.ini" "$stage/"
cd "$here"
tar -czf "$stage/TUSHexedNET.tar.gz" README.md NETBENCH.md build.sh upstream.rev patches selector test \
    -C "$stage" LICENSE HexedNET.tar.gz TUSHexedNET.ini \
    TUSHexedNET.u TUSHexedNET.u.uz2 TUSNetSelect.u TUSNetSelect.u.uz2 TUSNetSelect.ucl
mkdir -p "$out"
cp "$stage"/* "$out/"
sha256sum "$out"/TUSHexedNET.u "$out"/TUSNetSelect.u
