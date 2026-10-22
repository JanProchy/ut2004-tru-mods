//-----------------------------------------------------------
// TRUNetBench: moves the bench shooter like a player on the keyboard. Every input tick it sets the
// strafe axis (aStrafe), the same value a held A/D key produces, so movement goes through the normal
// client prediction and ServerMove path. Segments of 0.2-0.9 s left or right, 25 % of them start with
// a dodge (double tap), 20 % are followed by a 0.3 s stop. More than 100 uu sideways from where it started,
// the next segment goes back. Same seed = same key sequence.
// As a player-controlled target (InitTarget) it moves like the scripted bot target: segments 0.25-1.0 s,
// 30 % dodges, 15 % jumps, 10 % stops, back towards the spot beyond 300 uu.
//-----------------------------------------------------------
class NBMoveInteraction extends Interaction;

var int RandState;
var int Dir;            // -1 left, 1 right, 0 none
var float SegEnd, TapStart;
var bool bDodgeTap;
var float StartAt;
var int Segments, Dodges;
var vector Home;
var float Center, TurnBack, DodgeChance, JumpChance, StopChance, MinSeg, MaxSeg;
var bool bJumpNow;
var bool bHomeSet;

function Init(int Seed, float Delay)
{
    RandState = Seed;
    StartAt = ViewportOwner.Actor.Level.TimeSeconds + Delay;
}

function InitTarget(int Seed, float Delay)
{
    Init(Seed, Delay);
    Center = 300;
    TurnBack = 450;
    DodgeChance = 0.30;
    JumpChance = 0.15;
    StopChance = 0.10;
    MinSeg = 0.25;
    MaxSeg = 1.0;
}

function float Rand01()
{
    RandState = (RandState * 1103515245 + 12345) & 0x7fffffff;
    return float(RandState) / 2147483647.0;
}

function NextSegment(float Now, float Off)
{
    local float R;

    Segments++;
    if (Dir != 0 && Rand01() < StopChance)
    {
        Dir = 0;
        SegEnd = Now + 0.3;
        return;
    }
    if (Off > Center)
        Dir = -1;
    else if (Off < -Center)
        Dir = 1;
    else if (Rand01() < 0.5)
        Dir = -1;
    else
        Dir = 1;
    SegEnd = Now + MinSeg + (MaxSeg - MinSeg) * Rand01();
    R = Rand01();
    bDodgeTap = R < DodgeChance;
    bJumpNow = !bDodgeTap && R < DodgeChance + JumpChance;
    TapStart = Now;
    if (bDodgeTap)
        Dodges++;
}

function Tick(float DeltaTime)
{
    local PlayerController PC;
    local float Now, Since, Off;
    local vector X, Y, Z;
    local rotator R;

    PC = ViewportOwner.Actor;
    if (PC == None || PC.Pawn == None)
        return;
    Now = PC.Level.TimeSeconds;
    if (Now < StartAt)
        return;
    if (!bHomeSet)
    {
        Home = PC.Pawn.Location;
        bHomeSet = true;
    }
    R.Yaw = PC.Rotation.Yaw;
    GetAxes(R, X, Y, Z);
    Off = (PC.Pawn.Location - Home) dot Y;
    if (Now >= SegEnd || Off * Dir > TurnBack)
        NextSegment(Now, Off);
    if (bJumpNow && Dir != 0)
    {
        PC.bPressedJump = true;
        bJumpNow = false;
    }

    // a dodge is press 0.06 s, release 0.06 s, press again (PlayerInput sees the double tap)
    Since = Now - TapStart;
    if (Dir == 0 || (bDodgeTap && Since > 0.06 * PC.Level.TimeDilation && Since < 0.12 * PC.Level.TimeDilation))
        return;
    PC.aStrafe += Dir * 6000.0;
}

defaultproperties
{
    Center=100
    TurnBack=180
    DodgeChance=0.25
    JumpChance=0
    StopChance=0.2
    MinSeg=0.2
    MaxSeg=0.9
    bActive=false
    bRequiresTick=true
}
