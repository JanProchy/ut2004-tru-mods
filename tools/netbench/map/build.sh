#!/usr/bin/env bash
# Builds DM-NetBench3.ut2 from make_t3d.py on Linux, without UnrealEd's window: the engine's editor library runs the
# editor's own commands (import, rebuild, paths, save) through ued_shim.cpp. No lighting: the bench clients draw nothing.
#   bash build.sh OUT.ut2          UT=<UT2004 client directory, default ~/ut2004-client>; needs uv (compiler: ziglang)
# DM-NetBench.ut2 is never rebuilt: every std2 result was measured on that file. The same holds for DM-NetBench2.ut2 (its
# generator is in commit 6e99873), and for DM-NetBench3.ut2 once results exist; a changed room is a new map name.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; UT="$(realpath "${UT:-$HOME/ut2004-client}")"
OUT="$(realpath -m "${1:?output .ut2}")"
W="$(mktemp -d "${TMPDIR:-/tmp}/nbmap.XXXXXX")"; trap 'rm -rf -- "$W"' EXIT
mkdir "$W/Maps" "$W/System"
for d in Textures Sounds StaticMeshes Animations Music; do ln -s "$UT/$d" "$W/$d"; done
ln -s "$UT"/System/* "$W/System/"
rm -f "$W/System/"*.log "$W/System/UT2004.ini" "$W/System/User.ini"
sed -e 's/^RenderDevice=.*/RenderDevice=Engine.NullRenderDevice/' -e 's/^ViewportManager=.*/ViewportManager=SDLDrv.SDLClient/' \
    -e 's/^UseSound=.*/UseSound=False/' "$UT/System/Default.ini" > "$W/System/UT2004.ini"
cp -L "$UT/System/DefUser.ini" "$W/System/User.ini"
rm "$W/System/ucc-bin"; cp -L "$UT/System/ucc-bin" "$W/System/ucc-bin"
python3 -I "$HERE/make_t3d.py" --ride "$W/Maps/nb3.t3d" "$W/Maps/LiftBox.t3d"
uv run -q --with ziglang python -m ziglang c++ -target x86_64-linux-gnu -shared -fPIC -O1 -Wl,-z,lazy \
  -Wl,--allow-shlib-undefined -o "$W/shim.so" "$HERE/ued_shim.cpp"
cat > "$W/cmds" <<'C'
MAP NEW
STATICMESH IMPORT FILE=../Maps/LiftBox.t3d PACKAGE=MyLevel NAME=LiftBox
MAP IMPORTADD FILE=../Maps/nb3.t3d
MAP REBUILD
BSP REBUILD
PATHS DEFINE
MAP SAVE FILE=../Maps/DM-NetBench3.ut2
MAP EXPORT FILE=../Maps/out.t3d
C
cd "$W/System"
timeout -k 5 100 env HOME="$W" UED_CMDS="$W/cmds" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy LD_PRELOAD="$W/shim.so" \
  ./ucc-bin editor.mapconvert a b -nohomedir log=ued.log > "$W/out" 2>&1 || { tail -40 "$W/out" >&2; exit 1; }
[[ -s "$W/Maps/DM-NetBench3.ut2" ]] || { tail -40 "$W/out" >&2; exit 1; }
cp "$W/Maps/DM-NetBench3.ut2" "$OUT"; ls -l "$OUT"
[[ -z "${T3D:-}" ]] || cp "$W/Maps/out.t3d" "$T3D"   # what the editor made of it, to check
