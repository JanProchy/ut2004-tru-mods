//-----------------------------------------------------------
// TRUNetBench: the shooter, runs on the owning client. Every frame it aims exactly at the
// target as the client shows it (the centre of the body, or the head bone of the current
// animation). It fires the LG only when its own trace from the eye hits the target (and the
// head, in head mode), so every logged shot is one the player would call a hit.
// Shots are logged as NBSHOT lines in the client log; server hits are NBHIT lines.
// Miss mode (Aim=miss): it aims beside the body by a random gap (MissMin-MissMax uu past the collision cylinder,
// alternating sides) and fires only when its own trace misses, so every server hit is one the player did not earn.
//-----------------------------------------------------------
class NBClient extends Info;

var bool bHead;
var bool bMiss;
var float MissMin, MissMax;
var float MissGap, ShotGap;
var int MissSide;
var int MoveSeed;
var bool bTargetRole;        // this client is the BenchTarget: it only moves and faces the shooter
var bool bMoveTest;          // smoothness test (Aim=move): the target runs every maneuver, the shooter only watches
var byte CurMan;             // maneuver the moving player runs now (server -> watching client)
var NBMut Mut;               // server side
var NBSmooth Smooth;         // how smoothly this client sees the other player (watcher) or its own pawn (moving player)
var NBMoveInteraction Mover;

var float LastNFT, FireHold, StatStart, NextSwitch;
var int Frames, Shots;
var bool bOnBody, bOnHead;
var float AimDist;
var Weapon LastW;
var Pawn LastPawn;        // switching to the LG before the pawn and its inventory replicated broke the weapon's
var float PawnSince;       // client state for the whole run (HexedNET: 'ClientState was WRONG', up to 88 % unreg)
var float LastShotTime;   // some netcodes move the fire timer several times per shot (HexedNET)

replication
{
    reliable if (Role == ROLE_Authority)
        bHead, bMiss, MoveSeed, bTargetRole, bMoveTest;
    unreliable if (Role == ROLE_Authority)
        CurMan;
    reliable if (Role < ROLE_Authority)
        ServerManeuver;
}

// Pawn.IsHeadShot is not simulated, so it never runs on a client for other players' pawns. Same math here,
// using the bones of the animation the client is showing.
// the moving player tells the server which maneuver it starts (the watcher's snaps are counted per maneuver)
function ServerManeuver(byte Man)
{
    if (Mut != None)
        Mut.SetManeuver(Man);
}

simulated function bool ClientHeadShot(Pawn P, vector Loc, vector Ray)
{
    local coords C;
    local vector HeadLoc, M, Diff;
    local float T, DotMM;

    if (P == None || P.HeadBone == '')
        return false;
    C = P.GetBoneCoords(P.HeadBone);
    HeadLoc = C.Origin + P.HeadHeight * P.HeadScale * C.XAxis;
    M = Ray * (2.0 * P.CollisionHeight + 2.0 * P.CollisionRadius);
    Diff = HeadLoc - Loc;
    T = M dot Diff;
    if (T > 0)
    {
        DotMM = M dot M;
        if (T < DotMM)
            Diff = Diff - (T / DotMM) * M;
        else
            Diff -= M;
    }
    return VSize(Diff) < P.HeadRadius * P.HeadScale;
}

// the LG is in the inventory and replicated far enough (owner and instigator known) to be brought up safely
simulated function bool LGReady(Pawn P)
{
    local Inventory Inv;
    local int i;

    for (Inv = P.Inventory; Inv != None && i < 100; Inv = Inv.Inventory)
    {
        i++;
        if (Inv.IsA('SniperRifle'))
            return Inv.Instigator != None && Inv.Owner == P;
    }
    return false;
}

simulated function string Eval2(bool B, string A, string C)
{
    if (B)
        return A;
    return C;
}

simulated function int AmmoNow(Weapon W)
{
    if (W == None)
        return -1;
    return W.AmmoAmount(0);
}

