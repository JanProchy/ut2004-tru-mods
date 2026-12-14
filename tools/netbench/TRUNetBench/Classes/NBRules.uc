//-----------------------------------------------------------
// TRUNetBench: hands every damage event to NBMut (NBHIT/NBDMG lines, hit confirmations), then zeroes the damage
// so nobody dies. NBMut also zeroes the momentum, except where a test measures knockback (aim=self, aim=knock).
//-----------------------------------------------------------
class NBRules extends GameRules;

var NBMut M;

function int NetDamage(int OriginalDamage, int Damage, Pawn Injured, Pawn InstigatedBy, vector HitLocation, out vector Momentum, class<DamageType> DamageType)
{
    if (NextGameRules != None)
        Damage = NextGameRules.NetDamage(OriginalDamage, Damage, Injured, InstigatedBy, HitLocation, Momentum, DamageType);
    if (M != None)
        M.OnDamage(OriginalDamage, Damage, Injured, InstigatedBy, HitLocation, Momentum, DamageType);
    else
        Momentum = vect(0,0,0);
    return 0;
}

// stuck-fire death test: log every pickup the shooter touches (NBMut.PickupQuery)
function bool OverridePickupQuery(Pawn Other, Pickup item, out byte bAllowPickup)
{
    if (M != None)
        M.PickupQuery(Other, item);
    return Super.OverridePickupQuery(Other, item, bAllowPickup);
}
