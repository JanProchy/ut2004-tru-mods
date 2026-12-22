//-----------------------------------------------------------
// TRUNetBench: moves the bench shooter like a player on the keyboard. Every input tick it sets the
// strafe axis (aStrafe), the same value a held A/D key produces, so movement goes through the normal
// client prediction and ServerMove path. Segments of 0.2-0.9 s left or right, 25 % of them start with
// a dodge (double tap), 20 % are followed by a 0.3 s stop. More than 100 uu sideways from where it started,
// the next segment goes back. Same seed = same key sequence.
// As a player-controlled target (InitTarget) it moves like the scripted bot target: segments 0.25-1.0 s,
// 30 % dodges, 15 % jumps, 10 % stops, back towards the spot beyond 300 uu.
// As the moving player of the smoothness test (InitMover) it cycles through every kind of move a TAM player
// makes: run (forward/back), strafe, jump, double jump, dodge, dodge jump, wall dodge, wall dodge jump.
// In a duel (InitDuel) both players move: every maneuver except the wall ones on open floor, or only wall dodges
// and wall dodge jumps for the player beside the wall. Launches head back to the spot, so nobody leaves the arena.
// On a lift or on jump pads (InitRide) it strafes and jumps in the middle of the platform, or runs to the nearest pad
// after every landing, one time in four with a jump on the way. The maneuver is run on the ground and jump in the air;
// the ok count of jump is the throws by a pad, or the landings on the lift.
//-----------------------------------------------------------
class NBMoveInteraction extends Interaction;

// smoothness test: maneuvers (the order is the index logged by NBSmooth and NBMAN)
const M_RUN = 0;
const M_STRAFE = 1;
const M_JUMP = 2;
const M_DJUMP = 3;
const M_DODGE = 4;
const M_DODGEJUMP = 5;
const M_WALLDODGE = 6;
const M_WALLDODGEJUMP = 7;
var bool bMover;
var bool bOpenFloor, bWallOnly;     // duel: no wall maneuvers / nothing but wall maneuvers
var NBClient Client;            // reports the maneuver to the server (the observer sees which one is running)
var int Man, MDir, WallSide;
var float ManStart, ManEnd, PhaseAt, TapAt;
var int Phase;
var bool bJumped2, bChecked;
var bool bRide, bPads, bWasUp;
var float RideJump;
var float WallDist;
var int ManCount[8], ManOk[8];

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
var int Probe, LaneYaw;
var vector LaneHome;
var float NextProbe;
var bool bShooterLane;
var int DepthDir;
var float DepthAxis;       // strength of the forward/back key in SteerShooter
// Strafing while facing the other player drifts backwards (a dodge runs along the tangent, 400 uu sideways at 1600 uu add
// 50 uu of distance), and a push goes the same way: hold the distance with the forward/back keys.
var bool bHoldDepth;
var float DepthReady;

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

// knockback test: strafes without dodges or jumps, so rockets hit it and every push stands out, and walks back to its line
function InitKnock(int Seed, float Delay)
{
    InitTarget(Seed, Delay);
    DodgeChance = 0;
    JumpChance = 0;
    StopChance = 0;
    MinSeg = 0.8;
    MaxSeg = 1.8;
    DepthAxis = 6000;
}

function InitMover(int Seed, float Delay, NBClient C)
{
    Init(Seed, Delay);
    bMover = true;
    Client = C;
    Center = 220;
    Man = -1;
}

function InitDuel(int Seed, float Delay, NBClient C, bool bWall)
{
    InitMover(Seed, Delay, C);
    bWallOnly = bWall;
    bOpenFloor = !bWall;
}

function InitRide(int Seed, float Delay, NBClient C, bool bJumpPads)
{
    InitMover(Seed, Delay, C);
    bRide = true;
    bPads = bJumpPads;
}

// hold the keys that lead along D (a player's view turns, so the direction is split over both axes)
function Steer(PlayerController PC, vector D, vector X, vector Y)
{
    D = Normal(D * vect(1,1,0));
    if (Abs(D dot Y) > 0.25)
        PC.aStrafe += 6000.0 * (D dot Y);
    if (Abs(D dot X) > 0.25)
        PC.aBaseY += 6000.0 * (D dot X);
}

