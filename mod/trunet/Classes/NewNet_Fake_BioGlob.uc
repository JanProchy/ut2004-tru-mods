class NewNet_Fake_BioGlob extends BioGlob;

// The shooter sees the look the other players see (TruLook)
simulated function PostBeginPlay()
{
    Super.PostBeginPlay();
    class'TruLook'.static.Apply(Self);
}

simulated function Destroyed()
{
	if ( Fear != None )
		Fear.Destroy();
    if (Trail != None)
        Trail.Destroy();
    super(Projectile).Destroyed();
}

defaultproperties
{
    bNetTemporary=false
}
