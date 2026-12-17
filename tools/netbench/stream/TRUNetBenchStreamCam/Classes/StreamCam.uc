// NetBench stream: draws the whole screen from a director camera that keeps both bench players in view.
// The spectator itself keeps viewing the shooter (Bench), so the server keeps both pawns relevant; the
// camera is drawn on the client only (Canvas.DrawPortal) and never moves the spectator.
//
// Director: a set of camera positions around the shooter (Bench) and the target (BenchTarget, or the bot Target). Each shot
// holds a fixed lens and pans only when players leave the quiet zone. A shot is used only if the camera sees
// both players (trace to each; a mover such as a lift blocks it, a pawn does not); the director cuts to the next
// usable position every ShotSecs, and earlier when a player has been hidden for HiddenSecs, but never before a shot
// has run MinShotSecs. A target the server stops sending (hidden from the shooter, e.g. inside a lift shaft) is
// framed at its last known place for LostHoldSecs before the camera gives up, so the picture does not flip between
// the director and the spectator view.
class StreamCam extends Interaction;

const NumPresets = 6;
var float ShotSecs, HiddenSecs, MinShotSecs, LostHoldSecs;

var int Preset;           // current shot's preset
var vector CamLoc, LookAt;
var float Fov;
var bool bBoltVisible;
var vector BoltStart, BoltEnd;
var float BoltTime;
var vector AimGoal, PanVelocity;
var vector ShoulderGoal, ShoulderVelocity, ShoulderPan;
var bool bHave;
var float ShotStart, HiddenSince, LastTime;
var vector SLoc, TLoc;    // the players' places used for framing (the last known one while a player is not sent)
var float SSeen, TSeen;   // when each player was last found
var bool bShoulder;       // the over-the-shoulder camera is on (no director shot)
var vector ShCam, ShLook;
var float ShoulderStart;
var bool bNeedReset;      // the client was between levels: reset before the next shot

function Pawn FindPawn(PlayerController PC, string PlayerName)
{
    local Pawn P;

    foreach PC.DynamicActors(class'Pawn', P)
        if (P.Health > 0 && P.PlayerReplicationInfo != None && P.PlayerReplicationInfo.PlayerName == PlayerName)
            return P;
    return None;
}

// From Anchor towards Want, stopping short of world geometry
function vector Reach(PlayerController PC, vector Anchor, vector Want)
{
    local vector HL, HN;

    if (PC.Trace(HL, HN, Want, Anchor, false) != None)
        return HL + HN * 30 + Normal(Anchor - HL) * 20;
    return Want;
}

// Line of sight to a place: world geometry and movers block it, pawns do not (the trace goes on past a pawn, so a
// player in front of the camera does not hide a lift that blocks the view behind him)
function bool Sees(PlayerController PC, vector Cam, vector Loc)
{
    local vector HL, HN, Start, End, Dir;
    local Actor A;
    local int i;

    Start = Cam;
    End = Loc + vect(0,0,20);
    Dir = Normal(End - Start);
    for (i = 0; i < 4; i++)
    {
        A = PC.Trace(HL, HN, End, Start, true);
        if (A == None)
            return true;
        if (Pawn(A) == None)
            return false;
        Start = HL + Dir * (2 * A.CollisionRadius + 4);
        if ((End - Start) dot Dir <= 0)
            return true;
    }
    return false;
}

function bool SeesBoth(PlayerController PC, vector Cam, vector S, vector T)
{
    return Sees(PC, Cam, S) && Sees(PC, Cam, T);
}

// Direction that puts both players in the middle of the picture, and the field of view that fits both.
// False if the camera is too close to a player, too far for them to be seen, or they are too far apart.
function bool Frame(vector Cam, vector S, vector T, out vector Dir, out float NeedFov)
{
    local vector A, B;
    local float DA, DB;

    A = S + vect(0,0,15) - Cam;
    B = T + vect(0,0,15) - Cam;
    DA = FMax(VSize(A), 1);
    DB = FMax(VSize(B), 1);
    Dir = Normal(A / DA + B / DB);
    NeedFov = FMax(50, Acos(FClamp((A / DA) dot (B / DB), -1, 1)) * 180 / Pi + 32);
    return NeedFov <= 115 && FMin(DA, DB) >= 200 && FMax(DA, DB) <= 2200;
}

