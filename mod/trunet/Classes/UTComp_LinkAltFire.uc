class UTComp_LinkAltFire extends LinkAltFire;

function Projectile SpawnProjectile(Vector Start, Rotator Dir)
{
    local LinkProjectile Proj;
    local TruHistory uPRI;

    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, false, 9, 2);
    }

    // super function
    Start += Vector(Dir) * 10.0 * LinkGun(Weapon).Links;
    Proj = Weapon.Spawn(class'XWeapons.LinkProjectile',,, Start, Dir);
    if ( Proj != None )
    {
		Proj.Links = LinkGun(Weapon).Links;
		Proj.LinkAdjust();
	}
    return Proj;
}

defaultproperties
{

}