function RideTick(PlayerController PC, float Now, vector X, vector Y)
{
    local Pawn P;
    local JumpPad J, Pad;
    local LiftCenter L;
    local vector D;
    local bool bUp;
    local float Off;

    P = PC.Pawn;
    bUp = P.Physics == PHYS_Falling;
    if (Man == -1 || bUp != bWasUp)
    {
        Man = M_RUN;
        if (bUp)
            Man = M_JUMP;
        ManCount[Man]++;
        if (bPads && bUp && VSize(P.Velocity * vect(1,1,0)) > 600)
            ManOk[M_JUMP]++;
        else if (!bPads && bWasUp && !bUp && Mover(P.Base) != None)
            ManOk[M_JUMP]++;
        if (Client != None)
            Client.ServerManeuver(Man);
        bWasUp = bUp;
        // the next jump: on the way to one pad in four, on the lift every 0.6-2.0 s
        if (!bUp)
        {
            RideJump = Now + 0.6 + 1.4 * Rand01();
            if (bPads)
            {
                RideJump = Now + 1000;
                if (Rand01() < 0.25)
                    RideJump = Now + 0.1 + 0.3 * Rand01();
            }
        }
    }
    if (!bUp && Now >= RideJump)
    {
        PC.bPressedJump = true;
        RideJump = Now + 1000;
    }
    if (bPads)
    {
        if (bUp)
            return;     // no air control: the pad throws it to its target
        foreach P.AllActors(class'JumpPad', J)
            if (Pad == None || VSize(J.Location - P.Location) < VSize(Pad.Location - P.Location))
                Pad = J;
        if (Pad != None)
            Steer(PC, Pad.Location - P.Location, X, Y);
        return;
    }
    foreach P.AllActors(class'LiftCenter', L)
        break;
    if (L == None)
        return;
    D = (P.Location - L.Location) * vect(1,1,0);
    if (VSize(D) > 90)
    {
        Steer(PC, -D, X, Y);
        return;
    }
    Off = D dot Y;
    if (Now >= SegEnd || Off * Dir > 50)
    {
        if (Off > 25) Dir = -1;
        else if (Off < -25) Dir = 1;
        else if (Rand01() < 0.5) Dir = -1;
        else Dir = 1;
        SegEnd = Now + 0.3 + 0.5 * Rand01();
    }
    PC.aStrafe += Dir * 6000.0;
}

function float WallTrace(PlayerController PC, vector From, vector Dir)
{
    local vector HL, HN;

    if (PC.Pawn.Trace(HL, HN, From + Dir * 700, From, false) == None)
        return 9999;
    return VSize((HL - From) * vect(1,1,0));
}

function NextManeuver(PlayerController PC, float Now, float Off, float Fwd)
{
    local float R, Edge;

    R = Rand01();
    if (bWallOnly)
        Man = M_WALLDODGE + Min(int(R * 2), 1);
    else if (bOpenFloor)
        Man = Min(int(R * 6), 5);
    else
        Man = int(R * 8);
    if (Man > 7) Man = 7;
    if (Abs(Fwd) > 250)     // back to the line, see bHoldDepth
        Man = M_RUN;
    if ((Man == M_WALLDODGE || Man == M_WALLDODGEJUMP) && WallSide == 0)
        Man = M_DODGE;
    Edge = Center;
    if (bOpenFloor && Man >= M_JUMP)
        Edge = 80;      // a dodge jump carries about 600 uu
    if (Man == M_RUN)
    {
        if (Fwd > 180) MDir = -1;
        else if (Fwd < -180) MDir = 1;
        else if (Rand01() < 0.5) MDir = -1;
        else MDir = 1;
    }
    else if (Off > Edge) MDir = -1;
    else if (Off < -Edge) MDir = 1;
    else if (Rand01() < 0.5) MDir = -1;
    else MDir = 1;
    if (Man == M_WALLDODGE || Man == M_WALLDODGEJUMP)
        MDir = WallSide;
    ManStart = Now;
    ManEnd = Now + 0.5 + 0.5 * Rand01();
    if (Man >= M_JUMP)
        ManEnd = Now + 1.6;
    if (Man >= M_WALLDODGE)
        ManEnd = Now + 2.8;
    Phase = 0;
    PhaseAt = Now;
    bJumped2 = false;
    bChecked = false;
    ManCount[Man]++;
    if (Client != None)
        Client.ServerManeuver(Man);
}

// a double tap like on the keyboard: release, press, release, press (PlayerInput sees two edges)
function bool TapHeld(float Since, float Dil)
{
    if (Since < 0.08 * Dil) return false;
    if (Since < 0.14 * Dil) return true;
    if (Since < 0.20 * Dil) return false;
    return true;
}

