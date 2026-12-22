class TruHistory extends ReplicationInfo;

var bool bLimitGroundHeadHeight;
// Lightning Gun and Classic Sniper, walking victim: the extra headshot tolerance does not reach further
// below the server's head centre than this many head radii. 0 = no limit (v15). Candidate 1.0, pending NetBench, see
// tools/netbench/studies/trust-head.
var float GroundHeadDrop;
// Hitscan claims on a walking target (Lightning Gun, Classic Sniper, Shock beams): a hit that only the time search
// or the near-miss tolerance found counts only within this many uu of the top of the target's collision cylinder.
// 0 = anywhere (v15). Refuses such hits at body height, honest ones too. Candidate 30, pending NetBench: tools/netbench/studies/trust-body.
var float WalkClaimZone;
var bool bTestLog;
// Shown to players. Release N (package TRUnet_vN) is version 1.N.
const Version = "1.9";
var bool bCommandAdded;
var bool bPreserveCoreLead;
var int SampleFrames;
var float SampleTime, MaxFrame;

var PawnCollisionCopy PCC;
var TimeStamp StampInfo;
var Controller CounterController;
var FakeProjectileManager FPM;
var int Counter;
var float StampArray[256], ClientTimeStamp, AverDT, LastReplicatedAverDT;
var bool bLegacyTrig;
var int ProjectileContacts;
const AVERDT_SEND_PERIOD = 4.0;

// Rewind settings. A host with its own configuration sets them after spawning this actor.
var float PawnCollisionHistoryLength, LinkBeamTraceInterval;
var bool bUseLinkMesh, bPlaceCopiesNearTracesOnly, bSinglePassTimeTravelTrace, bLimitLinkBeamTraces;
var bool bChargedWeaponsNoSpawnProtection;
var bool bRewind;
var TruServerInfo ServerInfo;
// The host's look (TruLook). None: the stock look.
var class<TruLook> Look;
// Players on a lift are sent to the others as often as players on the floor (TruLiftRider). Off: the engine's 0.09 s.
var bool bLiftRiders;
var TruLiftRider Riders;

replication
{
    reliable if (Role == ROLE_Authority)
        bTestLog, bPreserveCoreLead, Look;
}

static simulated function float CoreLead(Projectile Core, string Result, vector Delta)
{
    local TruHistory H;
    local float Lead;

    foreach Core.DynamicActors(class'TruHistory', H)
    {
        if (H.bPreserveCoreLead)
            Lead = FClamp(-(Delta dot Normal(Core.Velocity)), 0, 0.20 * Core.Level.TimeDilation * VSize(Core.Velocity));
        if (H.bTestLog)
            Log("TUSNET core t="$Core.Level.TimeSeconds$" result="$Result$" offsetUU="$VSize(Delta)$" leadUU="$Lead);
        break;
    }
    return Lead;
}

static simulated function LogBeam(Pawn Shooter, Actor Hit, vector Start, vector Aim)
{
    local TruHistory H;
    local string Detail;

    if (Shooter == None || Shooter.PlayerReplicationInfo == None)
        return;
    foreach Shooter.DynamicActors(class'TruHistory', H)
    {
        if (!H.bTestLog)
            return;
        if (ShockProjectile(Hit) != None)
            Detail = " core="$Hit.Location$" own="$(Hit.Instigator == Shooter);
        Log("TUSNET beam t="$Shooter.Level.TimeSeconds$" pid="$Shooter.PlayerReplicationInfo.PlayerID
            $" start="$Start$" aim="$Aim$" hit="$Hit$Detail);
        break;
    }
}

static function TruHistory BeginContact(Projectile Source)
{
    local TruHistory H;

    if (Source.Level.NetMode != NM_Client)
        foreach Source.DynamicActors(class'TruHistory', H)
        {
            ++H.ProjectileContacts;
            return H;
        }
    return None;
}

static function string VersionText()
{
    return Version;
}

simulated function AddConsoleCommand()
{
    local PlayerController PC;

    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.Player == None || PC.Player.InteractionMaster == None)
        return;
    bCommandAdded = true;
    PC.Player.InteractionMaster.AddInteraction(string(class'TruInteraction'), PC.Player);
}

