// The same as ProbeCore with a flak shell: the other kind of projectile that stops a Lightning Gun shot.
class ProbeShell extends FlakShell;

simulated function ProcessTouch(Actor Other, vector HitLocation);
simulated function Explode(vector HitLocation, vector HitNormal);

defaultproperties
{
    Speed=0
    MaxSpeed=0
    TossZ=0
    Damage=0
    DamageRadius=0
    MomentumTransfer=0
    LifeSpan=0.7
    Physics=PHYS_None
    CollisionRadius=70
    CollisionHeight=70
}
