// A shock core that hangs still in front of the shooter: Lightning Gun shots end on it, on both sides.
class ProbeCore extends ShockProjectile;

// The next core appears inside this one: they must not set each other off.
simulated function ProcessTouch(Actor Other, vector HitLocation);
simulated function Explode(vector HitLocation, vector HitNormal);

defaultproperties
{
    Speed=0
    MaxSpeed=0
    Damage=0
    DamageRadius=0
    MomentumTransfer=0
    LifeSpan=0.7
    CollisionRadius=70
    CollisionHeight=70
}
