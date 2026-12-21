"""Build the TUS adapters from the pinned, patched WSUTComp V34 checkout."""
from pathlib import Path
import re
import sys

work = Path(sys.argv[1])
src = work / 'ws/Classes'
bridge = work / 'TUSNetSelect/Classes'


def read(name):
    return (src / (name + '.uc')).read_text('latin1')


def section(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i + len(start))]


def clean_source(text):
    # Only strip disabled statements in the generated copy, not prose or license headers.
    text = re.sub(r'/\*\s*(?:if\s*\(|for\s*\(|NewNet_SniperFire\(|unreliable if\b).*?\*/',
                  '', text, flags=re.S)
    statement = r'(?:var |local |return\b|\w+[.(\[]|\w+ *\+?=).*;.*'
    text = re.sub(rf'(?im)^[ \t]*//[ \t]*(?:if *\(.*\)|{statement})[ \t]*\n', '', text)
    text = '\n'.join(line.rstrip() for line in text.splitlines())
    return re.sub(r'\n{3,}', '\n\n', text.strip()) + '\n'


def adapt_fire_checks(name, text):
    # The selector only gives these weapons to TRUnet players.
    enabled = 'BS_xPlayer(Level.GetLocalPlayerController()).UseNewNet()'
    text = text.replace(' || !' + enabled, '')
    text = re.sub(r'\s+&& ' + re.escape(enabled), '', text)
    if name == 'NewNet_SniperRifle':
        text = text.replace(f'''        if({enabled})
            NewNet_ClientStartFire(mode);
        else
            super(Weapon).ClientStartFire(mode);''', '        NewNet_ClientStartFire(mode);')
    if enabled in text:
        raise ValueError(f'{name}: unhandled UseNewNet condition')

    if name in {'NewNet_ShockRifle', 'NewNet_SuperShockRifle', 'NewNet_RocketLauncher'}:
        signature = 'simulated function bool AltReadyToFire(int Mode)\n{'
        body = section(text, signature, '\n}')
        if not re.search(r'(?i)return ReadyToFire\(Mode\);', body):
            raise ValueError(f'{name}: AltReadyToFire changed upstream')
        text = text.replace(body, signature + '\n    return ReadyToFire(Mode);')
    return text


player = read('BS_xPlayer')
move = section(player, 'function BeginOwnMove()', 'function bool AllowVoiceMessage')
# Only WSUTComp's optional error threshold needs its replication info.
move = move.replace(section(move, '    if (RepInfo==None)', '    // Accumulate movement error.'), '')
move = move.replace(section(move, '    else if (RepInfo.bMoveErrorAccumFix)', '    else if ( (Level.TimeSeconds'), '')
assert move.count('MoveAutonomous(') == 2 and 'RepInfo' not in move
(bridge / 'ChoicePlayer.uc').write_text(
    'class ChoicePlayer extends AMPlayer;\n\n' + clean_source(move.replace('UTComp_xPawn', 'ChoicePawn')), 'latin1')

pawn = read('UTComp_xPawn')
push = section(pawn, 'function BeginOwnMove()', 'simulated function TakeDamage(')
push = push.replace('if (!bInOwnMove)', '''if (bInOwnMove && (Selector == None || Selector.History == None
        || Selector.History.ProjectileContacts == 0))
    {
        // A later opposing push must not look like physics erased the projectile push.
        if (OwnMovePush != vect(0,0,0))
            OwnMoveOldVelocity += Velocity - PrevVelocity;
        return;
    }
    if (!bInOwnMove)''')
push = push.replace('        Velocity += OwnMovePush;', '''    {
        Velocity += OwnMovePush;
        if (Selector != None && Selector.bLogReconciliation)
            Log("TUSNET push t="$Level.TimeSeconds$" pid="$LogPlayerID(Self)$" restored="$OwnMovePush);
    }''')
assert 'TUSNET push' in push
path = bridge / 'ChoicePawn.uc'
text = path.read_text('latin1')
fields = section(pawn, 'var bool bInOwnMove;', 'var UTComp_ServerReplicationInfo')
path.write_text(text.replace('function AddDefaultInventory()', fields + push + 'function AddDefaultInventory()'), 'latin1')

core = work / 'TUSTruNet/Classes'
core.mkdir(parents=True)
mut = read('MutUTComp')
history = Path(__file__).with_name('TruHistory.uc').read_text('ascii')
history = history.replace('// V34 trace', section(mut, 'function SpawnCollisionCopy(', 'function SetupTeamOverlay()'))
history = history.replace('// V34 stamp', section(mut, 'ClientTimeStamp+=DeltaTime;', '\n        }\n        else'))
history += section(mut, 'simulated function float GetStamp(', 'function ReplacePawnAndPC()')
history += section(player, 'static final function int AlignAngle(', 'static final function rotator AimRotator(')
history += '\ndefaultproperties\n{\n    bAlwaysRelevant=True\n    RemoteRole=ROLE_SimulatedProxy\n}\n'
(core / 'TruHistory.uc').write_text(clean_source(history.replace('BS_xPlayer', 'TruHistory')), 'latin1')


