class UTComp_ONSAVRiLFire extends ONSAVRiLFire;

var config float KickModifier;
var config bool bDisableIfCrouched, bDisableOnGround;

event PreBeginPlay()
{
	// modify kickmomentum, default: X=-350,Y=0,Z=175
	KickMomentum.X *= KickModifier;
	KickMomentum.Z *= KickModifier;
}

function DoFireEffect()
{
	Super.DoFireEffect();

	if (Instigator != None && (!bDisableOnGround || Instigator.Base == None)
	&& (!bDisableIfCrouched || !Instigator.bIsCrouched))
		Instigator.AddVelocity(KickMomentum >> Instigator.GetViewRotation());
}

event ModeDoFire()
{
    local TruHistory uPRI;
    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, false, 2, 1);
    }
    Super.ModeDoFire();
}

defaultproperties
{
	KickModifier=1.000000
}
