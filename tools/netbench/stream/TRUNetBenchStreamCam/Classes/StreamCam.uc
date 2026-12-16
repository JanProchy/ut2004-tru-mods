// NetBench stream: draws the whole screen from a director camera that keeps both bench players in view.
// The spectator itself keeps viewing the shooter (Bench), so the server keeps both pawns relevant; the
// camera is drawn on the client only (Canvas.DrawPortal) and never moves the spectator.
//
// Director: a set of camera positions around the shooter (Bench) and the target (BenchTarget, or the bot Target). Each shot
// stands still and only turns to keep both players in frame. A shot is used only if the camera sees
// both players (world trace to each); the director cuts to the next usable position every ShotSecs, and
// earlier when a player has been hidden for HiddenSecs.
class StreamCam extends Interaction;

const NumPresets = 6;
var float ShotSecs, HiddenSecs;

var int Preset;           // current shot's preset
var vector CamLoc, LookAt;
var float Fov;
var bool bHave;
var float ShotStart, HiddenSince, LastTime;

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

function bool Sees(PlayerController PC, vector Cam, Pawn P)
{
    local vector HL, HN;

    return PC.Trace(HL, HN, P.Location + vect(0,0,20), Cam, false) == None;
}

function bool SeesBoth(PlayerController PC, vector Cam, Pawn S, Pawn T)
{
    return Sees(PC, Cam, S) && Sees(PC, Cam, T);
}

// Direction that puts both players in the middle of the picture, and the field of view that fits both.
// False if the camera is too close to a player, too far for them to be seen, or they are too far apart.
function bool Frame(vector Cam, Pawn S, Pawn T, out vector Dir, out float NeedFov)
{
    local vector A, B;
    local float DA, DB;

    A = S.Location + vect(0,0,15) - Cam;
    B = T.Location + vect(0,0,15) - Cam;
    DA = FMax(VSize(A), 1);
    DB = FMax(VSize(B), 1);
    Dir = Normal(A / DA + B / DB);
    NeedFov = FMax(50, Acos(FClamp((A / DA) dot (B / DB), -1, 1)) * 180 / Pi + 32);
    return NeedFov <= 115 && FMin(DA, DB) >= 200 && FMax(DA, DB) <= 2200;
}

// Camera position of preset N (Side = +1/-1), or false if it cannot see both players
function bool Place(PlayerController PC, Pawn S, Pawn T, int N, float Side, out vector Cam)
{
    local vector Dir, Perp, Mid, Up, A;
    local float D;

    Dir = (T.Location - S.Location) * vect(1,1,0);
    D = VSize(Dir);
    Dir = Dir / D;
    Perp = Normal(Dir cross vect(0,0,1)) * Side;
    Mid = (S.Location + T.Location) / 2;
    Up = vect(0,0,1);
    switch (N)
    {
        case 0: // beside and behind the shooter, looking past him at the target
            A = S.Location + Up * 50;
            Cam = Reach(PC, A, A - Dir * 220 + Perp * 300 + Up * 90);
            break;
        case 1: // broadside: from the side of the line between them, raised
            A = Mid + Up * 60;
            Cam = Reach(PC, A, A + Perp * 900 + Up * 160);
            break;
        case 2: // beside and behind the target, looking back at the shooter
            A = T.Location + Up * 50;
            Cam = Reach(PC, A, A + Dir * 220 + Perp * 300 + Up * 90);
            break;
        case 3: // high above the middle, looking down at both
            A = Mid + Up * 60;
            Cam = Reach(PC, A, A + Up * 380 + Perp * 260);
            break;
        case 4: // low, a third of the way from the target, beside the line
            A = T.Location - Dir * (D * 0.3) + Up * 20;
            Cam = Reach(PC, A, A + Perp * 280);
            break;
        case 5: // raised, behind the shooter on the line
            A = S.Location + Up * 60;
            Cam = Reach(PC, A, A - Dir * 450 + Perp * 80 + Up * 220);
            break;
    }
    return SeesBoth(PC, Cam, S, T) && Frame(Cam, S, T, Dir, D);
}

function bool NewShot(PlayerController PC, Pawn S, Pawn T)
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

event PostRender(Canvas C)
{
    local PlayerController PC;
    local Pawn S, T;
    local vector Look;
    local float Now, Dt, WantFov;
    local bool bCut;

    if (C.Viewport == None || C.Viewport.Actor == None)
        return;
    PC = C.Viewport.Actor;
    if (PC.Level.NetMode != NM_Client)
    {
        // between runs the bench server restarts: a card instead of UT's menus and the entry level
        bHave = false;
        WaitCard(C);
        return;
    }
    if (StreamConsole(ViewportOwner.Console) != None && StreamConsole(ViewportOwner.Console).CamMode != "director")
    {
        bHave = false;   // shooter or target camera: the spectator's own first-person view
        return;
    }
    S = FindPawn(PC, "Bench");
    T = FindPawn(PC, "BenchTarget");   // a second client as the target
    if (T == None)
        T = FindPawn(PC, "Target");    // the scripted bot target
    if (S == None || T == None || VSize((T.Location - S.Location) * vect(1,1,0)) < 100)
    {
        bHave = false;
        return;
    }
    Now = PC.Level.TimeSeconds;
    Dt = FClamp(Now - LastTime, 0, 0.2);
    LastTime = Now;

    if (bHave && SeesBoth(PC, CamLoc, S, T) && Frame(CamLoc, S, T, Look, WantFov))
        HiddenSince = 0;
    else if (bHave && HiddenSince == 0)
        HiddenSince = Now;
    bCut = !bHave || Now - ShotStart > ShotSecs || (HiddenSince > 0 && Now - HiddenSince > HiddenSecs);
    if (bCut)
    {
        if (!NewShot(PC, S, T) && !bHave)
            return; // nowhere sees both yet: the normal spectator view
        ShotStart = Now;
        HiddenSince = 0;
    }

    Frame(CamLoc, S, T, Look, WantFov);
    WantFov = FMin(WantFov, 115);
    Look = CamLoc + Look * 1000;
    if (bCut || !bHave)
    {
        LookAt = Look;
        Fov = WantFov;
        bHave = true;
    }
    else
    {
        LookAt += (Look - LookAt) * FMin(1, Dt * 2.5);
        Fov += (WantFov - Fov) * FMin(1, Dt * 1.5);
    }
    C.DrawPortal(0, 0, C.ClipX, C.ClipY, PC, CamLoc, rotator(LookAt - CamLoc), int(Fov), true);
}

defaultproperties
{
    bVisible=True
    bActive=False
    ShotSecs=15
    HiddenSecs=1
    Preset=-1
}
