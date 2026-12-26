// Local NetBench only. Keep the selector and weapons identical across movement variants.
class NBChoice extends NBTusProbe config(NBChoiceProbe);

var config string Variant;
var config bool bCores;   // scenario core: a core, then a flak shell, then nothing hangs in front of the shooter
var float NextCore;
var int FastTicks, UpdatesDueLater;
var Pawn Tracked;
var bool bFastFlight;
var vector Heading;
var int Starts, Turns, Landings, Advanced;

// The move scenario has one moving player. Track the same events in A and D.
function TrackFlight(Pawn P)
{
    local vector Horizontal;

    if (Tracked != P)
    {
        Tracked = P;
        bFastFlight = false;
    }
    if (P.Physics != PHYS_Falling)
    {
        if (!bFastFlight)
            return;
        bFastFlight = false;
        if (P.Physics != PHYS_Walking)
            return;
        ++Landings;
    }
    else
    {
        Horizontal = P.Velocity * vect(1,1,0);
        if (VSize(Horizontal) <= P.GroundSpeed)
            return;
        if (!bFastFlight)
        {
            bFastFlight = true;
            ++Starts;
        }
        else if ((Normal(Horizontal) dot Heading) <= 0.5)
            ++Turns;
        else
            return;
        Heading = Normal(Horizontal);
    }
    if (Variant == "D" && P.NetUpdateTime >= Level.TimeSeconds)
    {
        P.NetUpdateTime = Level.TimeSeconds - 1;
        ++Advanced;
    }
}

event Tick(float DeltaTime)
{
    local Controller C;
    local Pawn P;

    Super.Tick(DeltaTime);
    if (bCores && Level.TimeSeconds >= NextCore)
    {
        NextCore = Level.TimeSeconds + 0.25;
        if (int(Level.TimeSeconds) % 15 < 10)
            HangCore(int(Level.TimeSeconds) % 15 < 5);
    }
    if (Variant == "B" && Level.Game.PlayerControllerClass != class'AMPlayer')
    {
        Level.Game.PlayerControllerClass = class'AMPlayer';
        Level.Game.PlayerControllerClassName = string(class'AMPlayer');
    }
    for (C = Level.ControllerList; C != None; C = C.NextController)
    {
        P = C.Pawn;
        if (ChoicePawn(P) == None)
            continue;
        if (P.Physics == PHYS_Falling && VSize(P.Velocity * vect(1,1,0)) > P.GroundSpeed)
        {
            ++FastTicks;
            if (P.NetUpdateTime >= Level.TimeSeconds)
                ++UpdatesDueLater;
            if (Variant == "C")
                P.NetUpdateTime = Level.TimeSeconds - 1;
        }
        if (C.PlayerReplicationInfo != None && C.PlayerReplicationInfo.PlayerName == "BenchTarget")
            TrackFlight(P);
    }
}

function HangCore(bool bCore)
{
    local Controller C;
    local Pawn Shooter, Target;

    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (C.Pawn != None && C.PlayerReplicationInfo != None)
        {
            if (C.PlayerReplicationInfo.PlayerName == "Bench")
                Shooter = C.Pawn;
            else if (C.PlayerReplicationInfo.PlayerName == "BenchTarget")
                Target = C.Pawn;
        }
    if (Shooter != None && Target != None)
    {
        if (bCore)
            Spawn(class'ProbeCore',,, Shooter.Location + 200 * Normal(Target.Location - Shooter.Location));
        else
            Spawn(class'ProbeShell',,, Shooter.Location + 200 * Normal(Target.Location - Shooter.Location));
    }
}

// What F7 shows the player: index 0 and 1 for TRUnet, 2 and 3 for HexedNET.
function LogStats(PlayerReplicationInfo PRI)
{
    local NewNet_PRI P;
    local int i;

    P = class'TRUnet.NewNet_PRI'.static.Find(PRI);
    if (P == None)
        return;
    for (i = 0; i < 4; ++i)
        Log("NBVERDICTS name="$PRI.PlayerName$" gun="$i$" shots="$P.Shots[i]$" hit="$P.Hits[i]$" fix="$P.Fixed[i]
            $" tol="$P.Tolerated[i]$" unreg="$P.Unreg[i]$" ghost="$P.Ghosts[i]$" rev="$P.Revoked[i]$" core="$P.Cores[i]$" block="$P.Blocked[i]
            $" host="$P.HostNetcode);
}

function Timer()
{
    local Controller C;
    local Inventory I;
    local TruHistory H;

    Super.Timer();
    foreach DynamicActors(class'TruHistory', H)
        Log("NBHEADLIMIT enabled="$H.GetPropertyText("bLimitGroundHeadHeight"));
    Log("NBFAST ticks="$FastTicks$" deferred="$UpdatesDueLater$" variant="$Variant);
    Log("NBFLIGHT starts="$Starts$" turns="$Turns$" landings="$Landings$" advanced="$Advanced);
    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (PlayerController(C) != None && C.PlayerReplicationInfo != None)
        {
            C.PlayerReplicationInfo.bReadyToPlay = true;
            LogStats(C.PlayerReplicationInfo);
            Log("NBPORT name="$C.PlayerReplicationInfo.PlayerName$" addr="$PlayerController(C).GetPlayerNetworkAddress());
            if (C.Pawn == None)
                continue;
            for (I = C.Pawn.Inventory; I != None; I = I.Inventory)
                if (SniperRifle(I) != None)
                    Log("NBCHOICE name="$C.PlayerReplicationInfo.PlayerName$" pc="$C.Class$" pawn="$C.Pawn.Class
                        $" weapon="$I.Class$" rate="$C.Pawn.NetUpdateFrequency$" priority="$C.Pawn.NetPriority);
        }
}