simulated function PostBeginPlay()
{
    Super.PostBeginPlay();
    default.bLegacyTrig = int(Level.EngineVersion) < 3374;
    class'TruSettings'.static.Get();
    if (Role == ROLE_Authority)
    {
        StampInfo = Spawn(class'TimeStamp');
        ServerInfo = Spawn(class'TruServerInfo');
    }
}

simulated function Tick(float DeltaTime)
{
    local Pawn P;
    local rotator R;
    local int i;

    if (Level.NetMode == NM_Client)
    {
        if (FPM == None)
            FPM = Spawn(class'FakeProjectileManager');
        if (!bCommandAdded)
            AddConsoleCommand();
        return;
    }
    if (bTestLog)
    {
        ++SampleFrames;
        SampleTime += DeltaTime;
        MaxFrame = FMax(MaxFrame, DeltaTime);
        if (SampleTime >= 15)
        {
            Log("TUSNET tick t="$Level.TimeSeconds$" players="$Level.Game.NumPlayers
                $" hz="$(SampleFrames * Level.TimeDilation / SampleTime)$" maxFrameMs="$(1000 * MaxFrame / Level.TimeDilation));
            SampleFrames = 0;
            SampleTime = 0;
            MaxFrame = 0;
        }
    }
    // A host that turned its enhanced netcode off still uses this actor for its callbacks.
    if (!bRewind)
        return;
    if (bLiftRiders)
        UpdateRiders();
    ClientTimeStamp+=DeltaTime;
            counter+=1;
            StampArray[counter%256] = ClientTimeStamp;
            AverDT = (9.0*AverDT + DeltaTime) * 0.1;

            // Send the tick count to clients in the rotation of the TimeStamp pawn
            if(countercontroller==none)
                countercontroller = spawn(class'TimeStamp_Controller');

            if(countercontroller != none && countercontroller.Pawn == none)
            {
                P = spawn(countercontroller.PawnClass);
                countercontroller.Possess(P);
            }

            R.Yaw = (counter%256)*256;
            i=counter/256;
            R.Pitch = i*256;

            if(countercontroller.Pawn != None)
                countercontroller.Pawn.SetRotation(R);

            if(ClientTimeStamp > LastReplicatedAverDT + AVERDT_SEND_PERIOD)
            {
                StampInfo.ReplicatedAverDT(AverDT);
                LastReplicatedAverDT = ClientTimeStamp;
            }
}

function UpdateRiders()
{
    local Controller C;
    local TruLiftRider R, Prev, After;

    for (R = Riders; R != None; R = After)
    {
        After = R.Next;
        if (R.Rider != None && R.Rider.Health > 0 && R.Rider.Controller != None)
        {
            if (!class'TruLiftRider'.static.Rides(R.Rider))
                R.Lift = None;      // got off or jumped: no client may use what was sent before
            Prev = R;
            continue;
        }
        if (Prev == None)
            Riders = After;
        else
            Prev.Next = After;
        R.Destroy();
    }
    for (C = Level.ControllerList; C != None; C = C.NextController)
    {
        if (!class'TruLiftRider'.static.Rides(C.Pawn))
            continue;
        for (R = Riders; R != None && R.Rider != C.Pawn; R = R.Next)
            continue;
        if (R == None)
        {
            R = Spawn(class'TruLiftRider',,, C.Pawn.Location);
            if (R == None)
                continue;
            R.Rider = C.Pawn;
            R.Next = Riders;
            Riders = R;
        }
        R.Update();
    }
}

function SpawnCollisionCopy(Pawn Other)
{

    if(PCC==None)
    {
        PCC = Spawn(class'PawnCollisionCopy');
        PCC.SetPawn(Other);
    }
    else
        PCC.AddPawnToList(Other);

}

function RemoveOldPawns()
{
    PCC = PCC.RemoveOldPawns();
}

function ListPawns()
{
    local PawnCollisionCopy PCC2;
    for(PCC2=PCC; PCC2!=None; PCC2=PCC2.Next)
       PCC2.Identify();
}

