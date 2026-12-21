// Isolate velocity recovery from TAM damage rules, which can suppress momentum.
class ProbeRocket extends TRUnet.NewNet_RocketProj;

var ChoicePawn Target;

function BlowUp(vector HitLocation)
{
    Target.AddVelocity(vect(100,0,50));
    Target.AddVelocity(vect(40,0,0));
}