function MoverTick(PlayerController PC, float Now, vector X, vector Y)
{
    local float Off, Fwd, Since, Dil, Lat;
    local Pawn P;
    local bool bHold;

    P = PC.Pawn;
    Dil = PC.Level.TimeDilation;
    if (WallSide == 0 && Man == -1)
    {
        // the wall the server picked the spot for: nearer side within 600 uu
        WallDist = FMin(WallTrace(PC, Home, Y), WallTrace(PC, Home, -Y));
        if (WallTrace(PC, Home, Y) < 600 && WallTrace(PC, Home, Y) <= WallTrace(PC, Home, -Y)) WallSide = 1;
        else if (WallTrace(PC, Home, -Y) < 600) WallSide = -1;
        Log("NBMAN wall side="$WallSide$" dist="$int(WallDist));
    }
    Off = (P.Location - Home) dot Y;
    Fwd = (P.Location - Home) dot X;
    Lat = P.Velocity dot Y;
    if (Man == -1 || Now >= ManEnd || (Man >= M_JUMP && Phase >= 9 && P.Physics == PHYS_Walking))
    {
        NextManeuver(PC, Now, Off, Fwd);
        return;
    }
    Since = Now - PhaseAt;
    switch (Man)
    {
    case M_RUN:
        PC.aBaseY += MDir * 6000.0;
        break;
    case M_STRAFE:
        PC.aStrafe += MDir * 6000.0;
        break;
    case M_JUMP:
    case M_DJUMP:
        PC.aStrafe += MDir * 6000.0;
        if (Phase == 0 && P.Physics == PHYS_Walking)
        {
            PC.bPressedJump = true;
            Phase = 1;
            PhaseAt = Now;
        }
        else if (Phase == 1 && P.Physics == PHYS_Falling)
        {
            if (Man == M_JUMP) Phase = 9;
            else if (P.Velocity.Z < 40 && !bJumped2)
            {
                PC.bPressedJump = true;
                bJumped2 = true;
                ManOk[Man]++;
                Phase = 9;
            }
        }
        break;
    case M_DODGE:
    case M_DODGEJUMP:
        bHold = TapHeld(Since, Dil);
        if (bHold)
            PC.aStrafe += MDir * 6000.0;
        if (!bChecked && Since > 0.32 * Dil)
        {
            bChecked = true;
            if (Abs(Lat) > 480) ManOk[Man] += Eval1(Man == M_DODGE);
        }
        if (Man == M_DODGEJUMP && !bJumped2 && Since > 0.38 * Dil && P.Physics == PHYS_Falling)
        {
            PC.bPressedJump = true;
            bJumped2 = true;
            if (Abs(Lat) > 480) ManOk[Man]++;
        }
        if (Since > 0.4 * Dil)
            Phase = 9;
        break;
    case M_WALLDODGE:
    case M_WALLDODGEJUMP:
        WallDist = WallTrace(PC, P.Location, Y * WallSide);
        if (Phase == 0)
        {
            // run to the wall, jump near it
            PC.aStrafe += WallSide * 6000.0;
            if (WallDist < 110 && P.Physics == PHYS_Walking)
            {
                PC.bPressedJump = true;
                Phase = 1;
                PhaseAt = Now;
            }
        }
        else if (Phase == 1)
        {
            PC.aStrafe += WallSide * 6000.0;
            if (P.Physics == PHYS_Falling && WallDist < 45)
            {
                Phase = 2;
                PhaseAt = Now;
            }
            else if (Since > 0.9 * Dil)
                Phase = 9;   // missed the wall
        }
        else if (Phase == 2)
        {
            // dodge off the wall: press away, release, press away
            if (Since < 0.05 * Dil || Since >= 0.1 * Dil)
                PC.aStrafe -= WallSide * 6000.0;
            if (!bChecked && Since > 0.25 * Dil)
            {
                bChecked = true;
                if (Lat * -WallSide > 300) ManOk[Man] += Eval1(Man == M_WALLDODGE);
            }
            if (Man == M_WALLDODGEJUMP && !bJumped2 && Since > 0.3 * Dil && P.Physics == PHYS_Falling)
            {
                PC.bPressedJump = true;
                bJumped2 = true;
                if (Lat * -WallSide > 300) ManOk[Man]++;
            }
            if (Since > 0.35 * Dil)
                Phase = 9;
        }
        break;
    }
}

function int Eval1(bool B)
{
    if (B)
        return 1;
    return 0;
}

