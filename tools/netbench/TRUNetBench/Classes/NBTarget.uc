//-----------------------------------------------------------
// TRUNetBench: scripted target. Faces the shooter and strafes sideways in segments of
// random length, sometimes starting a segment with a dodge or a jump. The sequence comes
// from its own generator, so the same seed gives the same movement in every run.
//-----------------------------------------------------------
class NBTarget extends AIController;

var NBMut M;
var int RandState;
var int Dir;
var float SegEnd, StuckTime;
var vector Anchor, Perp;
var int Dodges, Jumps, Resets;
var float HiddenTime;

function Init(NBMut InM)
{
    M = InM;
    RandState = M.Seed;
    Anchor = M.TargetSpot.Location;
    Perp = M.Perp;
    NextSegment();
}

function float Rand01()
{
    RandState = (RandState * 1103515245 + 12345) & 0x7fffffff;
    return float(RandState) / 2147483647.0;
}

function float Offset()
{
    return (Pawn.Location - Anchor) dot Perp;
}

function NextSegment()
{
    local float R, Off;

    Off = Offset();
    R = Rand01();
    if (Off > M.Leash)
        Dir = -1;
    else if (Off < -M.Leash)
        Dir = 1;
    else if (R < 0.45)
        Dir = -1;
    else if (R < 0.9)
        Dir = 1;
    else
        Dir = 0;
    SegEnd = Level.TimeSeconds + M.MinSeg + Rand01() * (M.MaxSeg - M.MinSeg);

    R = Rand01();
    if (Dir != 0 && Pawn.Physics == PHYS_Walking)
    {
        if (R < M.DodgeChance)
            DoDodge();
        else if (R < M.DodgeChance + M.JumpChance)
        {
            Pawn.Acceleration = Perp * Dir * Pawn.AccelRate;
            if (Pawn.DoJump(false))
                Jumps++;
        }
    }
}

function DoDodge()
{
    local vector X, Y, Z;
    local rotator R;

    R.Yaw = Pawn.Rotation.Yaw;
    GetAxes(R, X, Y, Z);
    if ((Y dot Perp) * Dir > 0)
    {
        if (Pawn.Dodge(DCLICK_Right))
            Dodges++;
    }
    else if (Pawn.Dodge(DCLICK_Left))
        Dodges++;
}

function Tick(float DeltaTime)
{
    local vector Look, Along;
    local rotator R;

    if (Pawn == None || M == None)
        return;

    if (Level.TimeSeconds >= SegEnd || (Offset() * Dir > M.Leash + 50))
        NextSegment();

    if (Dir != 0 && Pawn.Physics == PHYS_Walking && VSize(Pawn.Velocity * vect(1,1,0)) < 60)
    {
        StuckTime += DeltaTime;
        if (StuckTime > 0.3)
        {
            Dir = -Dir;
            StuckTime = 0;
        }
    }
    else
        StuckTime = 0;

    // stay on the strafe line: steer back towards it when pushed off along the shooter axis
    Along = (Anchor - Pawn.Location) - Perp * ((Anchor - Pawn.Location) dot Perp);
    Along.Z = 0;
    if (VSize(Along) > 60)
        Pawn.Acceleration = Normal(Perp * Dir + 0.7 * Normal(Along)) * Pawn.AccelRate;
    else
        Pawn.Acceleration = Perp * Dir * Pawn.AccelRate;

    // out of the shooter's sight (or fell off) for too long: back to the spot
    if (M.ShooterPawn != None && !FastTrace(Pawn.Location, M.ShooterPawn.Location + M.ShooterPawn.EyePosition()))
        HiddenTime += DeltaTime;
    else
        HiddenTime = 0;
    if (HiddenTime > 3.0 || VSize(Along) > 300)
    {
        HiddenTime = 0;
        Resets++;
        Pawn.SetLocation(Anchor);
        Pawn.Velocity = vect(0,0,0);
        Log("NBMOVE reset t="$Level.TimeSeconds$" resets="$Resets);
    }

    if (M.ShooterPawn != None)
        Look = M.ShooterPawn.Location;
    else
        Look = M.ShooterSpot.Location;
    R = rotator((Look - Pawn.Location) * vect(1,1,0));
    SetRotation(R);
    Pawn.SetRotation(R);
    Focus = None;
    FocalPoint = Look;
}

defaultproperties
{
    bIsPlayer=true
    PlayerReplicationInfoClass=Class'XGame.xPlayerReplicationInfo'
}