simulated function Tick(float DeltaTime)
{
    local PlayerController PC;
    local Pawn P;
    local xPawn X, T;
    local Weapon W;
    local vector Eye, AimAt, HL, HN;
    local rotator R;
    local Actor A;
    local coords C;
    local name Seq;
    local float Frame, Rate;

    if (Level.NetMode != NM_Client)
        return;
    PC = Level.GetLocalPlayerController();
    if (PC == None)
        return;

    Frames++;
    if (StatStart == 0)
        StatStart = Level.TimeSeconds;
    if (Level.TimeSeconds - StatStart >= 5.0 * Level.TimeDilation)
    {
        foreach DynamicActors(class'xPawn', X)
            if (X != PC.Pawn)
                T = X;
        if (T != None)
            T.GetAnimParams(0, Seq, Frame, Rate);
        W = None;
        if (PC.Pawn != None)
            W = PC.Pawn.Weapon;
        if (W != None)
            W.SuperMaxOutAmmo();
        Log("NBCSTAT t="$Level.TimeSeconds$" fps="$(Frames * Level.TimeDilation / (Level.TimeSeconds - StatStart))
            $" ping="$(4 * PC.PlayerReplicationInfo.Ping)$" shots="$Shots$" anim="$Seq$" frame="$Frame
            $" weapon="$W$" ammo="$AmmoNow(W)$" ready="$int(W != None && W.ReadyToFire(0))$" onbody="$int(bOnBody)$" hold="$int(FireHold > 0)$" sv="$int(VSize(PC.Pawn.Velocity * vect(1,1,0))));
        if (bHead && T != None)
        {
            C = T.GetBoneCoords(T.HeadBone);
            Eye = PC.Pawn.Location + PC.Pawn.EyePosition();
            AimAt = C.Origin + T.HeadHeight * T.HeadScale * C.XAxis;
            A = Trace(HL, HN, Eye + 20000 * Normal(AimAt - Eye), Eye, true);
            Log("NBHEADDBG bone="$T.HeadBone$" org="$(C.Origin - T.Location)$" x="$C.XAxis$" aim="$(AimAt - T.Location)
                $" hit="$A$" hl="$(HL - T.Location)$" hh="$T.HeadHeight$" hr="$T.HeadRadius$" hs="$T.HeadScale
                $" isHead="$int(A == T && ClientHeadShot(T, HL, Normal(AimAt - Eye)))$" ch="$T.CollisionHeight$" cr="$T.CollisionRadius);
        }
        if (bMoveTest && Smooth != None)
            Log("NBSMOOTH t="$Level.TimeSeconds$" role="$Eval2(bTargetRole, "self", "obs")$" "$Smooth.Summary());
        if (bMoveTest && bTargetRole && Mover != None)
            Log("NBMAN t="$Level.TimeSeconds$" "$Mover.ManSummary());
        Frames = 0;
        StatStart = Level.TimeSeconds;
        T = None;
    }

    P = PC.Pawn;
    if (P == None)
        return;
    if (MoveSeed != 0 && Mover == None && PC.Player != None && PC.Player.InteractionMaster != None)
    {
        Mover = NBMoveInteraction(PC.Player.InteractionMaster.AddInteraction(string(class'NBMoveInteraction'), PC.Player));
        if (Mover != None && bTargetRole && bMoveTest)
            Mover.InitMover(MoveSeed, 1.0, self);
        else if (Mover != None && bTargetRole)
            Mover.InitTarget(MoveSeed, 1.0);
        else if (Mover != None)
            Mover.Init(MoveSeed, 3.0);
        Log("NBCSTAT mover="$Mover$" seed="$MoveSeed$" target="$bTargetRole);
    }

    if (bMoveTest)
    {
        if (Smooth == None)
            Smooth = new class'NBSmooth';
        if (bTargetRole)
        {
            // own pawn: client prediction corrected by the server shows up as snaps here
            if (Mover != None && Mover.Man >= 0)
                Smooth.Update(P.Location, DeltaTime, Mover.Man);
        }
        else
        {
            foreach DynamicActors(class'xPawn', X)
                if (X != P && !X.bDeleteMe)
                    T = X;
            if (T == None)
            {
                Smooth.Reset();
                return;
            }
            T.LastRenderTime = Level.TimeSeconds;   // keep it animating under the null renderer
            PC.SetRotation(rotator(T.Location - (P.Location + P.EyePosition())));
            Smooth.Update(T.Location, DeltaTime, CurMan);
            return;
        }
    }

    if (bTargetRole)
    {
        // face the shooter, like a player fighting back
        foreach DynamicActors(class'xPawn', X)
            if (X != P && !X.bDeleteMe)
                PC.SetRotation(rotator(X.Location - (P.Location + P.EyePosition())));
        return;
    }

    if (P != LastPawn)
    {
        LastPawn = P;
        PawnSince = Level.TimeSeconds;
    }
    W = P.Weapon;
    if (W == None || !W.IsA('SniperRifle'))
    {
        if (Level.TimeSeconds > NextSwitch && Level.TimeSeconds - PawnSince > 1.0 * Level.TimeDilation && LGReady(P))
        {
            PC.ConsoleCommand("SwitchWeapon 9");
            NextSwitch = Level.TimeSeconds + 1.0;
        }
        return;
    }

    if (W != LastW)
    {
        LastW = W;
        LastNFT = W.GetFireMode(0).NextFireTime;
    }

    foreach DynamicActors(class'xPawn', X)
        if (X != P && !X.bDeleteMe && X.DrivenVehicle == None)
            T = X;
    if (T == None)
        return;
    // the null renderer never draws the target, and a stock xPawn stops animating when it is not drawn;
    // a real shooter looking at it sees it animate (UTComp's ModernPawn does the same trick)
    T.LastRenderTime = Level.TimeSeconds;

    Eye = P.Location + P.EyePosition();
    if (bHead)
    {
        C = T.GetBoneCoords(T.HeadBone);
        AimAt = C.Origin + T.HeadHeight * T.HeadScale * C.XAxis;
    }
    else if (bMiss)
    {
        if (MissSide == 0)
        {
            MissSide = 1;
            MissGap = MissMin + FRand() * (MissMax - MissMin);
        }
        AimAt = T.Location + MissSide * (T.CollisionRadius + MissGap) * Normal((T.Location - Eye) cross vect(0, 0, 1));
    }
    else
        AimAt = T.Location;
    R = rotator(AimAt - Eye);
    PC.SetRotation(R);

    A = Trace(HL, HN, Eye + 20000 * vector(R), Eye, true);
    bOnBody = (A == T);
    bOnHead = bOnBody && ClientHeadShot(T, HL, vector(R));
    AimDist = VSize(AimAt - Eye);

    // the weapon fired on this client: NextFireTime moves forward
    if (W.GetFireMode(0).NextFireTime != LastNFT)
    {
        if (FireHold > 0 && Level.TimeSeconds - LastShotTime > 0.5 * Level.TimeDilation)
        {
            LastShotTime = Level.TimeSeconds;
            Shots++;
            Log("NBSHOT t="$Level.TimeSeconds$" n="$Shots$" body="$int(bOnBody)$" head="$int(bOnHead)$" aimhead="$int(bHead)
                $" dist="$int(AimDist)$" tv="$int(VSize(T.Velocity))$" ph="$GetEnum(enum'EPhysics', T.Physics)
                $" miss="$int(bMiss)$" gap="$int(ShotGap));
            if (bMiss)
            {
                MissSide = -MissSide;
                MissGap = MissMin + FRand() * (MissMax - MissMin);
            }
        }
        LastNFT = W.GetFireMode(0).NextFireTime;
        PC.bFire = 0;
        FireHold = 0;
        return;
    }

    if (FireHold > 0)
    {
        if (Level.TimeSeconds - FireHold > 0.25 * Level.TimeDilation)
        {
            PC.bFire = 0;
            FireHold = 0;
        }
        return;
    }

    if (bMiss)
    {
        // a clean miss that passes the target (not stopped by a wall in front of it)
        if (A != T && (A == None || VSize(HL - Eye) > AimDist) && W.GetFireMode(0).NextFireTime <= Level.TimeSeconds && W.ReadyToFire(0))
        {
            ShotGap = MissGap;
            PC.bFire = 1;
            FireHold = Level.TimeSeconds;
        }
        return;
    }
    if (bOnBody && (!bHead || bOnHead) && W.GetFireMode(0).NextFireTime <= Level.TimeSeconds && W.ReadyToFire(0))
    {
        PC.bFire = 1;
        FireHold = Level.TimeSeconds;
    }
}

defaultproperties
{
    RemoteRole=ROLE_SimulatedProxy
    bAlwaysRelevant=false
    bOnlyRelevantToOwner=true
    bAlwaysTick=true
    NetUpdateFrequency=1
    MissMin=2
    MissMax=30
}