// Camera position of preset N (Side = +1/-1), or false if it cannot see both players
function bool Place(PlayerController PC, vector S, vector T, int N, float Side, out vector Cam)
{
    local vector Dir, Perp, Mid, Up, A;
    local float D;

    Dir = (T - S) * vect(1,1,0);
    D = VSize(Dir);
    Dir = Dir / D;
    Perp = Normal(Dir cross vect(0,0,1)) * Side;
    Mid = (S + T) / 2;
    Up = vect(0,0,1);
    switch (N)
    {
        case 0: // beside and behind the shooter, looking past him at the target
            A = S + Up * 50;
            Cam = Reach(PC, A, A - Dir * 220 + Perp * 345 + Up * 45);
            break;
        case 1: // broadside: from the side of the line between them, raised
            A = Mid + Up * 60;
            Cam = Reach(PC, A, A + Perp * 900 + Up * 160);
            break;
        case 2: // beside and behind the target, looking back at the shooter
            A = T + Up * 50;
            Cam = Reach(PC, A, A + Dir * 365 + Perp * 590 + Up * 25);
            break;
        case 3: // high above the middle, looking down at both
            A = Mid + Up * 60;
            Cam = Reach(PC, A, A + Up * 380 + Perp * 260);
            break;
        case 4: // low, a third of the way from the target, beside the line
            A = T - Dir * (D * 0.3) + Up * 20;
            Cam = Reach(PC, A, A + Perp * 280);
            break;
        case 5: // shallow three-quarter view behind the shooter
            A = S + Up * 60;
            Cam = Reach(PC, A, A - Dir * 410 + Perp * 245 + Up * 65);
            break;
    }
    return SeesBoth(PC, Cam, S, T) && Frame(Cam, S, T, Dir, D);
}

// a new level or a reconnect: no shot, nobody seen, a shot may be looked for at once
function ResetShots(float Now)
{
    bHave = false;
    bShoulder = false;
    bNeedReset = false;
    ShotStart = Now - 2;
    ShoulderStart = Now - 10;
    HiddenSince = 0;
    BoltTime = -1;
    bBoltVisible = false;
    SSeen = -1000;
    TSeen = -1000;
}

function Note(string State)
{
    if (StreamConsole(ViewportOwner.Console) != None)
        StreamConsole(ViewportOwner.Console).CamState = State;
}

function bool NewShot(PlayerController PC, vector S, vector T)
{
    local int i, N;
    local vector Cam;

    for (i = 1; i <= NumPresets; i++)
    {
        N = (Preset + i) % NumPresets;
        if (Place(PC, S, T, N, 1, Cam) || Place(PC, S, T, N, -1, Cam))
        {
            Preset = N;
            CamLoc = Cam;
            return true;
        }
    }
    return false;
}

function WaitCard(Canvas C)
{
    local float XL, YL;
    local string S;

    C.SetPos(0, 0);
    C.SetDrawColor(10, 12, 16, 255);
    C.DrawTile(Texture'Engine.WhiteSquareTexture', C.ClipX, C.ClipY, 0, 0, 2, 2);
    C.Font = C.MedFont;
    C.SetDrawColor(220, 225, 235, 255);
    S = "Waiting for the next bench run ...";
    C.StrLen(S, XL, YL);
    C.SetPos((C.ClipX - XL) / 2, (C.ClipY - YL) / 2);
    C.DrawText(S, false);
}

// Exact critically damped step. Keep velocity across frames so a strafe
// reversal brakes the pan before it turns. Rate is in inverse seconds.
function Ease(out vector Pos, out vector Velocity, vector Goal, float Rate, float Dt)
{
    local vector Offset, Step;
    local float Decay;

    Offset = Pos - Goal;
    Step = (Velocity + Offset * Rate) * Dt;
    Decay = Exp(-Rate * Dt);
    Pos = Goal + (Offset + Step) * Decay;
    Velocity = (Velocity - Step * Rate) * Decay;
}

// Move the framing goal only by the distance outside a small quiet zone.
// Using the previous goal, not the lagging view, avoids chasing every jump.
function vector Follow(vector Goal, vector Desired, float Radius)
{
    local vector Delta;
    local float Distance;

    Delta = Desired - Goal;
    Distance = VSize(Delta);
    if (Distance <= Radius)
        return Goal;
    return Desired - Delta * (Radius / Distance);
}

// Read only the replicated primary LG bolt. The log can arrive seconds late
// and is never used to approximate where a shot went.
function ReadBolt(PlayerController PC, Pawn Shooter, float Now)
{
    local NewLightningBolt Bolt;

    if (Shooter == None)
        return;
    foreach PC.DynamicActors(class'NewLightningBolt', Bolt)
    {
        if (string(Bolt.Class) != "TRUUTComp_v18.NewNet_NewLightningBolt")
            continue;
        if (Bolt.Instigator != None && Bolt.Instigator != Shooter)
            continue;
        if (VSize(Bolt.Location - Shooter.Location) > 240 || Bolt.mSpawnVecA == vect(0,0,0))
            continue;
        // A primary LG pulse is shorter than its refire interval. Keep
        // only its positions, never a reference to a destroyed effect.
        if (bBoltVisible)
            return;
        bBoltVisible = true;
        BoltStart = Bolt.Location;
        BoltEnd = Bolt.mSpawnVecA;
        BoltTime = Now;
        return;
    }
    bBoltVisible = false;
}