// Lag compensation for the NewNet weapons. Rewinds every collision copy except
// the shooter's (traces ignore it) to Delta seconds ago and moves it into place
// with collision on. With bPlaceCopiesNearTracesOnly, that last step is left to
// TimeTravelTrace, for only the copies a trace can reach.
function TimeTravelCopies(float Delta, Pawn Shooter)
{
    local PawnCollisionCopy C;

    for(C = PCC; C != None; C = C.Next)
        if(C.CopiedPawn != Shooter)
        {
            C.TimeTravelPawn(Delta);
            if(!bPlaceCopiesNearTracesOnly && C.bPendingPlace)
                C.Place();
        }
}

function UnTimeTravelCopies()
{
    local PawnCollisionCopy C;

    for(C = PCC; C != None; C = C.Next)
        C.TurnOffCollision();
}

// Returns the first rewound copy (other than the shooter's) in front of anything
// that isn't lag compensated, otherwise whatever stopped the trace.
function Actor TimeTravelTrace(Actor Tracer, Pawn Shooter, out vector HitLocation, out vector HitNormal, vector End, vector Start)
{
    local PawnCollisionCopy C, HitCopy;
    local Actor Other;
    local vector Dir, NewEnd, CopyHitLocation, CopyHitNormal;
    local float DirSizeSq;

    if(bPlaceCopiesNearTracesOnly)
    {
        Dir = End - Start;
        DirSizeSq = Dir dot Dir;
        for(C = PCC; C != None; C = C.Next)
            if(C.bPendingPlace)
                C.PlaceNear(Start, Dir, DirSizeSq);
    }

    HitLocation = vect(0,0,0);
    HitNormal = vect(0,0,0);

    if(bSinglePassTimeTravelTrace)
    {
        // Hits come back nearest first, so the first copy in front of anything
        // that stops the shot is the one a second trace would have found
        foreach Tracer.TraceActors(class'Actor', Other, HitLocation, HitNormal, End, Start)
        {
            C = PawnCollisionCopy(Other);
            if(C != None)
            {
                if(C.CopiedPawn != None && C.CopiedPawn != Shooter)
                    break;
            }
            else if(Other.bWorldGeometry || ((Other.bBlockActors || Other.bProjTarget) && !IsPredicted(Other)))
                break;
            Other = None;
        }
        return Other;
    }

    // First find where the shot stops against anything that isn't lag
    // compensated, then look for a copy in front of that point
    foreach Tracer.TraceActors(class'Actor', Other, HitLocation, HitNormal, End, Start)
    {
        if(Other.bWorldGeometry || ((Other.bBlockActors || Other.bProjTarget) && !IsPredicted(Other)))
            break;
        Other = None;
    }
    if(Other != None)
        NewEnd = HitLocation;
    else
        NewEnd = End;

    foreach Tracer.TraceActors(class'PawnCollisionCopy', C, CopyHitLocation, CopyHitNormal, NewEnd, Start)
    {
        if(C != None && C.CopiedPawn != None && C.CopiedPawn != Shooter)
        {
            HitCopy = C;
            break;
        }
    }
    if(HitCopy == None)
        return Other;

    HitLocation = CopyHitLocation;
    HitNormal = CopyHitNormal;
    return HitCopy;
}

static function bool IsPredicted(actor A)
{
   if(A == none || A.IsA('xPawn'))
       return true;
   //Fix up vehicle a bit, we still wanna predict if its in the list w/o a driver
   if((A.IsA('Vehicle') && Vehicle(A).Driver!=None))
       return true;
   return false;
}

// Whether a NewNet shot may start from the eye position V its client sent. The
// client's eye is smoothed (steps, crouching, view bob) and the server's isn't, so
// the height is judged against the range a smoothed eye can be in.
final function bool IsReasonableFireStart(Pawn P, vector V)
{
    local vector D;

    if(P == None)
        return true;

    D = V - P.Location;
    D.Z -= P.BaseEyeHeight;
    return D.X*D.X + D.Y*D.Y < 1250.0 && Abs(D.Z) < 50.0;
}