function string ManSummary()
{
    local string S;
    local int i;

    for (i = 0; i < 8; i++)
    {
        if (i > 0)
            S = S $ ",";
        S = S $ ManOk[i] $ "/" $ ManCount[i];
    }
    return "wall="$WallSide$" okcount="$S;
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
    // A dodge or jump carries past the turn point. Only launch near the
    // middle or when heading back. Consume the same maneuver draw either way.
    if ((Probe == 3 && Off * Dir > 60) || (bShooterLane && Off * Dir > 35))
    {
        bDodgeTap = false;
        bJumpNow = false;
    }
    TapStart = Now;
    if (bDodgeTap)
        Dodges++;
}

// The shooter must keep aiming at the target. Correct depth with a held
// movement key. Separate engage/release thresholds and a cooldown prevent
// tiny corrections from becoming repeated forward/back double taps.
function SteerShooter(PlayerController PC, float Now, float Depth, bool bHeld)
{
    if (DepthDir != 0 && (!bHeld || Depth * DepthDir >= -10))
    {
        DepthDir = 0;
        DepthReady = Now + 0.5 * PC.Level.TimeDilation;
    }
    if (bHeld && DepthDir == 0 && Now >= DepthReady && Abs(Depth) > 40)
    {
        if (Depth > 0) DepthDir = -1;
        else DepthDir = 1;
    }
    PC.aBaseY += DepthDir * DepthAxis;
}

function Tick(float DeltaTime)
{
    local PlayerController PC;
    local float Now, Since, Off;
    local vector X, Y, Z;
    local rotator R;
    local vector D, HL, HN;
    local bool bBlocked;
    local rotator LaneRot;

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
    if (Probe >= 2 || bShooterLane)
    {
        R.Yaw = LaneYaw;
        Home = LaneHome;
    }
    GetAxes(R, X, Y, Z);
    if (bRide)
    {
        RideTick(PC, Now, X, Y);
        return;
    }
    if (bMover)
    {
        MoverTick(PC, Now, X, Y);
        return;
    }
    LaneRot.Yaw = LaneYaw;
    Off = (PC.Pawn.Location - Home) dot Y;
    if (Now >= SegEnd || Off * Dir > TurnBack)
        NextSegment(Now, Off);
    if (bJumpNow && Dir != 0)
    {
        // An airborne jump on reversal can extend a dodge beyond the surveyed lane.
        // Consume this decision even when it cannot be applied on the ground.
        if (Probe != 3 || PC.Pawn.Physics == PHYS_Walking)
            PC.bPressedJump = true;
        bJumpNow = false;
    }

    // a dodge is press 0.06 s, release 0.06 s, press again (PlayerInput sees the double tap)
    Since = Now - TapStart;
    // A second input axis can create forward double taps on direction changes.
    // Instead rotate the strafe input toward the lane. Keep the turn decision
    // in the fixed lane basis, independent of this steering and the shooter.
    if (Probe >= 2)
    {
        if (Probe == 3)
            R.Yaw += Dir * int(FClamp(((PC.Pawn.Location - Home) dot X) * 100.0, -4500, 4500));
        PC.SetRotation(R);
        GetAxes(R, X, Y, Z);
    }
    if (Probe != 0 && Now >= NextProbe)
    {
        NextProbe = Now + 0.1;
        D = PC.Pawn.Location - LaneHome;
        bBlocked = Dir != 0 && PC.Pawn.Trace(HL, HN, PC.Pawn.Location + Y * Dir * (PC.Pawn.CollisionRadius + 10), PC.Pawn.Location, false) != None;
        Log("NBINPUT t="$Now$" seg="$Segments$" dir="$Dir$" axis="$LaneYaw$" yaw="$R.Yaw$" off="$int(Off)$" x="$int(D.X)$" y="$int(D.Y)$" z="$int(D.Z)
            $" speed="$int(VSize(PC.Pawn.Velocity * vect(1,1,0)))$" wall="$int(bBlocked)$" phys="$int(PC.Pawn.Physics));
    }
    if (Dir == 0 || (bDodgeTap && Since > 0.06 * PC.Level.TimeDilation && Since < 0.12 * PC.Level.TimeDilation))
    {
        if (bShooterLane || bHoldDepth)
            SteerShooter(PC, Now, 0, false);
        return;
    }
    if (bShooterLane)
        SteerShooter(PC, Now, (PC.Pawn.Location - Home) dot X, true);
    else if (bHoldDepth)
        SteerShooter(PC, Now, (PC.Pawn.Location - Home) dot vector(LaneRot), true);
    PC.aStrafe += Dir * 6000.0;
}

defaultproperties
{
    DepthAxis=2700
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
