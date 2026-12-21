"""One-off: build the TRUnet core classes from the patched TRUUTComp fork tree.

Every class the netcode classes inherit from or spawn moves into the core. What they
used from UTComp goes through TruSettings, TruServerInfo and TruHistory instead.
"""
from pathlib import Path
import re
import sys

fork = Path(sys.argv[1])          # patched WSUTComp Classes
out = Path(sys.argv[2])           # mod/trunet/Classes
moveset = Path(sys.argv[3]).read_text().split()

CALL = r'\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)'      # balanced parentheses, three levels


def section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i + len(start))]


def clean_source(text):
    text = re.sub(r'/\*\s*(?:if\s*\(|for\s*\(|NewNet_SniperFire\(|unreliable if\b).*?\*/', '', text, flags=re.S)
    statement = r'(?:var |local |return\b|\w+[.(\[]|\w+ *\+?=).*;.*'
    text = re.sub(rf'(?im)^[ \t]*//[ \t]*(?:if *\(.*\)|{statement})[ \t]*\n', '', text)
    text = '\n'.join(line.rstrip() for line in text.splitlines())
    return re.sub(r'\n{3,}', '\n\n', text.strip()) + '\n'


def host(name, text):
    text = text.replace('\r', '')
    # statistics
    last = [None]

    def pri(m):
        last[0] = m[1]
        return f"uPRI=class'TruHistory'.static.For({m[1]});"
    lines = []
    for line in text.split('\n'):
        line = re.sub(r"uPRI\s*=\s*class'UTComp_Util'\.static\.GetUTCompPRIFor(" + CALL + r");",
                      lambda m: pri([None, m[1][1:-1]]), line)
        m = re.search(r'uPRI\.NormalWepStats(Prim|Alt)\[(\d+)\]\s*([+-])=\s*(\w+);', line)
        if m:
            amount = m[4] if m[3] == '+' else '-' + m[4]
            line = line[:m.start()] + f"uPRI.CountShot({last[0]}, {str(m[1] == 'Alt').lower()}, {m[2]}, {amount});" + line[m.end():]
        lines.append(line)
    text = '\n'.join(lines)
    text = re.sub(r'\bUTComp_PRI(\s+uPRI\b)', r'TruHistory\1', text)

    # awards, aim, muzzle
    text = re.sub(r'BS_xPlayer(' + CALL + r')\.ClientReceiveAward\(',
                  lambda m: f"class'TruHistory'.static.Award({m[1][1:-1]}, ", text)
    text = re.sub(r'\b(\w+)\.Adjust3pAim\(', r"class'TruHistory'.static.Adjust3pAim(\1, ", text)
    text = text.replace('UTComp_xPawn(Instigator) != None && UTComp_xPawn(Instigator).bHasMuzzleTip',
                        "class'TruHistory'.static.MuzzleTip(Instigator, MuzzleTipLocation)")
    text = text.replace('SetLocation(UTComp_xPawn(Instigator).LastMuzzleTip);', 'SetLocation(MuzzleTipLocation);')

    # settings
    text = re.sub(r'BS_xPlayer' + CALL + r'\.UseNewNet\(\)', "class'TruSettings'.static.UseNewNet()", text)
    text = re.sub(r'(?:BS_xPlayer' + CALL + r'|\bPC)\.Settings\b', "class'TruSettings'.default.instance", text)
    text = re.sub(r"class'UTComp_Util'\.static\.GetServerReplicationInfo\(", "class'TruServerInfo'.static.Find(", text)
    text = text.replace('UTComp_Settings', 'TruSettings').replace('UTComp_ServerReplicationInfo', 'TruServerInfo')

    # the rewind lives in TruHistory
    text = re.sub(r"class'BS_xPlayer'(\s*\.\s*static)", r"class'TruHistory'\1", text)
    text = text.replace('MutUTComp', 'TruHistory')
    text = text.replace('BS_xPlayer', 'PlayerController')
    return text


def section_replace(text, start, end, new):
    old = section(text, start, end)
    assert text.count(old) == 1
    return text.replace(old, new)


