#!/usr/bin/env bash
# Builds the TRUnet core package from Classes/ into dist/.
# Usage: UT2004_HOME=/path/to/UT2004 ./build.sh [PackageName]
# The package depends on stock UT2004 only. Test builds use TRUnet_tN, releases TRUnet_vN.
# Needs Linux and a clean UT2004 (OldUnreal 3374) with System/ucc-bin.
set -euo pipefail
ut=$(realpath "${UT2004_HOME:?Set UT2004_HOME to a Linux UT2004 installation}")
name=${1:-TRUnet}
[[ $name =~ ^TRUnet(_[tv][0-9]+)?$ ]] || { echo 'Package name must be TRUnet, TRUnet_tN or TRUnet_vN' >&2; exit 1; }
cd "$(dirname "$0")"
here=$PWD
destination=$(realpath -m "${OUTPUT_DIR:-$here/dist}")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir "$work/$name"
cp -r Classes Textures "$work/$name/"
cp -a "$ut/System" "$work/"
for dir in Textures Sounds StaticMeshes Animations Music Maps; do
    ln -s "$ut/$dir" "$work/$dir"
done
cd "$work/System"
rm -f "$name".*
python3 -I - "$name" <<'PY'
from pathlib import Path
import sys

ini = Path('UT2004.ini').read_text('latin1').splitlines()
last = max(i for i, line in enumerate(ini) if line.startswith('EditPackages='))
add = [] if 'EditPackages=UTClassic' in ini else ['EditPackages=UTClassic']
add.append('EditPackages=' + sys.argv[1])
Path('core.ini').write_text('\n'.join(ini[:last + 1] + add + ini[last + 1:]) + '\n', 'latin1')
PY
export HOME="$work"
./ucc-bin make -ini=core.ini -nohomedir > ../core.log 2>&1 || { tail -50 ../core.log; exit 1; }
grep -a 'Success - 0 error(s), 0 warning(s)' ../core.log || { grep -a 'Warning\|Error' ../core.log; exit 1; }
# Clients need the bytecode only; the source text was most of the file and ships in the source archive.
./ucc-bin editor.stripsource "$name.u" -nohomedir > ../strip.log 2>&1 || { tail -20 ../strip.log; exit 1; }
grep -aq 'Success - 0 error(s)' ../strip.log || { tail -20 ../strip.log; exit 1; }
# The core must load next to any game type: no reference to a host package.
if grep -aEq 'TAMv45_Alpha|WSUTComp\.|TRUUTComp|TRUTAM|TUSHexedNET|TUSNetSelect' "$name.u"; then echo 'Unexpected dependency in the core' >&2; exit 1; fi
./ucc-bin compress "$name.u" -nohomedir > /dev/null
test -s "$name.u.uz2"
mkdir -p "$destination"
cp "$name.u" "$name.u.uz2" "$destination/"
tar -czf "$destination/$name-source.tar.gz" -C "$here" Classes Textures LICENSE README.md build.sh
sha256sum "$destination/$name.u"
