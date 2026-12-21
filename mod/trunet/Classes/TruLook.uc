// How the weapons of this package look. A host with its own looks (skins, coloured effects) subclasses this
// and sets its class in TruHistory.Look on the server; the history replicates it to every client. Only
// visuals: nothing here may change what a shot hits, where a projectile flies or when a weapon fires.
// This class is the stock look: every function leaves the actor as the core made it.
class TruLook extends Object
    abstract;

// The look of the current game, for an actor in it.
static simulated function class<TruLook> For(Actor A)
{
    local TruHistory H;

    H = class'TruHistory'.static.For(A);
    if (H != None && H.Look != None)
        return H.Look;
    return class'TruLook';
}

// Dresses A in the look of the current game (Dress). Nothing to draw on a dedicated server.
static final simulated function Apply(Actor A)
{
    local class<TruLook> Look;

    if (A == None || A.Level.NetMode == NM_DedicatedServer)
        return;
    Look = For(A);
    Look.static.Dress(A);
}

// The class Source spawns for a purely visual part (Swap).
static final function class<Actor> Pick(Actor Source, class<Actor> Stock)
{
    local class<TruLook> Look;

    Look = For(Source);
    return Look.static.Swap(Source, Stock);
}

// The class of a purely visual actor that Source spawns: the third person attachment of a weapon (Source is
// the weapon, on the server) or the explosion of a shock combo (Source is the core, on the server). A
// replacement must extend the class it replaces, or at least the stock class that one extends.
static function class<Actor> Swap(Actor Source, class<Actor> Stock)
{
    return Stock;
}

// Skins of an actor of this package that is drawn as it is: a weapon in first person (when it is brought
// up), a shock core and a bio glob (server, client-side predicted and replicated ones) and a lightning bolt
// (the shooter's own and the replicated one). Called on every machine after spawning and again on clients
// when the replicated properties (Instigator) arrived, so it must be safe to call more than once.
static simulated function Dress(Actor A);

// Colour of an effect the core tints itself (the shock beam and its coil). True with a colour and the white
// material to tint; false leaves the effect to the team colours. Asked every frame until it returns true.
static simulated function bool Tint(Actor A, out Color C, out Material White)
{
    return false;
}
