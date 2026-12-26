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
const Version = "1.10";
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
// A float cannot hold both days and milliseconds: at 262144 s a tick no longer changes it, the clock stands still and
// nothing is rewound. So at CLOCK_LIMIT the clock and every time taken from it go back by CLOCK_STEP (RebaseClock).
// A power of two and half the limit: the subtraction is exact, no difference between two times changes.
const CLOCK_LIMIT = 2048.0;
const CLOCK_STEP = 1024.0;
// The slack covers the server's correction throttle (180/NetSpeed s), the tick before the correction is sent and a
// client frame. The cap bounds how far from the server's eye a claimed fire start may be.
const PUSH_GRACE_SLACK = 0.05;
const PUSH_GRACE_MAX = 160.0;
// No correction is on its way longer than this, whatever lag the client reports.
const PUSH_GRACE_TIME = 0.35;

// Rewind settings. A host with its own configuration sets them after spawning this actor.
var float PawnCollisionHistoryLength, LinkBeamTraceInterval;
var bool bUseLinkMesh, bSinglePassTimeTravelTrace, bLimitLinkBeamTraces;
// Hitscan shots go back to exactly what the shooter saw (EXACT-STAMP, UTComp V35). Off: 1.9, half a tick off on average.
var bool bExactStamp;
// PUSH-GRACE (UTComp V35): a shot fired while an enemy's hit pushes the shooter may start where the client was, although
// the push already moved it on the server. Trusts the client's position further than without it.
var bool bPushedFireStartGrace;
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
    if (ClientTimeStamp >= CLOCK_LIMIT)
        RebaseClock();
    ClientTimeStamp+=DeltaTime;
            counter+=1;
            StampArray[counter & 255] = ClientTimeStamp; // & is native int math; % is float-only
            AverDT = (9.0*AverDT + DeltaTime) * 0.1;

            // Send the tick count to clients in the rotation of the TimeStamp pawn
            if(countercontroller==none)
                countercontroller = spawn(class'TimeStamp_Controller');

            if(countercontroller != none && countercontroller.Pawn == none)
            {
                P = spawn(countercontroller.PawnClass);
                countercontroller.Possess(P);
            }

            R.Yaw = (counter & 255) << 8;
            R.Pitch = counter & ~255; // (counter/256)*256

            if(countercontroller.Pawn != None)
            {
                // PlayerController's RoundEnded and GameEnded make every pawn a dumb proxy, whose Tick no client runs:
                // the stamp would stand still for the rest of the map (TUS TAM, first round end)
                if(countercontroller.Pawn.RemoteRole != ROLE_SimulatedProxy)
                    countercontroller.Pawn.RemoteRole = ROLE_SimulatedProxy;
                countercontroller.Pawn.SetRotation(R);
            }

            if(ClientTimeStamp > LastReplicatedAverDT + AVERDT_SEND_PERIOD)
            {
                StampInfo.ReplicatedAverDT(AverDT);
                LastReplicatedAverDT = ClientTimeStamp;
            }
}

// Times kept outside this actor and its collision copies (a shot waiting for its refire) are read through Since.
function RebaseClock()
{
    local PawnCollisionCopy C;
    local int i;

    ClientTimeStamp -= CLOCK_STEP;
    LastReplicatedAverDT -= CLOCK_STEP;
    for (i = 0; i < ArrayCount(StampArray); ++i)
        StampArray[i] -= CLOCK_STEP;
    for (C = PCC; C != None; C = C.Next)
        C.ShiftHistory(CLOCK_STEP);
}

// Seconds since TakenAt, a ClientTimeStamp kept by a weapon. One from the future was taken before RebaseClock.
final function float Since(float TakenAt)
{
    if (TakenAt > ClientTimeStamp)
        TakenAt -= CLOCK_STEP;
    return ClientTimeStamp - TakenAt;
}

