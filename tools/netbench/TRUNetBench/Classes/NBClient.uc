//-----------------------------------------------------------
// TRUNetBench: the shooter, runs on the owning client. Every frame it aims exactly at the
// target as the client shows it (the centre of the body, or the head bone of the current
// animation). It fires the LG only when its own trace from the eye hits the target (and the
// head, in head mode), so every logged shot is one the player would call a hit.
// Shots are logged as NBSHOT lines in the client log; server hits are NBHIT lines.
//-----------------------------------------------------------
class NBClient extends Info;

var bool bHead;

var float LastNFT, FireHold, StatStart, NextSwitch;
var int Frames, Shots;
var bool bOnBody, bOnHead;
var float AimDist;
var Weapon LastW;

replication
{
    reliable if (Role == ROLE_Authority)
        bHead;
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
        Log("t="$Level.TimeSeconds$" fps="$(Frames * Level.TimeDilation / (Level.TimeSeconds - StatStart))
            $" ping="$(4 * PC.PlayerReplicationInfo.Ping)$" shots="$Shots$" anim="$Seq$" frame="$Frame, 'NBCSTAT');
        Frames = 0;
        StatStart = Level.TimeSeconds;
        T = None;
    }

    P = PC.Pawn;
    if (P == None)
        return;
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
    bOnHead = bOnBody && T.IsHeadShot(HL, vector(R), 1.0);
    AimDist = VSize(AimAt - Eye);

    // the weapon fired on this client: NextFireTime moves forward
    if (W.GetFireMode(0).NextFireTime != LastNFT)
    {
        if (FireHold > 0)
        {
            Shots++;
            Log("t="$Level.TimeSeconds$" n="$Shots$" body="$int(bOnBody)$" head="$int(bOnHead)$" aimhead="$int(bHead)
                $" dist="$int(AimDist)$" tv="$int(VSize(T.Velocity))$" ph="$GetEnum(enum'EPhysics', T.Physics), 'NBSHOT');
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