def adapt(name, text):
    if name == 'NewNet_ShockProjFire':
        # Shock has one preview slot. An unacknowledged shot must not occupy
        # that slot when the next core fires, or its position wins the handoff.
        old = section(text, '    if(FPM.AllowFakeProjectile(FakeProjectileClass))', '    if( p == none )')
        text = text.replace(old, """    if (FPM == None)
        return None;
    FPM.CleanUpProjectiles();
    p = FPM.GetFP(FakeProjectileClass);
    if (p != None)
        FPM.RemoveProjectile(p);
    p = Weapon.Spawn(FakeProjectileClass,,, Start, Dir);

""")
    if name == 'NewNet_ShockProjectile':
        # The beam reaches the server one uplink later. Preserve the preview's
        # measured forward lead, but reconcile lateral error to the server path.
        text = text.replace(section(text, '         if(bMoved)', '         DoSetLoc(FP.Location);'),
                            """         DesiredDeltaFake = Location - FP.Location;
         DesiredDeltaFake += Normal(Velocity) * class'TruHistory'.static.CoreLead(Self, "matched", DesiredDeltaFake);
""")
        text = text.replace(section(text, '     ping = FMax(', '     if(FPM'), '')
        text = text.replace('var float ping;', '').replace('var bool bMoved;', '')
        text = text.replace('            bMoved = true;\n', '')
        text = text.replace('            DoMove(FMax(', """            class'TruHistory'.static.CoreLead(Self, "fallback", vect(0,0,0));
            DoMove(FMax(""")
    if name == 'NewNet_ShockBeamFire':
        trace = '        if ( Other != None && (Other != Instigator || ReflectNum > 0) )'
        assert text.count(trace) == 2
        text = text.replace(trace, """        if (ReflectNum == 0)
            class'TruHistory'.static.LogBeam(Instigator, Other, Start, X);
""" + trace)
    if name == 'NewNet_SniperFire':
        # Only constrain the fallback search, never a stock headshot.
        text = text.replace('local float F, D, MaxD, Along;', 'local float F, D, MaxD, Along, Vertical, MaxZ;')
        text = text.replace('TelHeadDist = TRUHeadDist(P, Loc, Ray);', """MaxZ = MaxD;
    if (P.Physics == PHYS_Walking && NewNet_SniperRifle(Weapon).M != None
        && NewNet_SniperRifle(Weapon).M.bLimitGroundHeadHeight)
        MaxZ = P.HeadRadius * P.HeadScale;
    TelHeadDist = TRUHeadDist(P, Loc, Ray, Vertical);""")
        text = text.replace('if (TelHeadDist < MaxD)', 'if (TelHeadDist < MaxD && Vertical < MaxZ)')
        text = text.replace('if (D < MaxD)', 'if (D < MaxD && Abs(Diff.Z) < MaxZ)')
        text = text.replace('TRUHeadDist(Pawn P, vector Loc, vector Ray)',
                            'TRUHeadDist(Pawn P, vector Loc, vector Ray, out float Vertical)')
        text = text.replace('    return VSize(Diff);', '    Vertical = Abs(Diff.Z);\n    return VSize(Diff);')
        assert text.count('< MaxZ') == 2 and text.count('Vertical = Abs(Diff.Z);') == 1
    if name in {'NewNet_RocketProj', 'NewNet_SeekingRocketProj', 'NewNet_FlakShell',
                'NewNet_FlakChunk', 'NewNet_LinkProjectile', 'NewNet_ShockProjectile', 'NewNet_BioGlob'}:
        # ProcessTouch can destroy the projectile. Keep the level-local context in a local.
        touch = """simulated function ProcessTouch(Actor Other, vector HitLocation)
{
    local TruHistory H;

    H = class'TruHistory'.static.BeginContact(Self);
    Super.ProcessTouch(Other, HitLocation);
    if (H != None)
        --H.ProjectileContacts;
}

"""
        idx = text.lower().index('defaultproperties')
        text = text[:idx] + touch + text[idx:]
    if name == 'NewNet_LinkGun':
        text = text.replace('var TimeStamp_Pawn T;', 'var array<Pawn> LockingPawns;\nvar TimeStamp_Pawn T;')
    if name == 'NewNet_LinkFire':
        base = read('UTComp_LinkFire')
        fields = section(base, 'var int VehicleHealScore;', 'var float totalBonus;')
        links = section(base, 'simulated function bool ShouldGetHealBonus', 'defaultproperties')
        text = text.replace('var float PingDT;', fields + 'var float PingDT;')
        text = text.replace('simulated function ModeTick', links + 'simulated function ModeTick')
        text = text.replace('UTComp_LinkGun', 'NewNet_LinkGun')
        text = text.replace('UTComp_LinkFire(', 'NewNet_LinkFire(')
        text = re.sub(r'(?i)defaultproperties\s*\{', 'defaultproperties\n{\n    VehicleHealScore=200\n    NodeHealBonusPct=60', text)
    if name == 'NewNet_PRI':
        text = text.replace('var UTComp_ServerReplicationInfo RepInfo;', '')
        text = text.replace(section(text, 'simulated function PostBeginPlay()', 'simulated function Ping()'), '')
    if name == 'TimeStamp':
        text = text.replace(section(text, 'simulated function PostBeginPlay()', 'simulated function tick('), '')
    if name == 'NewNet_LinkAltFire':
        text = text.replace('local UTComp_PRI uPRI;', '')
        text = text.replace(section(text, "if(weapon.owner.IsA('xPawn')", 'Start += Vector(Dir)'), '')
    text = adapt_fire_checks(name, text)
    text = text.replace('BS_xPlayer(Level.GetLocalPlayerController())', 'Level.GetLocalPlayerController()')
    text = text.replace("class'BS_xPlayer'", "class'TruHistory'")
    text = text.replace('bsp.Adjust3pAim(Start)', 'bsp.Pawn.Rotation')
    text = re.sub(r'(?m)^.*(?:bPerfectShot|ClientReceiveAward).*$', '', text)
    text = text.replace('BS_xPlayer', 'PlayerController').replace('MutUTComp', 'TruHistory')
    text = re.sub(r'local UTComp_Settings S;.*?return false;', '', text, flags=re.S)
    # Retain the stock presentation, without UTComp's team colours and stats.
    text = text.replace('//local ShockBeamCoil Coil;', 'local ShockBeamCoil Coil;')
    text = re.sub(r'local int TeamNum;.*?TeamColorManager.*?;', '', text, flags=re.S)
    text = re.sub(r'(?m)^.*TeamColorShockBeamEffect\(Beam\).*$', '', text)
    text = text.replace(' && super.ClientTickDone()', '')
    text = text.replace('UTComp_', '').replace('TeamColor', '')
    text = re.sub(r'(?im)^\s*PickupClass=.*$', '', text)
    return clean_source(text)