// WalkClaimZone: may the time search or the near-miss tolerance accept a claimed hit on Target at PawnHitLocation
// (moved onto the real pawn)?
function bool ClaimHitAllowed(Actor Target, vector PawnHitLocation)
{
    local Pawn P;

    P = Pawn(Target);
    if (WalkClaimZone <= 0 || P == None || P.Physics != PHYS_Walking)
        return true;
    return PawnHitLocation.Z - P.Location.Z >= P.CollisionHeight - WalkClaimZone;
}

simulated function float GetStamp(int stamp)
{
   return StampArray[stamp%256];
}

static final function int AlignAngle(int Angle)
{
    if (class'TruHistory'.default.bLegacyTrig)
        return (Angle + 3) & ~3;
    return Angle;
}

static final function rotator AlignToView(rotator R)
{
    if (class'TruHistory'.default.bLegacyTrig)
    {
        R.Pitch = (R.Pitch + 3) & ~3;
        R.Yaw = (R.Yaw + 3) & ~3;
    }
    return R;
}

// Vector(R), but before 3374 with R rounded to the nearest multiple of 4 instead of
// down. Aim that went through rotator(vector(Aim)) comes back a unit short of the
// aligned angle, and this recovers it exactly.
static final function vector AimVector(rotator R)
{
    if (class'TruHistory'.default.bLegacyTrig)
    {
        R.Pitch = (R.Pitch + 2) & ~3;
        R.Yaw = (R.Yaw + 2) & ~3;
    }
    return Vector(R);
}

// rotator(Dir), but rounded to the nearest step Vector() can point along: a
// multiple of 4 before 3374, a single unit on 3374. rotator() truncates and scales by
// 65535 instead of 65536.

// What a host can bind. Unbound, nothing is counted or awarded and third person aims along the pawn.
// Awards: AirRocket, Torpedo, AirSnot, Shredded, EagleEye, Bullseye, Impressive, MostImpressive. The host plays the sound.
delegate OnWeaponFired(Weapon W, int Mode, int Amount);
delegate OnShockCombo(Pawn Shooter, Pawn CoreOwner);
delegate OnShotStat(Controller C, bool bAlt, int Index, int Amount);
delegate OnAward(Controller C, name AwardName, float Volume, float Duration);
delegate rotator OnAdjust3pAim(PlayerController PC, vector Start)
{
    return PC.Pawn.Rotation;
}
delegate bool OnMuzzleTip(Pawn P, out vector Tip)
{
    return false;
}

// After a round reset (Onslaught): drop the stamp pawn, Tick makes a new one.
function ResetStamps()
{
    if (CounterController == None)
        return;
    if (CounterController.Pawn != None)
    {
        CounterController.Pawn.Unpossessed();
        CounterController.Pawn.Destroy();
        CounterController.Pawn = None;
    }
    CounterController.Destroy();
    CounterController = None;
}

static simulated function TruHistory For(Actor A)
{
    local TruHistory H;

    if (A != None)
        foreach A.DynamicActors(class'TruHistory', H)
            return H;
    return None;
}

function CountShot(Controller C, bool bAlt, int Index, int Amount)
{
    OnShotStat(C, bAlt, Index, Amount);
}

static function Award(Controller C, name AwardName, float Volume, float Duration)
{
    local TruHistory H;

    H = For(C);
    if (H != None)
        H.OnAward(C, AwardName, Volume, Duration);
}

static simulated function rotator Adjust3pAim(PlayerController PC, vector Start)
{
    local TruHistory H;

    H = For(PC);
    if (H != None)
        return H.OnAdjust3pAim(PC, Start);
    return PC.Pawn.Rotation;
}

static simulated function bool MuzzleTip(Pawn P, out vector Tip)
{
    local TruHistory H;

    H = For(P);
    return H != None && H.OnMuzzleTip(P, Tip);
}

defaultproperties
{
    PawnCollisionHistoryLength=0.35
    LinkBeamTraceInterval=0.020
    bUseLinkMesh=True
    bRewind=True
    bLiftRiders=True
    bPreserveCoreLead=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
