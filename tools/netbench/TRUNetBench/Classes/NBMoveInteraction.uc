//-----------------------------------------------------------
// TRUNetBench: moves the bench shooter like a player on the keyboard. Every input tick it sets the
// strafe axis (aStrafe), the same value a held A/D key produces, so movement goes through the normal
// client prediction and ServerMove path. Segments of 0.2-0.9 s left or right, 25 % of them start with
// a dodge (double tap), 20 % are followed by a 0.3 s stop. More than 100 uu sideways from where it started,
// the next segment goes back. Same seed = same key sequence.
//-----------------------------------------------------------
class NBMoveInteraction extends Interaction;

var int RandState;
var int Dir;            // -1 left, 1 right, 0 none
var float SegEnd, TapStart;
var bool bDodgeTap;
var float StartAt;
var int Segments, Dodges;
var vector Home;
var bool bHomeSet;

function Init(int Seed, float Delay)
{
    RandState = Seed;
    StartAt = ViewportOwner.Actor.Level.TimeSeconds + Delay;
}

function float Rand01()
{
    RandState = (RandState * 1103515245 + 12345) & 0x7fffffff;
    return float(RandState) / 2147483647.0;
}

function NextSegment(float Now, float Off)
{
    Segments++;
    if (Dir != 0 && Rand01() < 0.2)
    {
        Dir = 0;
        SegEnd = Now + 0.3;
        return;
    }
    if (Off > 100)
        Dir = -1;
    else if (Off < -100)
        Dir = 1;
    else if (Rand01() < 0.5)
        Dir = -1;
    else
        Dir = 1;
    SegEnd = Now + 0.2 + 0.7 * Rand01();
    bDodgeTap = Rand01() < 0.25;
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
    if (Now >= SegEnd || Off * Dir > 180)
        NextSegment(Now, Off);

    // a dodge is press 0.06 s, release 0.06 s, press again (PlayerInput sees the double tap)
    Since = Now - TapStart;
    if (Dir == 0 || (bDodgeTap && Since > 0.06 * PC.Level.TimeDilation && Since < 0.12 * PC.Level.TimeDilation))
        return;
    PC.aStrafe += Dir * 6000.0;
}

defaultproperties
{
    bActive=false
    bRequiresTick=true
}