// COARSE-CLOCK: when a shot started now is due. The engine fires a mode once its NextFireTime has passed, and the
// client's stop follows its start at once. Level.TimeSeconds is a float: after 36 hours on one map (131072 s) it holds
// the same value over several ticks, so a shot due "now" was still waiting when the stop ended it, and never fired.
// Such a shot gets the time one clock step back. While the clock moves every tick the result is Due, unchanged.
static final function float ShotDue(float Due, float Now, float TickTime)
{
    local float Earlier;

    if (Due != Now || TickTime <= 0)
        return Due;
    Earlier = Now - TickTime * 0.5;
    if (Earlier != Now)
        return Due;
    while (Earlier == Now)
    {
        TickTime *= 2;
        Earlier = Now - TickTime * 0.5;
    }
    return Earlier;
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
// the shooter's (traces ignore it) to Delta seconds ago. Moving a copy into place
// with collision on is left to TimeTravelTrace, for only the copies a trace can reach.
function TimeTravelCopies(float Delta, Pawn Shooter)
{
    local PawnCollisionCopy C;

    for(C = PCC; C != None; C = C.Next)
        if(C.CopiedPawn != Shooter)
            C.TimeTravelPawn(Delta);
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
    local bool bCopyInHash;
    local vector BestNormal;

    // Cylinder copies (players on foot) are never moved or given collision. After the
    // usual passes find where the shot stops, each rewound one is tested with
    // TraceThisActor up to that point, and the nearest hit wins. Mesh copies (vehicles)
    // go through placement, for only those this trace passes near, and the TraceActors
    // passes.
    Dir = End - Start;
    DirSizeSq = Dir dot Dir;
    for(C = PCC; C != None; C = C.Next)
    {
        if(C.bPendingPlace && !C.bNativeTrace)
            C.PlaceNear(Start, Dir, DirSizeSq);
        if(C.bCollideActors)
            bCopyInHash = true;
    }

    // Where the shot stops, against anything including placed mesh copies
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
    }
    else
    {
        // First find where the shot stops against anything that isn't lag
        // compensated, then look for a placed copy in front of that point
        foreach Tracer.TraceActors(class'Actor', Other, HitLocation, HitNormal, End, Start)
        {
            if(Other.bWorldGeometry || ((Other.bBlockActors || Other.bProjTarget) && !IsPredicted(Other)))
                break;
            Other = None;
        }
        // Only placed mesh copies can be in the collision hash
        if(bCopyInHash)
        {
            if(Other != None)
                NewEnd = HitLocation;
            else
                NewEnd = End;
            // TraceActors runs this body for every hit, not just copies; for other
            // hits C keeps its last value (None at first), so check it
            foreach Tracer.TraceActors(class'PawnCollisionCopy', C, CopyHitLocation, CopyHitNormal, NewEnd, Start)
            {
                if(C != None && C.CopiedPawn != None && C.CopiedPawn != Shooter)
                {
                    Other = C;
                    HitLocation = CopyHitLocation;
                    HitNormal = CopyHitNormal;
                    break;
                }
            }
        }
    }

    // Rewound cylinder copies in front of that. Each hit shortens the line,
    // so the last one found is the nearest.
    if(Other != None)
        NewEnd = HitLocation;
    else
        NewEnd = End;
    for(C = PCC; C != None; C = C.Next)
        if(C.bPendingPlace && C.bNativeTrace && C.CopiedPawn != None && C.CopiedPawn != Shooter
            && C.NativeTrace(CopyHitLocation, CopyHitNormal, Start, NewEnd))
        {
            HitCopy = C;
            NewEnd = CopyHitLocation;
            BestNormal = CopyHitNormal;
        }
    if(HitCopy == None)
        return Other;
    // Callers map the hit onto the real pawn with CopiedPawn.Location -
    // Location, so move just this copy there. Collision stays off, which makes
    // the move skip the hash and the encroachment check.
    HitCopy.SetLocation(HitCopy.PendingLocation);
    HitLocation = NewEnd;
    HitNormal = BestNormal;
    return HitCopy;
}

// Runs for every hit in the TraceActors loops: final skips the by-name function
// lookup, and one cast replaces each IsA + cast pair
static final function bool IsPredicted(actor A)
{
   local Vehicle V;

   if(A == none || xPawn(A) != None)
       return true;
   //Fix up vehicle a bit, we still wanna predict if its in the list w/o a driver
   V = Vehicle(A);
   return V != None && V.Driver != None;
}