// Screen-space accent after DrawPortal. Use the portal axes and lens, not
// Canvas.WorldToScreen (the underlying first-person spectator camera).
function DrawBolt(Canvas C, PlayerController PC, vector Eye, rotator Angle, int Lens, float Now)
{
    local vector X, Y, Z, A, B;
    local float Scale, AX, AY, BX, BY, T, U, V, Fade, Noise;
    local int I, N, Pass;
    local color OldColor;
    local byte OldStyle;

    Fade = 1 - (Now - BoltTime) / 0.24;
    if (Fade <= 0 || Fade > 1 || !PC.FastTrace(BoltStart, Eye))
        return;
    GetAxes(Angle, X, Y, Z);
    A = BoltStart - Eye;
    B = BoltEnd - Eye;
    if ((A dot X) < 10 || (B dot X) < 10)
        return;
    Scale = 0.5 * C.ClipX / Tan(float(Lens) * Pi / 360);
    AX = C.ClipX * 0.5 + Scale * (A dot Y) / (A dot X);
    AY = C.ClipY * 0.5 - Scale * (A dot Z) / (A dot X);
    BX = C.ClipX * 0.5 + Scale * (B dot Y) / (B dot X);
    BY = C.ClipY * 0.5 - Scale * (B dot Z) / (B dot X);
    N = Clamp(int(FMax(Abs(BX - AX), Abs(BY - AY))) + 1, 2, 2400);
    OldColor = C.DrawColor;
    OldStyle = C.Style;
    C.Style = 5;
    for (Pass = 0; Pass < 2; Pass++)
    {
        if (Pass == 0)
            C.SetDrawColor(85, 145, 255, int(38 * Fade));
        else
            C.SetDrawColor(213, 240, 255, int(255 * Sqrt(Fade)));
        for (I = 0; I <= N; I += 1 + 2 * (1 - Pass))
        {
            T = float(I) / N;
            U = AX + (BX - AX) * T;
            V = AY + (BY - AY) * T;
            Noise = (Sin(T * 89) + Sin(T * 153)) * Sin(T * Pi) * 1.6;
            V += Noise;
            if (U < 5 || U > C.ClipX - 5 || V < 5 || V > C.ClipY - 5)
                continue;
            if (Pass == 0)
            {
                C.SetPos(U - 4, V - 4);
                C.DrawTile(Texture'Engine.WhiteSquareTexture', 8, 8, 0, 0, 2, 2);
            }
            else
            {
                C.SetPos(U - 1, V - 1);
                C.DrawTile(Texture'Engine.WhiteSquareTexture', 2, 2, 0, 0, 2, 2);
            }
        }
    }
    C.DrawColor = OldColor;
    C.Style = OldStyle;
}

// Over the shoulder: behind and above the shooter, looking at the target (or along the shooter's view while the
// target is unknown). Used whenever the director has no shot, so the picture never depends on how the bench
// server's spectator view behaves (stock servers put the spectator in an orbiting third-person view).
function DrawShoulder(Canvas C, PlayerController PC, float Now, float Dt, Pawn S, bool bSnap)
{
    local vector Eye, Dir, Flat, Right, Want, Look;

    Eye = SLoc + vect(0,0,40);
    if (Now - TSeen <= LostHoldSecs)
        Dir = Normal(TLoc + vect(0,0,20) - Eye);
    else if (S != None)
        Dir = vector(S.Rotation);
    else
        Dir = Normal(ShLook - ShCam);
    Flat = Normal(Dir * vect(1,1,0));
    Right = Normal(Flat cross vect(0,0,1));
    Want = Reach(PC, Eye, Eye - Flat * 210 + Right * 75 + vect(0,0,32));
    Look = Eye + Dir * 1200;
    if (bSnap)
    {
        ShCam = Want;
        ShLook = Look;
        ShoulderGoal = Look;
        ShoulderPan = vect(0,0,0);
        ShoulderVelocity = vect(0,0,0);
    }
    else
    {
        ShoulderGoal = Follow(ShoulderGoal, Look, 95);
        Ease(ShCam, ShoulderVelocity, Want, 5.0, Dt);
        Ease(ShLook, ShoulderPan, ShoulderGoal, 4.0, Dt);
    }
    C.Clear(true, true);
    C.DrawPortal(0, 0, C.ClipX, C.ClipY, PC, ShCam, rotator(ShLook - ShCam), 90, true);
    DrawBolt(C, PC, ShCam, rotator(ShLook - ShCam), 90, Now);
}

