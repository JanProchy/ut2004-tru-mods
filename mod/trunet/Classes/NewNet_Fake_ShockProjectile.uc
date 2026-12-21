class NewNet_Fake_ShockProjectile extends ShockProjectile;

// The shooter sees the look the other players see (TruLook)
simulated function PostBeginPlay()
{
    Super.PostBeginPlay();
    class'TruLook'.static.Apply(Self);
}

simulated function Destroyed()
{
    if (ShockBallEffect != None)
    {
     	ShockBallEffect.Destroy();
	}
	super(Projectile).Destroyed();
}

simulated function ProcessTouch (Actor Other, vector HitLocation)
{
    if(Other.IsA('NewNet_ShockProjectile'))
        return;
    super.ProcessTouch(Other, Hitlocation);
}

defaultproperties
{
     bCollideActors=False
}
