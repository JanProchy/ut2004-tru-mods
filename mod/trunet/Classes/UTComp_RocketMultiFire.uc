class UTComp_RocketMultiFire extends RocketMultiFire;

var TruHistory MutOwner;

event ModeDoFire()
{
    local TruHistory uPRI;
    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, false, 6, Load);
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
    ProjectileClass=class'TeamColorRocketProj'
}
