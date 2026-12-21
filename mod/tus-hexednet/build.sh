#!/usr/bin/env bash
# Builds three packages into dist/:
#   TUSHexedNET.u   HexedNET at the commit in upstream.rev, plus patches/*.patch
#   TUSTruNet.u     standalone netcode from WSUTComp V34 and TRUnet v15 patches
#   TUSNetSelect.u  the menu bridge compiled against TAM and both cores
# Usage: UT2004_HOME=/path/to/UT2004 ./build.sh /path/to/TAMv45_Alpha.u
# Needs Linux, Git, Python 3 and a clean UT2004 (OldUnreal 3374) with System/ucc-bin.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?Set UT2004_HOME to a Linux UT2004 installation}")
tam=$(realpath "${1:?Pass TAMv45_Alpha.u (or its cache .uxx file)}")
cd "$(dirname "$0")"
here=$PWD
destination=$(realpath -m "${OUTPUT_DIR:-$here/dist}")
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
out=$work/release

# HexedNET source: the pinned commit, from GitHub or from a local clone in HEXEDNET_REPO.
repo=${HEXEDNET_REPO:-$work/upstream}
if [[ ! -v HEXEDNET_REPO ]]; then
    git init -q "$repo"
    git -C "$repo" fetch -q --depth=1 https://github.com/MariosK145/HexedNET.git "$rev"
fi
mkdir -p "$work/TUSHexedNET" "$work/TUSNetSelect/Classes" "$out"
git -C "$repo" archive --format=tar.gz "$rev" Classes LICENSE > "$work/HexedNET.tar.gz"
tar -xzf "$work/HexedNET.tar.gz" -C "$work/TUSHexedNET"
# A patch that no longer applies stops the build: upstream changed that code, review the patch.
# Its own repository: inside another checkout (TMPDIR in a work tree) git apply would skip the files silently.
git init -q "$work/TUSHexedNET"
for patch in patches/*.patch; do
    git -C "$work/TUSHexedNET" apply --verbose "$here/$patch"
done
cp selector/*.uc "$work/TUSNetSelect/Classes/"
wsrev=$(cat trunet/upstream.rev)
[[ $wsrev =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid WSUTComp revision' >&2; exit 1; }
wsrepo=${WSUTCOMP_REPO:-$work/wsrepo}
if [[ ! -v WSUTCOMP_REPO ]]; then
    git init -q "$wsrepo"
    git -C "$wsrepo" fetch -q --depth=1 https://github.com/zenakuten/WSUTComp.git "$wsrev"
fi
mkdir "$work/ws"
git -C "$wsrepo" archive --format=tar.gz "$wsrev" Classes LICENSE > "$out/WSUTComp.tar.gz"
tar -xzf "$out/WSUTComp.tar.gz" -C "$work/ws"
git init -q "$work/ws"
patchdir=$here/../patches/wsutcomp
if [[ -d $here/wsutcomp ]]; then
    patchdir=$here/wsutcomp
fi
mkdir "$out/wsutcomp"
for patch in "$patchdir"/000{2,9}-*.patch; do
    git -C "$work/ws" apply --whitespace=nowarn "$patch"
    cp "$patch" "$out/wsutcomp/"
done
python3 -I trunet/port.py "$work"

cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
cd "$work/System"
rm -f TUSHexedNET.* TUSNetSelect.* TUSTruNet.*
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

# Compile each core in isolation. TAM exports types with the same names.
ini = [line for line in Path('UT2004.ini').read_text('latin1').splitlines()
       if line not in ('EditPackages=TUSHexedNET', 'EditPackages=TUSNetSelect', 'EditPackages=TAMv45_Alpha', 'EditPackages=TUSTruNet')]
last = max(i for i, line in enumerate(ini) if line.startswith('EditPackages='))
classic = [] if 'EditPackages=UTClassic' in ini else ['EditPackages=UTClassic']
for name, packages in (('core.ini', classic + ['EditPackages=TUSHexedNET']),
                       ('tru.ini', classic + ['EditPackages=TUSTruNet']),
                       ('bridge.ini', classic + ['EditPackages=TAMv45_Alpha', 'EditPackages=TUSHexedNET',
                                                 'EditPackages=TUSTruNet', 'EditPackages=TUSNetSelect'])):
    Path(name).write_text('\n'.join(ini[:last + 1] + packages + ini[last + 1:]) + '\n', 'latin1')
PY
export HOME="$work"
for step in core tru bridge; do
    ./ucc-bin make -ini=$step.ini -nohomedir > ../$step.log 2>&1 || { tail -50 ../$step.log; exit 1; }
    grep -a 'Success - 0 error(s), 0 warning(s)' ../$step.log || { grep -a 'Warning\|Error' ../$step.log; exit 1; }
done
if grep -aq TAMv45_Alpha TUSHexedNET.u; then echo 'TUSHexedNET.u must not depend on TAM' >&2; exit 1; fi
if grep -aEq 'TAMv45_Alpha|TUSHexedNET|TUSNetSelect' TUSTruNet.u; then echo 'Unexpected TRUnet dependency' >&2; exit 1; fi
for package in TUSHexedNET TUSTruNet TUSNetSelect; do
    ./ucc-bin compress "$package.u" -nohomedir > /dev/null
    test -s "$package.u.uz2"
    cp "$package.u" "$package.u.uz2" "$out/"
done
cp TUSNetSelect.ucl "$out/"

# Include both upstream sources, their licenses and the actual generated classes.
cp ../TUSHexedNET/LICENSE ../HexedNET.tar.gz "$here/TUSHexedNET.ini" "$out/"
tar -czf "$out/generated.tar.gz" -C "$work" TUSTruNet/Classes TUSNetSelect/Classes
cd "$here"
tar -czf "$out/TUSHexedNET.tar.gz" README.md NETBENCH.md build.sh upstream.rev patches selector test trunet \
    -C "$out" LICENSE HexedNET.tar.gz WSUTComp.tar.gz generated.tar.gz wsutcomp TUSHexedNET.ini \
    TUSTruNet.u TUSTruNet.u.uz2 \
    TUSHexedNET.u TUSHexedNET.u.uz2 TUSNetSelect.u TUSNetSelect.u.uz2 TUSNetSelect.ucl
mkdir -p "$destination"
cp "$out"/*.{gz,ini,u,ucl,uz2} "$out/LICENSE" "$destination/"
sha256sum "$destination"/{TUSHexedNET,TUSTruNet,TUSNetSelect}.u
