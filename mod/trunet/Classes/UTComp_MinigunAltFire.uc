class UTComp_MinigunAltFire extends MinigunAltFire;

event ModeDoFire()
{
    local TruHistory uPRI;
    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, true, 8, 1);
    }
    Super.ModeDoFire();
}

defaultproperties
{
}
