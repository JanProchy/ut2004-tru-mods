// A player who stands on a lift, as other players see them.
// The engine sends the position of a pawn every tick, but only every 0.09 s of game time while its Base is a mover, so
// on a lift everybody else's picture of that player is up to 40 uu behind and jumps with every update. This actor sends
// the missing updates: where the pawn stands on the lift, and its velocity. The client puts the pawn there the way the
// engine does on the floor, so a player on a lift looks like a player on the floor.
// Only another player's pawn on this client changes, its collision included, as with the engine's updates on the floor.
// The server's movement, the player's own movement and everything off a lift stay the engine's.
class TruLiftRider extends ReplicationInfo;

var Pawn Rider;
var Mover Lift;                     // None: not on a lift now, the rest is old
var vector Offset, RiderVelocity;   // Offset: in the lift's own axes; each client moves the lift itself
var TruLiftRider Next;              // server: TruHistory's list

replication
{
    // The rider's own client predicts its own pawn
    reliable if (Role == ROLE_Authority && !bNetOwner)
        Rider, Lift, Offset, RiderVelocity;
}

static function bool Rides(Pawn P)
{
    return P != None && P.Health > 0 && P.Physics == PHYS_Walking && Mover(P.Base) != None && Vehicle(P) == None;
}

function Update()
{
    // Relevant to whoever could see the pawn: a client must not learn about a rider behind a wall
    SetLocation(Rider.Location);
    if (Owner != Rider.Controller)
        SetOwner(Rider.Controller);
    Lift = Mover(Rider.Base);
    Offset = (Rider.Location - Lift.Location) << Lift.Rotation;
    RiderVelocity = Rider.Velocity;
}

simulated event PostNetReceive()
{
    local vector Target;

    // The pawn's own update says when it gets on and off the lift
    if (Rider == None || Lift == None || Rider.Role != ROLE_SimulatedProxy || Rider.Base != Lift
        || Rider.Physics != PHYS_Walking || Rider.Health <= 0)
        return;
    Target = Lift.Location + (Offset >> Lift.Rotation);
    if (Abs(Target.Z - Rider.Location.Z) < 10)
        Target.Z = Rider.Location.Z;    // it stands on the lift already; the sent height is rounded
    if (VSize(Target - Rider.Location) > 0.75)
    {
        if (!Rider.SetLocation(Target))
            return;                     // something is in the way here: the engine's next update decides
        if (Rider.Base != Lift)
            Rider.SetBase(Lift);
    }
    Rider.Velocity = RiderVelocity;
}

defaultproperties
{
    RemoteRole=ROLE_SimulatedProxy
    bAlwaysRelevant=False
    bHidden=False
    DrawType=DT_None
    bReplicateMovement=False
    bNetNotify=True
    NetUpdateFrequency=100
    NetPriority=3
}
