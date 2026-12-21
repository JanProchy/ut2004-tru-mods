class UTComp_BioFire extends BioFire;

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

defaultproperties
{
    ProjectileClass=class'TeamColorBioGlob'
}
