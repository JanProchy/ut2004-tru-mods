"""Add the server shot callbacks the selector binds to the patched HexedNET sources."""
from pathlib import Path
import re
import sys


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


add_stats_hooks(Path(sys.argv[1]), 'HxNet_', 'MutHexedNET')
