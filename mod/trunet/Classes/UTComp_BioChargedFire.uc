class UTComp_BioChargedFire extends BioChargedFire;

var TruHistory MutOwner;

event ModeDoFire()
{
    local TruHistory uPRI;
    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, false, 11, 1);
    }
    Super.ModeDoFire();
}

function ModeHoldFire()
{
    if(MutOwner == None && Weapon != None)
        foreach Weapon.DynamicActors(class'TruHistory', MutOwner)
            break;

    if(Instigator != none && MutOwner != None && MutOwner.bChargedWeaponsNoSpawnProtection)
        Instigator.DeactivateSpawnProtection();

    super.ModeHoldFire();
}

defaultproperties
{
    ProjectileClass=class'TeamColorBioGlob'
}
