// A shock core that hangs still in front of the shooter: Lightning Gun shots end on it, on both sides.
class ProbeCore extends ShockProjectile;

// The next core appears inside this one: they must not set each other off.
simulated function ProcessTouch(Actor Other, vector HitLocation);
simulated function Explode(vector HitLocation, vector HitNormal);

// It exists on both sides, so it also tells what the meters of the F7 page say there.
simulated function PostNetBeginPlay()
{
    local NetChoice N;

    Super.PostNetBeginPlay();
    // The meters leave menus out, and TAM opens one for a new player
    if (Level.NetMode == NM_Client && GUIController(Level.GetLocalPlayerController().Player.GUIController) != None)
        GUIController(Level.GetLocalPlayerController().Player.GUIController).CloseAll(true);
    foreach DynamicActors(class'NetChoice', N)
        if (N.PlayerOwner != None && N.PlayerOwner.PlayerReplicationInfo != None)
            Log("NBRATES name="$N.PlayerOwner.PlayerReplicationInfo.PlayerName$" ticks="$N.TickRate()$" low="$N.TickLow$" moves="$N.MoveRate()
                $" allowed="$(1 / FMax(0.001, RePlayer(N.PlayerOwner).TimeBetweenUpdates)));
}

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