// Whether a NewNet shot may start from the eye position V its client sent. The
// client's eye is smoothed (steps, crouching, view bob) and the server's isn't, so
// the height is judged against the range a smoothed eye can be in. ClientLag is the
// shot's uncapped rewind time (PingDT), about the shooter's round trip.
final function bool IsReasonableFireStart(Pawn P, vector V, float ClientLag)
{
    local vector D;
    local xPawn X;
    local float Extra, PushStart, PushLast, PushSpeed;

    if(P == None)
        return true;

    D = V - P.Location;
    D.Z -= P.BaseEyeHeight;
    if(D.X*D.X + D.Y*D.Y < 1250.0 && Abs(D.Z) < 50.0)
        return true;

    // PUSH-GRACE: a hit that reached the server first pushed the shooter (and put a
    // walking pawn in falling physics, which drops its dodges and most of its control).
    // The client only learns of it from the position correction, about one round trip
    // later, so a shot fired meanwhile starts where the client was without the push.
    // Allow for the drift since the push began, if the client can't have been corrected
    // yet and the start is in sight of the server's eye.
    if(!bPushedFireStartGrace)
        return false;
    X = xPawn(P);
    if(X == None || !OnRecentPush(P, PushStart, PushLast, PushSpeed)
        || Level.TimeSeconds - PushLast > PushGraceTime(P, ClientLag) + AverDT + PUSH_GRACE_SLACK)
        return false;
    Extra = FMin((Level.TimeSeconds - PushStart) * (PushSpeed + X.DodgeSpeedFactor * X.GroundSpeed), PUSH_GRACE_MAX);
    if(Abs(D.Z) >= 50.0 + Extra)
        return false;
    Extra += 35.36;
    if(D.X*D.X + D.Y*D.Y >= Extra*Extra)
        return false;
    return FastTrace(V, P.Location + P.BaseEyeHeight * vect(0,0,1));
}

// How long after a push P's client may still not know of it. ClientLag comes from the client's own stamp, so it counts
// only up to the ping the server has for that player (PlayerReplicationInfo.Ping is in 4 ms steps).
final function float PushGraceTime(Pawn P, float ClientLag)
{
    if(P.PlayerReplicationInfo == None)
        return 0;
    return FMin(ClientLag, FMin(0.004 * P.PlayerReplicationInfo.Ping, PUSH_GRACE_TIME) * Level.TimeDilation);
}

// EXACT-STAMP: what DoTrace adds to a hitscan shot's lag, measured at TakenAt when its report arrived: the server
// time until it fired. Off, as in 1.9: half a tick, and the wait only of a shot the refire timer held back.
final function float ShotWait(float TakenAt, bool bHeld)
{
    if(bExactStamp)
        return Since(TakenAt);
    if(bHeld)
        return Since(TakenAt) + 0.5 * AverDT;
    return 0.5 * AverDT;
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

simulated final function float GetStamp(int stamp)
{
   return StampArray[stamp & 255]; // also keeps a bad (negative) client stamp in range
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
// The pushes (velocity changes from hits) P got lately: when they started, the latest one and the sum of their sizes
// (uu/s). Only a host whose pawn records them can use bPushedFireStartGrace.
delegate bool OnRecentPush(Pawn P, out float Start, out float Last, out float Speed)
{
    return false;
}
// Around a hitscan shot, for a host that tells the player when the server disagrees with the client about a hit.
delegate OnBeginHitCheck(PlayerController PC);
delegate OnHitCheck(PlayerController PC, bool bBelievesHit, Actor BelievedHitActor, Actor Other);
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

static function BeginHitCheck(PlayerController PC)
{
    local TruHistory H;

    H = For(PC);
    if (H != None)
        H.OnBeginHitCheck(PC);
}

static function CheckHit(PlayerController PC, bool bBelievesHit, Actor BelievedHitActor, Actor Other)
{
    local TruHistory H;

    H = For(PC);
    if (H != None)
        H.OnHitCheck(PC, bBelievesHit, BelievedHitActor, Other);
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
    bExactStamp=True
    bPreserveCoreLead=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
