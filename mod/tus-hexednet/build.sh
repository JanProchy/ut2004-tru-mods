#!/usr/bin/env bash
# Builds two packages into dist/ and adds the TRUnet core from ../trunet:
#   TUSHexedNET.u   HexedNET at the commit in upstream.rev, plus patches/*.patch
#   TUSNetSelect.u  the menu bridge compiled against TAM and both cores
#   TRUnet.u        the shared core (TRUNET_PACKAGE names a versioned build)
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
python3 -I stats-hooks.py "$work/TUSHexedNET/Classes"

# The TRUnet core is built once in ../trunet and reused: every bundle ships the same file.
core=${TRUNET_PACKAGE:-TRUnet}
# A release core (TRUnet_vN) is built once (../trunet/build.sh) and never again here: a second build of the same name
# gets another GUID and would not load next to the fork's copy. Copy the released .u and .u.uz2 to ../trunet/dist.
if [[ ! -s ../trunet/dist/$core.u && $core =~ ^TRUnet_v[0-9]+$ ]]; then
    echo "Missing ../trunet/dist/$core.u: build the release once with ../trunet/build.sh $core, or copy that file here." >&2
    exit 1
fi
# The unversioned development core is rebuilt every time: a copy left in dist/ from older sources would not match.
if [[ $core == TRUnet || ! -s ../trunet/dist/$core.u ]]; then
    OUTPUT_DIR="$here/../trunet/dist" ../trunet/build.sh "$core" > /dev/null
fi
[[ $core == TRUnet ]] || sed -i -E "s/\\bTRUnet\\./$core./g" "$work"/TUSNetSelect/Classes/*.uc

cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
cd "$work/System"
rm -f TUSHexedNET.* TUSNetSelect.*
cp "$here/../trunet/dist/$core.u" "$here/../trunet/dist/$core.u.uz2" .
cp "$tam" TAMv45_Alpha.u
python3 -I - "$core" <<'PY'
from pathlib import Path
import re
import sys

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
       if line not in ('EditPackages=TUSHexedNET', 'EditPackages=TUSNetSelect', 'EditPackages=TAMv45_Alpha')]
last = max(i for i, line in enumerate(ini) if line.startswith('EditPackages='))
classic = [] if 'EditPackages=UTClassic' in ini else ['EditPackages=UTClassic']
for name, packages in (('core.ini', classic + ['EditPackages=TUSHexedNET']),
                       ('bridge.ini', classic + ['EditPackages=TAMv45_Alpha', 'EditPackages=TUSHexedNET',
                                                 'EditPackages=' + sys.argv[1], 'EditPackages=TUSNetSelect'])):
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
    cp "$package.u" "$package.u.uz2" "$out/"
done
cp TUSNetSelect.ucl "$out/"

cp "$core.u" "$core.u.uz2" "$out/"

# Sources and licenses of everything in the bundle.
cp ../TUSHexedNET/LICENSE ../HexedNET.tar.gz "$here/TUSHexedNET.ini" "$out/"
tar -czf "$out/generated.tar.gz" -C "$work" TUSHexedNET/Classes TUSNetSelect/Classes
cd "$here"
tar -czf "$out/TUSHexedNET.tar.gz" README.md NETBENCH.md build.sh stats-hooks.py upstream.rev patches selector --exclude=test/shots test \
    -C "$here/.." trunet/Classes trunet/Textures trunet/LICENSE trunet/README.md trunet/build.sh \
    -C "$out" LICENSE HexedNET.tar.gz generated.tar.gz TUSHexedNET.ini \
    "$core.u" "$core.u.uz2" \
    TUSHexedNET.u TUSHexedNET.u.uz2 TUSNetSelect.u TUSNetSelect.u.uz2 TUSNetSelect.ucl
mkdir -p "$destination"
cp "$out"/*.{gz,ini,u,ucl,uz2} "$out/LICENSE" "$destination/"
sha256sum "$destination"/{TUSHexedNET,$core,TUSNetSelect}.u
