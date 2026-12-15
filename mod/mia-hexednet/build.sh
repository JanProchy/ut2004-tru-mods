#!/usr/bin/env bash
#
# Compiles MariosK145/HexedNET (hit-registration-timing branch; standalone-restoration builds the same way) with MiA's server config
# on the server as root in /srv/ut-build-mia-hexednet; does not touch /opt/ut2004.
#
#   bash build.sh <HexedNET checkout dir> [package]
#   e.g. bash build.sh /tmp/mia-hexednet-src MiAHexedNET
#
# Inline-expands #include Classes\Include\*.uci (Windows paths used by UMake/UCPP),
# isolates the config file to config(<package>), and bakes MiA's server settings into
# MutHexedNET defaultproperties.

set -euo pipefail
SRC="$1"; P="${2:-MiAHexedNET}"
B="${BUILD_DIR:-/srv/ut-build-mia-hexednet}"
[[ $EUID -eq 0 ]] || { echo "Run as root." >&2; exit 1; }
[[ "$P" =~ ^[A-Za-z][A-Za-z0-9_]*$ ]] || { echo "Invalid package name." >&2; exit 1; }
[[ -f "$SRC/Classes/MutHexedNET.uc" ]] || { echo "Missing $SRC/Classes/MutHexedNET.uc." >&2; exit 1; }

rm -rf "$B"; install -d "$B"
cp -a /opt/ut2004/System "$B/System"
for d in Textures Sounds StaticMeshes Animations Music Maps; do
  if [[ -e /opt/ut2004/$d ]]; then ln -s /opt/ut2004/$d "$B/$d"; fi
done
rm -f "$B/System/$P".*
install -d "$B/$P"
cp -a "$SRC/Classes" "$B/$P/"

python3 -I - "$B/$P/Classes" "$P" <<'PY'
import pathlib, re, sys

clsdir = pathlib.Path(sys.argv[1])
pkg = sys.argv[2]
incdir = clsdir / "Include"

# 1. Inline #include Classes\Include\*.uci
inc_re = re.compile(r'^[ \t]*#include[ \t]+Classes[\\/]Include[\\/]([^\s]+)[ \t]*$', re.M)
for uc in sorted(clsdir.glob("*.uc")):
    text = uc.read_text(encoding="latin-1")
    if "#include" in text:
        def repl(m):
            f = incdir / m.group(1)
            if not f.is_file():
                raise SystemExit(f"Missing include {f} referenced by {uc.name}")
            return f.read_text(encoding="latin-1")
        text = inc_re.sub(repl, text)
        uc.write_text(text, encoding="latin-1")

# 2. Isolate config file and bake MiA's server settings into MutHexedNET.uc defaultproperties
mut = clsdir / "MutHexedNET.uc"
text = mut.read_text(encoding="latin-1")
text, n = re.subn(r'config\s*\(\s*HexedNET\s*\)', f'config({pkg})', text, count=1)
if n != 1:
    raise SystemExit("Failed to rewrite config(HexedNET) in MutHexedNET.uc")

mia_cfg = {
    "PingFrequency": "2.0",
    "LagCompensationLimit": "300",
    "ProjectileCompensationLimit": "75",
    "MaxCollisionCheckRate": "200",
    "LocationErrorTolerance": "36",
    "AngleErrorTolerance": "-0.5",
    "bForceStartFireRPCs": "true",
    "bClientSideCollisions": "true",
    "PingSpikeTolerance": "45",
    "bRubberbandingFix": "false",
    "bLinkMeshes": "true",
}
for k, v in mia_cfg.items():
    text, cnt = re.subn(rf'^([ \t]*{k}=)[^\r\n]+', rf'\g<1>{v}', text, count=1, flags=re.M)
    if cnt != 1:
        raise SystemExit(f"Failed to set {k}={v} in MutHexedNET.uc")

mut.write_text(text, encoding="latin-1")
print(f"Prepared {pkg} with MiA config in {clsdir}")
PY

python3 -I - "$B/System/Default.ini" "$B/System/make.ini" "$P" <<'PY'
import sys
src, dst, *pkgs = sys.argv[1:]
lines = open(src, encoding="latin-1").read().split("\n")
sec, last, have = None, None, set()
for i, l in enumerate(lines):
    s = l.strip()
    if s.startswith("["): sec = s
    if sec == "[Editor.EditorEngine]" and s.startswith("EditPackages="):
        last = i; have.add(s.split("=", 1)[1])
if "UTClassic" not in have:  # HxNet_ClassicSniperRifle
    pkgs.insert(0, "UTClassic")
lines[last + 1:last + 1] = [f"EditPackages={p}" for p in pkgs]
open(dst, "w", encoding="latin-1").write("\n".join(lines))
PY

chown -R ut2004:ut2004 "$B"
cd "$B/System"
set +e
runuser -u ut2004 -- env HOME="$B" ./ucc-bin make -ini=make.ini -nohomedir > "$B/make.log" 2>&1
rc=$?
set -e
grep -aE "Error|Warning|Success|Failure|aborted" "$B/make.log" | grep -v "^Warning: Failed to load" | tail -40
[[ $rc -eq 0 && -f "$B/System/$P.u" ]] || { echo "BUILD FAILED (rc=$rc), log: $B/make.log" >&2; exit 1; }
runuser -u ut2004 -- env HOME="$B" ./ucc-bin compress "$P.u" -nohomedir >/dev/null 2>&1 || true
runuser -u ut2004 -- env HOME="$B" ./ucc-bin dumpint "$P.u" -nohomedir >/dev/null 2>&1 || true
ls -la "$B/System/$P".*
sha256sum "$B/System/$P.u"