helpers = ['TimeStamp', 'TimeStamp_Controller', 'TimeStamp_Pawn', 'FakeProjectileManager', 'PawnCollisionCopy']
for name in helpers + sorted(p.stem for p in src.glob('NewNet_*.uc')):
    if 'Pickup' in name or 'ONS' in name:
        continue
    (core / (name + '.uc')).write_text(adapt(name, read(name)), 'latin1')


def add_stats_hooks(folder, prefix, listener):
    # Each core builds without TAM. Only the selector binds these server callbacks.
    receiver = folder / (listener + '.uc')
    text = receiver.read_text('latin1')
    pos = text.lower().index('defaultproperties')
    receiver.write_text(text[:pos] + '''delegate OnWeaponFired(Weapon W, int Mode, int Amount);
delegate OnShockCombo(Pawn Shooter, Pawn CoreOwner);

''' + text[pos:], 'latin1')
    for path in folder.glob(prefix + '*.uc'):
        text = path.read_text('latin1')
        if not re.search(r'(?im)^\s*FireModeClass\(0\)', text):
            continue
        pos = text.index(';') + 1
        text = text[:pos] + f'\n\nvar private {listener} StatsListener;' + text[pos:]
        report = f'''        if (StatsListener == None)
            foreach DynamicActors(class'{listener}', StatsListener)
                break;
        if (StatsListener != None)
            StatsListener.OnWeaponFired(Self, Mode, int(Load));'''
        if path.stem == prefix + 'BioRifle':
            # Charging drains ammo several times before releasing one glob.
            hook = '''simulated function IncrementFlashCount(int Mode)
{
    Super.IncrementFlashCount(Mode);
    if (Role == ROLE_Authority)
    {
''' + report.replace('int(Load)', '1') + '''
    }
}
'''
        else:
            hook = '''simulated function bool ConsumeAmmo(int Mode, float Load, optional bool bAmountNeededIsMax)
{
    if (!Super.ConsumeAmmo(Mode, Load, bAmountNeededIsMax))
        return false;
    if (Role == ROLE_Authority && Load > 0 && !bAmountNeededIsMax)
    {
''' + report + '''
    }
    return true;
}
'''
        pos = text.lower().index('defaultproperties')
        path.write_text(text[:pos] + hook + '\n' + text[pos:], 'latin1')
    projectile = folder / (prefix + 'ShockProjectile.uc')
    text = projectile.read_text('latin1')
    pos = text.lower().index('defaultproperties')
    projectile.write_text(text[:pos] + f'''event TakeDamage(int Damage, Pawn Shooter, vector HitLocation,
    vector Momentum, class<DamageType> DamageType)
{{
    local {listener} L;
    if (Role == ROLE_Authority && DamageType == ComboDamageType && Shooter != None)
        foreach DynamicActors(class'{listener}', L)
        {{
            L.OnShockCombo(Shooter, Instigator);
            break;
        }}
    Super.TakeDamage(Damage, Shooter, HitLocation, Momentum, DamageType);
}}

''' + text[pos:], 'latin1')


add_stats_hooks(core, 'NewNet_', 'TruHistory')
add_stats_hooks(work / 'TUSHexedNET/Classes', 'HxNet_', 'MutHexedNET')
