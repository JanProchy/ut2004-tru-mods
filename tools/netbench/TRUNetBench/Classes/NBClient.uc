//-----------------------------------------------------------
// TRUNetBench: the shooter, runs on the owning client. Every frame it aims exactly at the
// target as the client shows it (the centre of the body, or the head bone of the current
// animation). It fires the LG only when its own trace from the eye hits the target (and the
// head, in head mode), so every logged shot is one the player would call a hit.
// Shots are logged as NBSHOT lines in the client log; server hits are NBHIT lines.
//-----------------------------------------------------------
class NBClient extends Info;

var bool bHead;
var int MoveSeed;
var bool bTargetRole;        // this client is the BenchTarget: it only moves and faces the shooter
var NBMoveInteraction Mover;

var float LastNFT, FireHold, StatStart, NextSwitch;
var int Frames, Shots;
var bool bOnBody, bOnHead;
var float AimDist;
var Weapon LastW;
var float LastShotTime;   // some netcodes move the fire timer several times per shot (HexedNET)

replication
{
    reliable if (Role == ROLE_Authority)
        bHead, MoveSeed, bTargetRole;
}

// Pawn.IsHeadShot is not simulated, so it never runs on a client for other players' pawns. Same math here,
// using the bones of the animation the client is showing.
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
        if (Mover != None && bTargetRole)
            Mover.InitTarget(MoveSeed, 1.0);
        else if (Mover != None)
            Mover.Init(MoveSeed, 3.0);
        Log("NBCSTAT mover="$Mover$" seed="$MoveSeed$" target="$bTargetRole);
    }

    if (bTargetRole)
    {
        // face the shooter, like a player fighting back
        foreach DynamicActors(class'xPawn', X)
            if (X != P && !X.bDeleteMe)
                PC.SetRotation(rotator(X.Location - (P.Location + P.EyePosition())));
        return;
    }

    W = P.Weapon;
    if (W == None || !W.IsA('SniperRifle'))
    {
        if (Level.TimeSeconds > NextSwitch)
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
                $" dist="$int(AimDist)$" tv="$int(VSize(T.Velocity))$" ph="$GetEnum(enum'EPhysics', T.Physics));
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
}
