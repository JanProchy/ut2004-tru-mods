#!/usr/bin/env python3
"""Generate a standalone NewNet package from ukpiglet/3SPNv3225PIG sources.

    python3 port.py <3SPNv3225PIG checkout> <out dir> <package name>

Writes <out dir>/<package>/Classes/*.uc: every NewNet_*.uc from the 3SPN checkout
(except NewNet_ShieldGun, which is an armor tweak, not netcode) with the 3SPN glue
replaced, plus NewNetMut.uc from this directory. Fails on any leftover 3SPN reference.
"""
import pathlib
import re
import subprocess
import sys

SRC_PKG = "3SPNv3225PIG"
SKIP = {"NewNet_ShieldGun"}

# 3SPN WeaponFire_* / Freon_* bases only add Misc_PRI accuracy stats or Freon thaw effects.
BASES = {
    "WeaponFire_Lightning": "SniperFire",
    "WeaponFire_Assault": "AssaultFire",
    "WeaponFire_AssaultAlt": "AssaultGrenade",
    "WeaponFire_Bio": "BioFire",
    "WeaponFire_BioAlt": "BioChargedFire",
    "WeaponFire_Flak": "FlakFire",
    "WeaponFire_FlakAlt": "FlakAltFire",
    "WeaponFire_Link": "LinkFire",
    "WeaponFire_LinkAlt": "LinkAltFire",
    "WeaponFire_Mini": "MinigunFire",
    "WeaponFire_MiniAlt": "MinigunAltFire",
    "WeaponFire_Rocket": "RocketFire",
    "WeaponFire_RocketAlt": "RocketMultiFire",
    "WeaponFire_Shock": "ShockBeamFire",
    "WeaponFire_ShockAlt": "ShockProjFire",
    "WeaponFire_ShockCombo": "ShockProjectile",
    "Freon_BioGlob": "BioGlob",
}

LEFTOVER = re.compile(r"\b(Misc_\w+|Team_GameBase|TAM_\w+|Freon_\w+|WeaponFire_\w+|DamType_\w+|" + SRC_PKG + r")\b")


def port(text: str, pkg: str) -> str:
    # 3SPN per-player stats hook: if(Team_GameBase(Level.Game)!=None && <MP>!=None)\n <MP>.NotifyServerStartFire(...);
    text = re.sub(r"[ \t]*if\s*\(\s*Team_GameBase\(Level\.Game\)\s*!=\s*None[^\n]*\n[^\n]*NotifyServerStartFire\([^\n]*\n", "", text)
    text = re.sub(r"[ \t]*local\s+Misc_(?:BaseGRI|Player)\s+\w+\s*;[^\n]*\n", "", text)
    text = re.sub(r"[ \t]*(?:BGRI|BRGI)\s*=\s*Misc_BaseGRI\(Level\.GRI\)\s*;[^\n]*\n", "", text)
    text = re.sub(r"[ \t]*MP\s*=\s*Misc_Player\(Instigator\.Controller\)\s*;[^\n]*\n", "", text)
    # NewNetExp settings: GRI (replicated) -> NewNetMut defaults (synced from the replicated mutator)
    text = re.sub(r"(?:\bBGRI|\bBRGI|Misc_BaseGRI\(Level\.GRI\))\.(NewNetExp\w*)", r"class'NewNetMut'.default.\1", text)
    text = text.replace("class'Misc_Player'.static.UseNewNet()", "class'NewNetMut'.static.UseNewNet()")
    text = text.replace("class'Misc_Player'.default.bEnableEnhancedNetCode", "class'NewNetMut'.static.UseNewNet()")
    text = re.sub(r"\bTAM_Mutator\b", "NewNetMut", text)
    for old, new in BASES.items():
        text = re.sub(rf"\b{old}\b", new, text)
    text = re.sub(rf"\b{SRC_PKG}\.", f"{pkg}.", text)
    return text


def main() -> None:
    src, out, pkg = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", pkg):
        sys.exit(f"invalid package name: {pkg}")
    rev = subprocess.run(["git", "-C", str(src), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "unknown"
    classes = out / pkg / "Classes"
    classes.mkdir(parents=True, exist_ok=True)
    errors = []
    files = sorted((src / "Classes").glob("NewNet_*.uc"))
    for f in files:
        if f.stem in SKIP:
            continue
        text = port(f.read_text(encoding="latin-1"), pkg)
        code = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
        for m in LEFTOVER.finditer(code):
            errors.append(f"{f.name}: leftover {m.group(0)}")
        (classes / f.name).write_text(text, encoding="latin-1")
    mut = (pathlib.Path(__file__).parent / "NewNetMut.uc").read_text(encoding="utf-8")
    (classes / "NewNetMut.uc").write_text(mut.replace("@PKG@", pkg).replace("@REV@", rev), encoding="latin-1")
    if errors:
        sys.exit("\n".join(errors))
    print(f"{pkg}: {len(list(classes.glob('*.uc')))} classes from {SRC_PKG}@{rev} -> {classes}")


if __name__ == "__main__":
    main()