def fixes(name, text):
    """Changes of the TUS port of 20 December 2026."""
    if name == 'NewNet_ShockProjFire':
        text = section_replace(text, '    if(FPM.AllowFakeProjectile(FakeProjectileClass))', '    if( p == none )', """    if (FPM == None)
        return None;
    FPM.CleanUpProjectiles();
    p = FPM.GetFP(FakeProjectileClass);
    if (p != None)
        FPM.RemoveProjectile(p);
    p = Weapon.Spawn(FakeProjectileClass,,, Start, Dir);

""")
    if name == 'NewNet_ShockProjectile':
        text = section_replace(text, '         if(bMoved)', '         DoSetLoc(FP.Location);',
                               """         DesiredDeltaFake = Location - FP.Location;
         DesiredDeltaFake += Normal(Velocity) * class'TruHistory'.static.CoreLead(Self, "matched", DesiredDeltaFake);
""")
        text = text.replace(section(text, '     ping = FMax(', '     if(FPM'), '')
        text = text.replace('var float ping;', '').replace('var bool bMoved;', '')
        text = text.replace('            bMoved = true;\n', '')
        assert text.count('            DoMove(FMax(') == 1
        text = text.replace('            DoMove(FMax(', """            class'TruHistory'.static.CoreLead(Self, "fallback", vect(0,0,0));
            DoMove(FMax(""")
    if name == 'NewNet_ShockBeamFire':
        trace = '        if ( Other != None && (Other != Instigator || ReflectNum > 0) )'
        assert text.count(trace) == 2
        text = text.replace(trace, """        if (ReflectNum == 0)
            class'TruHistory'.static.LogBeam(Instigator, Other, Start, X);
""" + trace)
    if name == 'NewNet_SniperFire':
        for a, b, n in [
            ('local float F, D, MaxD, Along;', 'local float F, D, MaxD, Along, Vertical, MaxZ;', 1),
            ('TelHeadDist = TRUHeadDist(P, Loc, Ray);', """MaxZ = MaxD;
    if (P.Physics == PHYS_Walking && NewNet_SniperRifle(Weapon).M != None
        && NewNet_SniperRifle(Weapon).M.bLimitGroundHeadHeight)
        MaxZ = P.HeadRadius * P.HeadScale;
    TelHeadDist = TRUHeadDist(P, Loc, Ray, Vertical);""", 1),
            ('if (TelHeadDist < MaxD)', 'if (TelHeadDist < MaxD && Vertical < MaxZ)', 1),
            ('if (D < MaxD)', 'if (D < MaxD && Abs(Diff.Z) < MaxZ)', 1),
            ('TRUHeadDist(Pawn P, vector Loc, vector Ray)', 'TRUHeadDist(Pawn P, vector Loc, vector Ray, out float Vertical)', 1),
            ('    return VSize(Diff);', '    Vertical = Abs(Diff.Z);\n    return VSize(Diff);', 1),
        ]:
            assert text.count(a) == n, (a, text.count(a))
            text = text.replace(a, b)
    if name in {'NewNet_RocketProj', 'NewNet_SeekingRocketProj', 'NewNet_FlakShell',
                'NewNet_FlakChunk', 'NewNet_LinkProjectile', 'NewNet_ShockProjectile', 'NewNet_BioGlob'}:
        touch = """simulated function ProcessTouch(Actor Other, vector HitLocation)
{
    local TruHistory H;

    H = class'TruHistory'.static.BeginContact(Self);
    Super.ProcessTouch(Other, HitLocation);
    if (H != None)
        --H.ProjectileContacts;
}

"""
        assert not re.search(r'(?i)function\s+ProcessTouch', text), name
        idx = text.lower().index('defaultproperties')
        text = text[:idx] + touch + text[idx:]
    return text


def stats_hooks(name, text):
    """Shot callbacks for hosts that count per weapon and mode (TUS TAM)."""
    if not name.startswith('NewNet_'):
        return text
    if name == 'NewNet_ShockProjectile':
        assert not re.search(r'(?i)(function|event)\s+TakeDamage', text)
        pos = text.lower().index('defaultproperties')
        return text[:pos] + """event TakeDamage(int Damage, Pawn Shooter, vector HitLocation,
    vector Momentum, class<DamageType> DamageType)
{
    local TruHistory L;

    if (Role == ROLE_Authority && DamageType == ComboDamageType && Shooter != None)
    {
        L = class'TruHistory'.static.For(Shooter);
        if (L != None)
            L.OnShockCombo(Shooter, Instigator);
    }
    Super.TakeDamage(Damage, Shooter, HitLocation, Momentum, DamageType);
}

""" + text[pos:]
    if not re.search(r'(?im)^\s*FireModeClass\(0\)', text):
        return text
    assert not re.search(r'(?i)function\s+(bool\s+ConsumeAmmo|IncrementFlashCount)', text), name
    pos = text.index(';', text.lower().index('class ' + name.lower())) + 1
    text = text[:pos] + '\n\nvar private TruHistory StatsListener;' + text[pos:]
    report = """        if (StatsListener == None)
            StatsListener = class'TruHistory'.static.For(Self);
        if (StatsListener != None)
            StatsListener.OnWeaponFired(Self, Mode, int(Load));"""
    if name == 'NewNet_BioRifle':
        hook = """simulated function IncrementFlashCount(int Mode)
{
    Super.IncrementFlashCount(Mode);
    if (Role == ROLE_Authority)
    {
""" + report.replace('int(Load)', '1') + """
    }
}
"""
    else:
        hook = """simulated function bool ConsumeAmmo(int Mode, float Load, optional bool bAmountNeededIsMax)
{
    if (!Super.ConsumeAmmo(Mode, Load, bAmountNeededIsMax))
        return false;
    if (Role == ROLE_Authority && Load > 0 && !bAmountNeededIsMax)
    {
""" + report + """
    }
    return true;
}
"""
    pos = text.lower().index('defaultproperties')
    return text[:pos] + hook + '\n' + text[pos:]


keep = {'TruHistory', 'TruMenuPage', 'TruInteraction', 'TruSettings', 'TruServerInfo'}
for old in out.glob('*.uc'):
    if old.stem not in keep:
        old.unlink()
for name in moveset:
    text = (fork / (name + '.uc')).read_text('latin1')
    text = stats_hooks(name, fixes(name, host(name, text)))
    if name == 'TeamColorShockBeamEffect':
        assert 'MuzzleTipLocation' in text
        pos = text.index(';', text.lower().index('class ')) + 1
        text = text[:pos] + '\n\nvar vector MuzzleTipLocation;' + text[pos:]
    (out / (name + '.uc')).write_text(clean_source(text), 'latin1')
print(len(moveset), 'classes written')
