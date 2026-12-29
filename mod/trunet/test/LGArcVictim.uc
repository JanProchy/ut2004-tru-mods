// A player body that counts Lightning Gun damage instead of losing health.
class LGArcVictim extends xPawn;

var int Taken; // damage of the current shot

function TakeDamage(int Damage, Pawn InstigatedBy, vector HitLocation, vector Momentum, class<DamageType> DamageType)
{
    Taken += Damage;
}