event PostRender(Canvas C)
{
    local PlayerController PC;
    local Pawn S, T;
    local vector Look;
    local float Now, Dt, WantFov;
    local bool bCut, bNew, bValid;

    if (C.Viewport == None || C.Viewport.Actor == None)
        return;
    PC = C.Viewport.Actor;
    if (PC.Level.NetMode != NM_Client)
    {
        // between runs the bench server restarts: a card instead of UT's menus and the entry level
        bNeedReset = true;
        bHave = false;
        bShoulder = false;
        Note("card");
        WaitCard(C);
        return;
    }
    if (StreamConsole(ViewportOwner.Console) != None && StreamConsole(ViewportOwner.Console).CamMode != "director")
    {
        bHave = false;   // shooter or target camera: the spectator's own first-person view
        bShoulder = false;
        Note("firstperson");
        return;
    }
    Now = PC.Level.TimeSeconds;
    if (bNeedReset || Now < LastTime)
        ResetShots(Now);
    Dt = FClamp(Now - LastTime, 0, 0.2);
    LastTime = Now;
    S = FindPawn(PC, "Bench");
    ReadBolt(PC, S, Now);
    T = FindPawn(PC, "BenchTarget");   // a second client as the target
    if (T == None)
        T = FindPawn(PC, "Target");    // the scripted bot target
    if (S != None)
    {
        SLoc = S.Location;
        SSeen = Now;
    }
    if (T != None)
    {
        TLoc = T.Location;
        TSeen = Now;
    }
    if (Now - SSeen > LostHoldSecs || (!bHave && !bShoulder && S == None))
    {
        // no shooter: the spectator's own view
        Note("noshooter");
        bHave = false;
        bShoulder = false;
        return;
    }
    // a player not sent (or dead) for a moment keeps its last place
    if (Now - TSeen > LostHoldSecs || (!bHave && T == None) || VSize((TLoc - SLoc) * vect(1,1,0)) < 100)
        bHave = false;
    else
    {
        bValid = bHave && SeesBoth(PC, CamLoc, SLoc, TLoc) && Frame(CamLoc, SLoc, TLoc, Look, WantFov);
        if (bValid)
            HiddenSince = 0;
        else if (bHave && HiddenSince == 0)
            HiddenSince = Now;
        bCut = !bHave || (Now - ShotStart > MinShotSecs
            && (Now - ShotStart > ShotSecs || (HiddenSince > 0 && Now - HiddenSince > HiddenSecs)));
        // without a shot (shoulder camera), look for one once a second after the shoulder view has run 4 s
        if (bCut && (bHave || (Now - ShotStart > 1 && (!bShoulder || Now - ShoulderStart > 4))))
        {
            if (NewShot(PC, SLoc, TLoc))
            {
                ShotStart = Now;
                bNew = true;
            }
            else if (bValid)
                ShotStart = Now - MinShotSecs + 1;   // the shot still works: keep it, look again in a second
            else
            {
                bHave = false;                       // blocked and nothing better: over the shoulder
                ShotStart = Now;
            }
            HiddenSince = 0;
        }
        if (bNew)
            bHave = true;
    }
    if (!bHave)
    {
        if (!bShoulder)
            ShoulderStart = Now;
        DrawShoulder(C, PC, Now, Dt, S, !bShoulder);
        Note("shoulder");
        bShoulder = true;
        return;
    }
    bShoulder = false;

    Frame(CamLoc, SLoc, TLoc, Look, WantFov);
    // The target can strafe across the reverse camera faster than the pan follows.
    if (Preset == 2)
        WantFov = FMax(85, WantFov + 8);
    WantFov = FMin(WantFov, 115);
    // Put the midpoint just above centre, clear of the lower log panels.
    Look = CamLoc + Look * 1000 - vect(0,0,45);
    if (bNew)
    {
        LookAt = Look;
        AimGoal = Look;
        PanVelocity = vect(0,0,0);
        // DrawPortal takes whole degrees. Lock the lens for the shot so
        // small changes in player separation never step the zoom.
        Fov = FMin(115, WantFov + 7);
    }
    else
    {
        AimGoal = Follow(AimGoal, Look, 75);
        Ease(LookAt, PanVelocity, AimGoal, 3.2, Dt);
    }
    // The full-screen director replaces both the spectator view and its depth buffer.
    C.Clear(true, true);
    C.DrawPortal(0, 0, C.ClipX, C.ClipY, PC, CamLoc, rotator(LookAt - CamLoc), int(Fov), true);
    DrawBolt(C, PC, CamLoc, rotator(LookAt - CamLoc), int(Fov), Now);
    Note("director" $ Preset);
}

defaultproperties
{
    bVisible=True
    bActive=False
    ShotSecs=15
    HiddenSecs=2.5
    MinShotSecs=5
    LostHoldSecs=6
    Preset=-1
    BoltTime=-1
    SSeen=-1000
    TSeen=-1000
}
