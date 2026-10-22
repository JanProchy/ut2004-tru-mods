//-----------------------------------------------------------
// TRUNetBench: logs hits on the scripted target, then zeroes damage and momentum
// so nobody dies and the hit does not push the target off its movement pattern.
//-----------------------------------------------------------
class NBRules extends GameRules;

var NBMut M;

function int NetDamage(int OriginalDamage, int Damage, Pawn Injured, Pawn InstigatedBy, vector HitLocation, out vector Momentum, class<DamageType> DamageType)
{
    if (NextGameRules != None)
        Damage = NextGameRules.NetDamage(OriginalDamage, Damage, Injured, InstigatedBy, HitLocation, Momentum, DamageType);
    if (M != None && M.TargetPawn != None && Injured == M.TargetPawn && InstigatedBy != None && InstigatedBy != Injured)
        M.LogHit(OriginalDamage, Injured, InstigatedBy, HitLocation, DamageType);
    Momentum = vect(0,0,0);
    return 0;
}
