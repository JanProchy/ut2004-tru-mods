class UTComp_ShockProjFire extends ShockProjFire;

event ModeDoFire()
{
    local TruHistory uPRI;
    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, true, 10, 1);
    }
    Super.ModeDoFire();
}

defaultproperties
{
     ProjectileClass=Class'UTComp_ShockProjectile'
}
