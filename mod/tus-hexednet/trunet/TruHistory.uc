class TruHistory extends ReplicationInfo;

var bool bLimitGroundHeadHeight;
var bool bTestLog;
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
const PawnCollisionHistoryLength = 0.35;
const bUseLinkMesh = true;
const bPlaceCopiesNearTracesOnly = false;
const bSinglePassTimeTravelTrace = false;
const bLimitLinkBeamTraces = false;
const LinkBeamTraceInterval = 0.020;

replication
{
    reliable if (Role == ROLE_Authority)
        bTestLog, bPreserveCoreLead;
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

simulated function PostBeginPlay()
{
    Super.PostBeginPlay();
    default.bLegacyTrig = int(Level.EngineVersion) < 3374;
    if (Role == ROLE_Authority)
        StampInfo = Spawn(class'TimeStamp');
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
    // V34 stamp
}

// V34 trace
