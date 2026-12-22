//-----------------------------------------------------------
// TRUNetBench: measures how many hits the client saw that the server registered, for any weapon.
// Server side: picks a shooter spot and a target spot with open space for strafing, spawns
// a scripted target (NBTarget), gives the human shooter the bench weapon with endless ammo, zeroes all
// damage (NBRules) and logs every hit on the target. The client side (NBClient) aims and fires.
// Test servers only, never on the live server.
//
// Options (TRUNetBench.ini [<package>.NBMut] or URL ?NBAim=head?NBSeed=7?NBWeapon=rocket …):
//   BenchWeapon  bench weapon profile (URL NBWeapon), see ApplyWeapon: lg sniper shock shock-alt combo mini mini-alt
//             ar ar-alt link link-alt flak flak-alt rocket rocket-alt bio bio-alt shield trans mine gl avril redeemer
//   Aim       body | head | miss | feet | self | block | knock | move | duel | duel-wall | lie-body | lie-head | lie-wall | lift-body | lift-head | lift-miss
//             what the shooter aims at (miss: beside the body, feet: floor in front of target (splash),
//             self: floor next to itself (own knockback), block: target holds shield (protection angle),
//             knock: hits push target (knockback corrections), move: smoothness test next to a wall,
//             duel: both players move on open floor and each client measures the other, duel-wall: the target does
//             wall dodges only (both need HumanTarget and MoveSeed),
//             lie-body: aims beside target but spoofs local target onto ray, lie-head: aims at body but spoofs
//             local head onto ray, lie-wall: target behind solid wall, spoofs local target in front of wall),
//             lift-body/lift-head/lift-miss: target rides the map lift and jumps on it, lift-miss aims 2-130 uu above the head)
//             move-lift, move-pad: smoothness as in move, the target rides a lift (strafes and jumps on it) or runs from jump
//             pad to jump pad. Both need HumanTarget and a map with a lift or two pads (DM-NetBench2)
//   Seed      target movement sequence (same seed = same movement)
//   HumanTarget  1 = the target is a second client named BenchTarget (moves itself, NBMoveInteraction), not a bot (URL NBHumanTarget)
//   MoveSeed  shooter strafes and dodges (NBMoveInteraction) with this seed, 0 = shooter stands (URL NBMove)
//   Leash     how far the target strafes from its spot (uu)
//   MinDist, MaxDist, PreferDist   shooter-target distance (uu)
//   DodgeChance, JumpChance, MinSeg, MaxSeg   target movement pattern
//-----------------------------------------------------------
class NBMut extends Mutator config(TRUNetBench);

var config string Aim;
var config string BenchWeapon;
var config int Seed;
// Opt-in live-target calibration, 1 follows the shooter, 2 fixes yaw, 3 also steers back to the lane.
var int Probe;
var float ProbePeriod, NextProbe, NextShooterProbe;

var config int MoveSeed;
var config bool bHumanTarget;
var config float Leash, MinDist, MaxDist, PreferDist;
var config float DodgeChance, JumpChance, MinSeg, MaxSeg;

var NavigationPoint ShooterSpot, TargetSpot;
var Mover BenchLift;            // lift-*: the lift the target rides
var vector LiftTop;             // lift-*: LiftCenter location with the lift at its top key
var vector Perp;
var NBTarget Target;
var Pawn TargetPawn;           // the bot's pawn or the BenchTarget client's pawn
var NBRules Rules;
var Pawn ShooterPawn;
var array<NBClient> Clients;

var int Frames;
var float StatStart;
var int Hits, HeadHits;
var int ShooterResets, TargetResets;
var int ServerShots;            // shooter's shots in the bench fire mode seen by the server (any netcode, also without TRUNET)
var int NFTShots;               // of those, counted from the next fire time (CountShots); 0: ProjShot counts them
var float ShooterHidden;
var byte CurMan;                // smoothness test: maneuver the moving player runs now
var int ManStarts;
var int DuelFrames, ShooterStill, TargetStill;   // duel: server ticks, and those a player hardly moved on the ground
var float DuelMin, DuelMax;     // duel: distance between the players
var float WallD;                // smoothness test: distance from the target spot to its wall

// bench weapon profile (ApplyWeapon) and aim kind (NBClient constants)
var string WClassName;
var class<Weapon> WClass;       // base class: the netcode mods' subclasses match too
var byte WMode, WStyle, AimKind;
var float WHold;
var int HitMin;                 // NBHIT threshold (one-hit instant weapons); 0 = no NBHIT lines
var bool bMelee;
var vector ShooterHome;         // where the shooter stands (the shooter spot, or next to the target for melee)
var float ShooterLeash;

// server shot counting per fire mode
var float ModeNFT[2], ModeShotT[2];
var int ModeShots[2];
var Weapon ModeW;

// tap test (Aim=tap): the shooter's button as the client reported it (NBClient.ServerTap)
var bool bTapDown, bStuckState;
var float TapT, StuckStateT;
var int TapSeqSrv, TapPresses, StuckShots, StuckRuns, StuckRun, StuckStates;
// death test (Aim=death): the shooter dies right after a press and respawns a little later
var float KillAt, RespawnAt, NextKillOK;
var Controller ShooterC;
var string ForceStart;          // death test: every shooter spawn is moved to this PlayerStart (URL NBStart, name or number)
var bool bMapLogged;
var int Deaths;

// the shooter's projectiles as the server sees them
struct SProj
{
    var Projectile P;
    var int Id, Shot;
    var float T0;
    var vector L, V;
    var bool bHid;
};
var array<SProj> Projs;
var int ProjIds;
var float LastTDmgT;
var int LastTDmg;
// knock test: the target's server speed along the push, at the next ticks and 50, 200 and 500 ms after it
var float PushT;
var vector PushDir;
var vector LastTargetLoc; // the target at the end of the last bench tick, with the stamp of its last move
var float LastTargetStamp, LastTickT;
var int PushN, PushStage;
var string PushLog;
var float NextGive;
var vector LastShooterLoc;
var Pawn LastShooterPawn;

function PreBeginPlay()
{
    Super.PreBeginPlay();
    AddToPackageMap();
    ReadOptions();

    Rules = Spawn(class'NBRules');
    Rules.M = self;
    if (Level.Game.GameRulesModifiers == None)
        Level.Game.GameRulesModifiers = Rules;
    else
        Level.Game.GameRulesModifiers.AddGameRules(Rules);

    PickSpots();
    PickHome();
    Log("NBCFG cfg map="$Left(string(Level), InStr(string(Level), "."))$" aim="$Aim$" seed="$Seed$" move="$MoveSeed$" humantarget="$bHumanTarget$" leash="$int(Leash)
        $" dodge="$DodgeChance$" jump="$JumpChance$" seg="$MinSeg$"-"$MaxSeg
        $" tickmax="$ConsoleCommand("get IpDrv.TcpNetDriver NetServerMaxTickRate"));
    Log("NBCFG weapon id="$BenchWeapon$" class="$WClassName$" loaded="$int(WClass != None)$" mode="$WMode$" style="$WStyle$" hold="$WHold
        $" aimkind="$AimKind$" melee="$int(bMelee)$" leash="$int(ShooterLeash)$" dist="$int(MinDist)$"/"$int(MaxDist)$"/"$int(PreferDist)
        $" td="$Level.TimeDilation);
}

function ReadOptions()
{
    local string URL, S;

    URL = Level.GetLocalURL();
    if (InStr(URL, "?") < 0)
    {
        ApplyWeapon();
        ApplyAim();
        return;
    }
    URL = Mid(URL, InStr(URL, "?"));
    // the weapon profile first: it sets distances and movement that the options below may still override
    S = Level.Game.ParseOption(URL, "NBWeapon");    if (S != "") BenchWeapon = Locs(S);
    ApplyWeapon();
    S = Level.Game.ParseOption(URL, "NBAim");       if (S != "") Aim = S;
    S = Level.Game.ParseOption(URL, "NBSeed");      if (S != "") Seed = int(S);
    S = Level.Game.ParseOption(URL, "NBLeash");     if (S != "") Leash = float(S);
    S = Level.Game.ParseOption(URL, "NBDodge");     if (S != "") DodgeChance = float(S);
    S = Level.Game.ParseOption(URL, "NBJump");      if (S != "") JumpChance = float(S);
    S = Level.Game.ParseOption(URL, "NBDist");      if (S != "") PreferDist = float(S);
    S = Level.Game.ParseOption(URL, "NBMove");      if (S != "") MoveSeed = int(S);
    S = Level.Game.ParseOption(URL, "NBHumanTarget"); if (S != "") bHumanTarget = bool(S);
    S = Level.Game.ParseOption(URL, "NBStart");     if (S != "") ForceStart = S;
    ApplyAim();
    if (bHumanTarget && (AimKind == 0 || AimKind == 1) && BenchWeapon ~= "lg")
    {
        Probe = int(Level.Game.ParseOption(URL, "NBProbe"));
        if (Probe < 1 || Probe > 3)
            Probe = 0;
        if (Probe != 0 && Level.Game.ParseOption(URL, "NBPeriod") == "2")
            ProbePeriod = 2.0;
    }
}

// weapons whose shots fly long or on an arc: a target that dodges and turns twice a second was hit by 2-10 % of them, too
// few for a rate. Long straight strafes, no dodges or jumps: the lead is right for most shots.
function SlowTarget()
{
    DodgeChance = 0;
    JumpChance = 0;
    MinSeg = 2.5;
    MaxSeg = 4.0;
    Leash = 900;
}

function SetDist(float Lo, float Hi, float Pref)
{
    MinDist = Lo;
    MaxDist = Hi;
    PreferDist = Pref;
}

// bench weapon profiles: class, fire mode, how the client fires it (NBClient ST_*) and a fitting distance.
// lg keeps the configured values, so Lightning Gun runs stay comparable with older bench versions.
function ApplyWeapon()
{
    WMode = 0;
    WStyle = 0;
    WHold = 0;
    HitMin = 0;
    bMelee = false;
    if (BenchWeapon == "")
        BenchWeapon = "lg";
    switch (BenchWeapon)
    {
        case "lg":         WClassName = "XWeapons.SniperRifle"; HitMin = 50; break;
        case "sniper":     WClassName = "UTClassic.ClassicSniperRifle"; HitMin = 50; SetDist(900, 3500, 1600); break;
        case "shock":      WClassName = "XWeapons.ShockRifle"; HitMin = 40; SetDist(900, 3500, 1600); break;
        case "shock-alt":  WClassName = "XWeapons.ShockRifle"; WMode = 1; SetDist(600, 1600, 1000); break;
        case "combo":      WClassName = "XWeapons.ShockRifle"; WMode = 1; WStyle = 4; SetDist(600, 1600, 1000); break;
        case "mini":       WClassName = "XWeapons.Minigun"; WStyle = 1; SetDist(500, 1300, 900); break;
        case "mini-alt":   WClassName = "XWeapons.Minigun"; WMode = 1; WStyle = 1; SetDist(500, 1300, 900); break;
        case "ar":         WClassName = "XWeapons.AssaultRifle"; WStyle = 1; SetDist(500, 1300, 900); break;
        case "ar-alt":     WClassName = "XWeapons.AssaultRifle"; WMode = 1; WStyle = 2; WHold = 1.05; SlowTarget(); SetDist(400, 1000, 700); break;   // held to full speed: a flat arc
        case "link":       WClassName = "XWeapons.LinkGun"; WStyle = 1; SetDist(500, 1300, 900); break;
        case "link-alt":   WClassName = "XWeapons.LinkGun"; WMode = 1; WStyle = 1; SetDist(400, 1000, 700); break;
        case "flak":       WClassName = "XWeapons.FlakCannon"; SetDist(400, 1100, 700); break;
        case "flak-alt":   WClassName = "XWeapons.FlakCannon"; WMode = 1; SetDist(600, 1400, 1000); break;
        case "rocket":     WClassName = "XWeapons.RocketLauncher"; SetDist(600, 1600, 1000); break;
        case "rocket-alt": WClassName = "XWeapons.RocketLauncher"; WMode = 1; WStyle = 2; WHold = 1.0; SetDist(600, 1600, 1000); break;
        case "bio":        WClassName = "XWeapons.BioRifle"; SetDist(500, 1300, 800); break;
        case "bio-alt":    WClassName = "XWeapons.BioRifle"; WMode = 1; WStyle = 2; WHold = 1.0; SlowTarget(); SetDist(500, 1300, 800); break;
        case "shield":     WClassName = "XWeapons.ShieldGun"; WStyle = 2; WHold = 0.6; bMelee = true;
                           Leash = 60; DodgeChance = 0; JumpChance = 0; SetDist(400, 1600, 900); break;
        case "trans":      WClassName = "XWeapons.TransLauncher"; WStyle = 5; SetDist(600, 1600, 1000); break;
        case "mine":       WClassName = "Onslaught.ONSMineLayer"; SetDist(400, 1100, 700); break;
        case "gl":         WClassName = "Onslaught.ONSGrenadeLauncher"; WStyle = 3; SlowTarget(); SetDist(500, 1300, 800); break;
        case "avril":      WClassName = "Onslaught.ONSAVRiL"; SlowTarget(); SetDist(600, 1600, 1000); break;
        case "redeemer":   WClassName = "XWeapons.Redeemer"; SlowTarget(); SetDist(1200, 3500, 1600); break;
        default:
            Log("NBERR unknown weapon "$BenchWeapon$", using lg");
            BenchWeapon = "lg";
            WClassName = "XWeapons.SniperRifle";
            HitMin = 50;
    }
    WClass = class<Weapon>(DynamicLoadObject(WClassName, class'Class', true));
    if (WClass == None)
        Log("NBERR weapon class "$WClassName$" not loaded");
}

function ApplyAim()
{
    switch (Locs(Aim))
    {
        case "head":     AimKind = 1; break;
        case "miss":     AimKind = 2; break;
        case "feet":     AimKind = 3; break;
        case "self":     AimKind = 4; break;
        case "block":    AimKind = 5; DodgeChance = 0; break;   // it dodges along its swept view, off its line
        case "knock":    AimKind = 6; break;
        case "move":     AimKind = 7; break;
        case "lie-body": AimKind = 8; break;
        case "lie-head": AimKind = 9; break;
        case "lie-wall": AimKind = 10; break;
        case "lie-high": AimKind = 11; JumpChance = 0; break;
        case "lie-eye":  AimKind = 12; DodgeChance = 0; JumpChance = 0; break;
        case "tap":      AimKind = 13; break;
        case "taphold":  AimKind = 14; break;
        case "death":    AimKind = 15; break;
        case "lift-body": AimKind = 16; break;
        case "lift-head": AimKind = 17; break;
        case "lift-miss": AimKind = 18; break;
        case "duel":      AimKind = 19; break;
        case "duel-wall": AimKind = 20; break;
        case "move-lift": AimKind = 21; break;
        case "move-pad":  AimKind = 22; break;
        default:         AimKind = 0;
    }
    ShooterLeash = 450;
    if (AimKind == 4)
        ShooterLeash = 600;
    if (WStyle == 5)
        ShooterLeash = 1500;
    if (DuelTest())
    {
        ShooterLeash = 1000;
        if (!bHumanTarget || MoveSeed == 0)
            Log("NBERR "$Aim$" needs NBHumanTarget=1 and a move seed");
    }
    if (RideTest() && !bHumanTarget)
        Log("NBERR "$Aim$" needs NBHumanTarget=1");
}

// melee: the shooter stands right in front of the target's strafe line
function PickHome()
{
    local vector Dir, L, HL, HN;

    if (TargetSpot == None)
        return;
    ShooterHome = ShooterSpot.Location;
    if (AimKind == 20)
    {
        // the shooter's node can stand beside the target's wall: give it open floor on both sides
        Dir = Perp;
        if (WallAt(ShooterHome, -Perp) < WallAt(ShooterHome, Perp))
            Dir = -Perp;
        if (WallAt(ShooterHome, Dir) < 700)
        {
            L = ShooterHome - Dir * 400;
            if (FastTrace(L, ShooterHome) && FastTrace(L, TargetSpot.Location) && Trace(HL, HN, L - vect(0,0,140), L, false) != None)
                ShooterHome = L;
            else
                Log("NBERR no open floor for the shooter");
        }
    }
    if (!bMelee)
        return;
    Dir = Normal((ShooterSpot.Location - TargetSpot.Location) * vect(1,1,0));
    L = TargetSpot.Location + Dir * 90;
    if (FastTrace(L, TargetSpot.Location) && Trace(HL, HN, L - vect(0,0,140), L, false) != None)
        ShooterHome = L;
    else
        Log("NBERR no room for the melee spot, shooter stays at its spot");
}

function bool IsBenchWeapon(Weapon W)
{
    return W != None && WClass != None && ClassIsChildOf(W.Class, WClass);
}

function PlaceShooter(Pawn P)
{
    if (!P.SetLocation(ShooterHome))
        P.SetLocation(ShooterSpot.Location);
}

function bool IsSpot(NavigationPoint N)
{
    return N.IsA('PathNode') || N.IsA('PlayerStart');
}

// how far (up to Leash+100) the target can strafe from L along P, visible from Eye, with floor under it
function float OpenSpace(vector L, vector P, vector Eye)
{
    local float S;
    local vector X, HL, HN;

    for (S = 50; S <= Leash + 100; S += 50)
    {
        X = L + P * S;
        if (!FastTrace(X, L))
            break;
        if (Trace(HL, HN, X - vect(0,0,140), X, false) == None)
            break;
        if (!FastTrace(X, Eye) || !FastTrace(X + vect(0,0,30), Eye))
            break;
    }
    return S - 50;
}

// how far (up to Leash+100) the target can strafe from L along P, hidden from Eye (lie-wall), with floor under it
function float OpenWallSpace(vector L, vector P, vector Eye)
{
    local float S;
    local vector X, HL, HN;

    for (S = 50; S <= Leash + 100; S += 50)
    {
        X = L + P * S;
        if (!FastTrace(X, L))
            break;
        if (Trace(HL, HN, X - vect(0,0,140), X, false) == None)
            break;
        if (FastTrace(X, Eye) || FastTrace(X + vect(0,0,30), Eye))
            break;
    }
    return S - 50;
}

// lift test (lift-body, lift-head, lift-miss): the target rides a map lift and jumps on it, the shooter stands
function bool LiftTest()
{
    return AimKind >= 16 && AimKind <= 18;
}

// smoothness on a lift or on jump pads
function bool RideTest()
{
    return AimKind == 21 || AimKind == 22;
}

// move-pad: the target starts where the first pad throws it, the shooter stands at the nearest node that sees both pads
function PickPadSpots()
{
    local NavigationPoint N;
    local JumpPad A, B;
    local float D, Best;
    local vector Mid;

    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
        if (JumpPad(N) != None && JumpPad(N).JumpTarget != None)
        {
            if (A == None)
                A = JumpPad(N);
            else if (B == None)
                B = JumpPad(N);
        }
    if (B == None)
    {
        Log("NBERR no two jump pads on this map");
        return;
    }
    Mid = (A.Location + B.Location) / 2;
    Best = 1000000;
    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
    {
        D = VSize(N.Location - Mid);
        if (IsSpot(N) && D < Best && FastTrace(A.Location, N.Location) && FastTrace(B.Location, N.Location))
        {
            Best = D;
            ShooterSpot = N;
        }
    }
    if (ShooterSpot == None)
    {
        Log("NBERR no shooter spot sees the jump pads");
        return;
    }
    TargetSpot = NavigationPoint(A.JumpTarget);
    Perp = Normal((Mid - ShooterSpot.Location) * vect(1,1,0)) cross vect(0,0,1);
    Log("NBSPOT pads="$A.Name$","$B.Name$" v="$A.JumpVelocity$" shooter="$ShooterSpot.Name$" target="$TargetSpot.Name$" dist="$int(Best));
}

function PickLiftSpots()
{
    local NavigationPoint A;
    local LiftCenter L, Found;
    local LiftExit X;
    local vector Bot, Top, Mid, Eye;
    local float D, Score, Best, ExitLo, ExitHi;
    local int I, Seen, BestSeen;
    local string Mask;

    foreach AllActors(class'LiftCenter', L)
        if (Found == None && L.MyLift != None)
            Found = L;
    if (Found == None)
    {
        Log("NBERR no lift on this map");
        return;
    }
    BenchLift = Found.MyLift;
    Bot = Found.Location;
    // top of the travel from the lift's exits (KeyPos is too large for a context expression): the highest exit is the
    // top floor, the lowest the bottom floor, and the LiftCenter stands as far above its floor at both ends
    ExitLo = 1000000;
    ExitHi = -1000000;
    foreach AllActors(class'LiftExit', X)
        if (X.MyLift == BenchLift)
        {
            ExitLo = FMin(ExitLo, X.Location.Z);
            ExitHi = FMax(ExitHi, X.Location.Z);
        }
    Top = Bot;
    if (ExitHi > ExitLo + 64)
        Top.Z = Bot.Z + (ExitHi - ExitLo);
    else
        Top.Z = Bot.Z + 400;
    Mid = (Bot + Top) / 2;
    LiftTop = Top;
    Best = -1000000;
    for (A = Level.NavigationPointList; A != None; A = A.NextNavigationPoint)
    {
        if (!IsSpot(A))
            continue;
        Eye = A.Location + vect(0,0,60);
        D = VSize((A.Location - Bot) * vect(1,1,0));
        if (D < 400 || D > MaxDist)
            continue;
        // the lift runs in a shaft on most maps: count which of five heights along the travel the spot sees
        Seen = 0;
        Mask = "";
        for (I = 0; I < 5; I++)
            if (FastTrace(Bot + (Top - Bot) * (I / 4.0) + vect(0,0,30), Eye))
            {
                Seen++;
                Mask = Mask$"1";
            }
            else
                Mask = Mask$"0";
        if (Seen < 2)
            continue;
        Log("NBLIFTSPOT "$A.Name$" d="$int(D)$" dz="$int(A.Location.Z - Bot.Z)$" seen="$Mask);
        // the lift waits StayOpenTime at the top and the target jumps there, at the bottom it waits for the next
        // landing only: a spot that sees the top shows the target on the lift for most of the cycle
        Score = Seen * 10000 - Abs(D - 1000) - 0.5 * Abs(A.Location.Z - Mid.Z);
        if (Right(Mask, 1) == "1")
            Score += 20000;
        if (Score > Best)
        {
            Best = Score;
            BestSeen = Seen;
            ShooterSpot = A;
        }
    }
    if (ShooterSpot == None)
    {
        Log("NBERR no shooter spot sees the lift");
        return;
    }
    TargetSpot = Found;
    Perp = Normal((Bot - ShooterSpot.Location) * vect(1,1,0)) cross vect(0,0,1);
    Log("NBSPOT lift="$BenchLift.Name$" travel="$int(VSize(Top - Bot))$" movetime="$BenchLift.MoveTime$" stay="$BenchLift.StayOpenTime
        $" shooter="$ShooterSpot.Name$" target="$TargetSpot.Name$" dist="$int(VSize((Bot - ShooterSpot.Location) * vect(1,1,0)))
        $" dz="$int(ShooterSpot.Location.Z - Bot.Z)$" seen="$BestSeen$"/5");
}

// lift-*: target vertical speed, whether it stands on the lift, and the lift's height above its bottom key
function string LiftState()
{
    if (!LiftTest() || BenchLift == None || Target == None || Target.Pawn == None)
        return "";
    return " tz="$int(Target.Pawn.Velocity.Z)$" onlift="$int(Target.Pawn.Base == BenchLift)$" lz="$int(BenchLift.Location.Z - BenchLift.BasePos.Z);
}

function bool MoveTest()
{
    return Aim ~= "move" || DuelTest() || RideTest();
}

// smoothness with both players moving (duel, duel-wall)
function bool DuelTest()
{
    return AimKind == 19 || AimKind == 20;
}

// distance to a wall along Dir (world geometry only), 9999 = none within 700 uu
function float WallAt(vector L, vector Dir)
{
    local vector HL, HN;

    if (Trace(HL, HN, L + Dir * 700, L, false) == None)
        return 9999;
    return VSize((HL - L) * vect(1,1,0));
}

function SetManeuver(byte Man, NBClient From)
{
    local int i;

    ManStarts++;
    if (!DuelTest())
    {
        CurMan = Man;
        return;
    }
    for (i = 0; i < Clients.Length; i++)
        if (Clients[i] != None && Clients[i] != From)
            Clients[i].CurMan = Man + 1;
}

// duel: is the test what it claims to be? Both players moving, neither stuck, at duel distance
function CheckDuel()
{
    local float D;

    if (ShooterPawn == None || TargetPawn == None || ShooterPawn.Health <= 0 || TargetPawn.Health <= 0)
        return;
    D = VSize(TargetPawn.Location - ShooterPawn.Location);
    if (DuelFrames == 0)
        DuelMin = D;
    DuelFrames++;
    DuelMin = FMin(DuelMin, D);
    DuelMax = FMax(DuelMax, D);
    if (ShooterPawn.Physics == PHYS_Walking && VSize(ShooterPawn.Velocity) < 40)
        ShooterStill++;
    if (TargetPawn.Physics == PHYS_Walking && VSize(TargetPawn.Velocity) < 40)
        TargetStill++;
}

function PickSpots()
{
    local NavigationPoint A, B;
    local float D, Score, Best, Open;
    local vector Dir, P, HL, HN;
    local float W1, W2, Wall, FrontDist;

    if (AimKind == 22)
    {
        PickPadSpots();
        return;
    }
    if (LiftTest() || AimKind == 21)
    {
        PickLiftSpots();
        return;
    }
    Best = -1;
    for (A = Level.NavigationPointList; A != None; A = A.NextNavigationPoint)
    {
        if (!IsSpot(A))
            continue;
        for (B = Level.NavigationPointList; B != None; B = B.NextNavigationPoint)
        {
            if (B == A || !IsSpot(B))
                continue;
            D = VSize(B.Location - A.Location);
            if (AimKind == 10)
            {
                // lie-wall: solid world geometry between shooter and target, with room in front of the shooter
                if (D < 350 || D > 1400 || Abs(B.Location.Z - A.Location.Z) > 150)
                    continue;
                if (FastTrace(B.Location, A.Location) || FastTrace(B.Location + vect(0,0,30), A.Location + vect(0,0,30)))
                    continue;
                Dir = Normal((B.Location - A.Location) * vect(1,1,0));
                if (Trace(HL, HN, A.Location + Dir * 250, A.Location, false) != None)
                {
                    FrontDist = VSize(HL - A.Location);
                    if (FrontDist < 160)
                        continue;
                }
                P = Dir cross vect(0,0,1);
                Open = FMin(OpenWallSpace(B.Location, P, A.Location), OpenWallSpace(B.Location, -P, A.Location));
                Score = FMin(Open, Leash) * 100 - Abs(D - 800);
            }
            else
            {
                if (D < MinDist || D > MaxDist || Abs(B.Location.Z - A.Location.Z) > 250)
                    continue;
                if (!FastTrace(B.Location, A.Location))
                    continue;
                Dir = Normal((B.Location - A.Location) * vect(1,1,0));
                P = Dir cross vect(0,0,1);
                Open = FMin(OpenSpace(B.Location, P, A.Location), OpenSpace(B.Location, -P, A.Location));
                Score = FMin(Open, Leash) * 100 - Abs(D - PreferDist);
                if (AimKind == 19)
                    // both players need open floor around them, not only the target
                    Score = FMin(FMin(Open, FMin(OpenSpace(A.Location, P, B.Location), OpenSpace(A.Location, -P, B.Location))), Leash) * 100
                        + FMin(FMin(WallAt(A.Location, -Dir), WallAt(B.Location, Dir)), 700) - Abs(D - PreferDist);
                else if (MoveTest())
                {
                    // a wall 150-450 uu to one side for wall dodges, open floor (visible) on the other
                    W1 = WallAt(B.Location, P);
                    W2 = WallAt(B.Location, -P);
                    Wall = FMin(W1, W2);
                    if (W1 <= W2) Open = OpenSpace(B.Location, -P, A.Location);
                    else Open = OpenSpace(B.Location, P, A.Location);
                    Score = FMin(Open, 300) * 100 - Abs(D - PreferDist);
                    if (Wall >= 150 && Wall <= 450)
                        Score += 100000;
                }
            }
            if (Score > Best)
            {
                Best = Score;
                ShooterSpot = A;
                TargetSpot = B;
                Perp = P;
            }
        }
    }
    if (TargetSpot == None)
    {
        Log("NBERR no spot pair found");
        return;
    }
    if (MoveTest())
        WallD = FMin(WallAt(TargetSpot.Location, Perp), WallAt(TargetSpot.Location, -Perp));
    Log("NBSPOT wall="$int(WallD)$" shooter="$ShooterSpot.Name$" target="$TargetSpot.Name$" dist="$int(VSize(TargetSpot.Location - ShooterSpot.Location))
        $" open="$int(FMin(OpenSpace(TargetSpot.Location, Perp, ShooterSpot.Location), OpenSpace(TargetSpot.Location, -Perp, ShooterSpot.Location))));
}

function ModifyPlayer(Pawn Other)
{
    local NBClient C;

    Super.ModifyPlayer(Other);
    if (PlayerController(Other.Controller) == None || TargetSpot == None)
        return;

    if (bHumanTarget && Other.PlayerReplicationInfo != None && Other.PlayerReplicationInfo.PlayerName ~= "BenchTarget")
    {
        TargetPawn = Other;
        if (AimKind == 10)
            Other.bAlwaysRelevant = true;
        Other.SpawnTime = Level.TimeSeconds - 1000;   // no spawn protection
        Other.SetLocation(TargetSpot.Location);
        Other.SetRotation(rotator(ShooterHome - TargetSpot.Location));
        Other.Controller.ClientSetRotation(rotator(ShooterHome - TargetSpot.Location));
        C = ClientFor(Other.Controller);
        C.bTargetRole = true;
        C.MoveSeed = Seed;
        C.Probe = Probe;
        C.LaneYaw = rotator(ShooterHome - TargetSpot.Location).Yaw;
        C.Home = TargetSpot.Location;
        C.bMoveTest = MoveTest();
        C.AimKind = AimKind;
        if (DuelTest())
            C.NetUpdateFrequency = 30;
        Log("NBCFG human target pawn="$Other.Class$" seed="$Seed);
        return;
    }

    ShooterPawn = Other;
    if (bHumanTarget)
        Log("NBCFG teams shooter="$Other.GetTeamNum()$" target="$TeamOf(TargetPawn));
    if (AimKind == 15)
    {
        LogMap();
        MoveToStart(Other);
        LogSpawn(Other);
    }   // death test: the shooter stays where the game spawned it (real spawn points)
    else
    {
        PlaceShooter(Other);
        Other.SetRotation(rotator(TargetSpot.Location - ShooterHome));
        Other.Controller.ClientSetRotation(rotator(TargetSpot.Location - ShooterHome));
    }
    Other.GiveWeapon(Level.Game.BaseMutator.GetInventoryClassOverride(WClassName));

    C = ClientFor(Other.Controller);
    C.bHead = (Aim ~= "head") || (Aim ~= "lift-head");
    C.bMiss = (Aim ~= "miss") || (Aim ~= "lift-miss");
    if (Aim ~= "lift-miss")
    {
        C.bMissVert = true;
        C.MissMax = 130;
    }
    C.WId = BenchWeapon;
    C.WClassName = WClassName;
    C.WMode = WMode;
    C.WStyle = WStyle;
    C.WHold = WHold;
    C.AimKind = AimKind;
    if (LiftTest())
        C.AimKind = AimKind - 16;
    C.Home = ShooterHome;
    C.MoveSeed = MoveSeed;
    C.LaneYaw = rotator(TargetSpot.Location - ShooterHome).Yaw;
    C.Probe = Probe;
    C.ProbePeriod = ProbePeriod;
    C.LieSeed = Seed;
    C.bMoveTest = MoveTest();
    if (C.bMoveTest)
        C.NetUpdateFrequency = 30;   // the maneuver id goes to the watcher with every update
    if (Target == None && !bHumanTarget)
        SetTimer(2.0, false);
}

function NBClient ClientFor(Controller PC)
{
    local NBClient C;
    local int i;

    for (i = 0; i < Clients.Length; i++)
        if (Clients[i] != None && Clients[i].Owner == PC)
            C = Clients[i];
    if (C == None)
    {
        C = Spawn(class'NBClient', PC);
        C.Mut = self;
        Clients[Clients.Length] = C;
    }
    return C;
}

function Timer()
{
    local class<Pawn> PawnClass;
    local Pawn P;

    if (Target != None)
        return;
    Target = Spawn(class'NBTarget');
    Target.PlayerReplicationInfo.SetPlayerName("Target");
    Target.PlayerReplicationInfo.CharacterName = "Jakob";
    PawnClass = class<Pawn>(DynamicLoadObject(Level.Game.DefaultPlayerClassName, class'Class'));
    P = Spawn(PawnClass,,, TargetSpot.Location, rotator(ShooterHome - TargetSpot.Location));
    if (P == None)
    {
        Log("NBERR target pawn spawn failed at "$TargetSpot.Name);
        Target.Destroy();
        Target = None;
        return;
    }
    Target.Possess(P);
    TargetPawn = P;
    if (AimKind == 10)
        P.bAlwaysRelevant = true;
    P.SetMovementPhysics();
    P.SpawnTime = Level.TimeSeconds - 1000;   // no spawn protection, every hit must reach NBRules
    // the usual respawn hook: UTComp creates the pawn's collision copy for ping compensation here
    Level.Game.BaseMutator.ModifyPlayer(P);
    Target.Init(self);
    Log("NBCFG target spawned pawn="$P.Class$" seed="$Seed);
}

// a client joining after the match started waits for a click to spawn; the bench clients never click
function SpawnWaiting()
{
    local Controller C;

    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (PlayerController(C) != None && C.Pawn == None && C.PlayerReplicationInfo != None
            && !C.PlayerReplicationInfo.bOnlySpectator && !C.IsInState('Dead') && Level.Game.bGameEnded == false)
        {
            Log("NBCFG spawning waiting player "$C.PlayerReplicationInfo.PlayerName);
            Level.Game.RestartPlayer(C);
        }
}

function int TeamOf(Pawn P)
{
    if (P == None)
        return -1;
    return P.GetTeamNum();
}

function int TargetPing()
{
    if (bHumanTarget && TargetPawn != None && TargetPawn.PlayerReplicationInfo != None)
        return 4 * TargetPawn.PlayerReplicationInfo.Ping;
    return -1;
}

function LogHit(int Damage, Pawn Injured, Pawn InstigatedBy, vector HitLocation, class<DamageType> DamageType)
{
    local bool bHeadHit;

    bHeadHit = InStr(Caps(string(DamageType.Name)), "HEAD") >= 0;
    Hits++;
    if (bHeadHit)
        HeadHits++;
    Log("NBHIT t="$Level.TimeSeconds$" dmg="$Damage$" type="$DamageType.Name$" head="$int(bHeadHit)
        $" dist="$int(VSize(Injured.Location - ShooterHome))$" tv="$int(VSize(Injured.Velocity))
        $" ph="$GetEnum(enum'EPhysics', Injured.Physics)$" hz="$int(HitLocation.Z - Injured.Location.Z));
}

// a moving shooter (bench client with a move seed) must stay near its spot and keep the target in sight
function KeepShooter(float DeltaTime)
{
    local vector D;

    if (ShooterPawn == None || ShooterPawn.Health <= 0 || ShooterSpot == None || AimKind == 15)
        return;
    // the translocator, own-knockback, and lie-wall tests intentionally break normal LOS
    if (TargetPawn != None && WStyle != 5 && !DuelTest() && AimKind != 4 && AimKind != 10 && !LiftTest() && !FastTrace(TargetPawn.Location, ShooterPawn.Location + ShooterPawn.EyePosition()))
        ShooterHidden += DeltaTime;
    else
        ShooterHidden = 0;
    D = (ShooterPawn.Location - ShooterHome) * vect(1,1,0);
    if (Probe == 3 && Level.TimeSeconds >= NextShooterProbe)
    {
        NextShooterProbe = Level.TimeSeconds + 0.1;
        Log("NBSLANE t="$Level.TimeSeconds$" x="$int(D.X)$" y="$int(D.Y)$" z="$int(ShooterPawn.Location.Z - ShooterHome.Z)
            $" speed="$int(VSize(ShooterPawn.Velocity * vect(1,1,0)))$" reset="$ShooterResets$" hidden="$ShooterHidden$" leash="$int(ShooterLeash));
    }
    if (VSize(D) > ShooterLeash || ShooterHidden > 2.0 * Level.TimeDilation || ShooterPawn.Location.Z < ShooterHome.Z - 150)
    {
        ShooterResets++;
        PlaceShooter(ShooterPawn);
        ShooterPawn.Velocity = vect(0,0,0);
        ShooterHidden = 0;
        LastShooterLoc = ShooterPawn.Location;
        Log("NBMOVE shooter reset t="$Level.TimeSeconds$" resets="$ShooterResets$" d2="$int(VSize(D))$" dz="$int(ShooterPawn.Location.Z - ShooterHome.Z)$" hidden="$ShooterHidden);
    }
}

// every shot moves the weapon's next fire time forward on the server too.
// Tap weapons: any move counts, at most one per debounce (one LG shot can move the timer more than once with HexedNET).
// Other styles: only a move to at least a quarter of the refire time ahead (pressing the button sets it to now + PreFireTime).
function CountShots()
{
    local Weapon W;
    local WeaponFire FM;
    local int M, I;
    local float NFT, Now, Deb;
    local bool bShot;

    if (ShooterPawn == None || ShooterPawn.Weapon == None)
        return;
    W = ShooterPawn.Weapon;
    Now = Level.TimeSeconds;
    if (W != ModeW)
    {
        ModeW = W;
        for (M = 0; M < 2; M++)
            if (W.GetFireMode(M) != None)
                ModeNFT[M] = W.GetFireMode(M).NextFireTime;
        return;
    }
    if (!IsBenchWeapon(W))
        return;
    for (M = 0; M < 2; M++)
    {
        FM = W.GetFireMode(M);
        if (FM == None || FM.NextFireTime == ModeNFT[M])
            continue;
        NFT = FM.NextFireTime;
        ModeNFT[M] = NFT;
        Deb = FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate);
        if (Now - ModeShotT[M] <= Deb)
            continue;
        if (WStyle == 0 && M == WMode)
            bShot = true;
        else
            bShot = NFT - Now > 0.25 * FM.FireRate && !(FM.PreFireTime > 0 && Abs(NFT - Now - FM.PreFireTime) < 0.005);
        if (!bShot || AlignedNFT(W, M, NFT))
            continue;
        ModeShotT[M] = Now;
        ModeShots[M]++;
        if (M == WMode)
        {
            ServerShots++;
            NFTShots++;
            // Read only after a counted event. Other packages may lack this property.
            if (Probe != 0 && W.IsA('NewNet_SniperRifle'))
                Log("NBCLOCK n="$ServerShots$" observed="$Now$" received="$W.GetPropertyText("TRULastReport"));
            if (AimKind == 8)
                for (I = 0; I < Clients.Length; I++)
                    if (Clients[I] != None && !Clients[I].bTargetRole && Clients[I].Owner == ShooterPawn.Controller)
                        Clients[I].ClientBodyShot(ModeShots[M]);
        }
        ViewCheck("shot");
        Log("NBSSHOT t="$Now$" mode="$M$" n="$ModeShots[M]$" bang="$BlockAngle()$" tv="$TargetSpeed()$" sh="$ShieldUp()$LiftState()
            $" down="$int(bTapDown)$" since="$int(1000 * (Now - TapT)));
        if (AimKind >= 13 && AimKind <= 15 && M == WMode)
            CheckStuckShot(Now);
    }
}

// tap test: the client pressed (bDown) or released the fire button
function SetTap(bool bDown, int Seq)
{
    if (Seq != TapSeqSrv + 1)
        Log("NBTAPGAP t="$Level.TimeSeconds$" seq="$Seq$" last="$TapSeqSrv);
    TapSeqSrv = Seq;
    bTapDown = bDown;
    TapT = Level.TimeSeconds;
    if (bDown)
    {
        TapPresses++;
        StuckRun = 0;
        if (AimKind == 15 && KillAt == 0 && RespawnAt == 0 && Level.TimeSeconds >= NextKillOK && ShooterPawn != None
            && ShooterPawn.Health > 0 && FRand() < 0.5)
            KillAt = Level.TimeSeconds + 0.25 * FRand();
    }
    Log("NBTAPS t="$TapT$" seq="$Seq$" down="$int(bDown)$" firing="$int(BenchFiring()));
}

// death test: kill the shooter when due, respawn it later (a player pressing fire to respawn)
function DeathTest(float Now)
{
    if (AimKind != 15)
        return;
    if (KillAt > 0 && Now >= KillAt)
    {
        KillAt = 0;
        if (ShooterPawn != None && ShooterPawn.Health > 0 && ShooterPawn.Controller != None)
        {
            ShooterC = ShooterPawn.Controller;
            Deaths++;
            Log("NBDEATH t="$Now$" n="$Deaths$" down="$int(bTapDown)$" firing="$int(BenchFiring())$" since="$int(1000 * (Now - TapT)));
            ShooterPawn.Died(None, class'DamageType', ShooterPawn.Location);
            RespawnAt = Now + 4.0;   // fallback: the client respawns itself by clicking fire
            NextKillOK = Now + 8.0 + 8.0 * FRand();
        }
    }
    // retried every 0.5 s until the shooter has a live pawn again (it may also respawn itself by holding fire)
    if (RespawnAt > 0 && Now >= RespawnAt)
    {
        if (ShooterC == None || Level.Game.bGameEnded || (ShooterC.Pawn != None && ShooterC.Pawn.Health > 0))
            RespawnAt = 0;
        else
        {
            RespawnAt = Now + 0.5;
            Log("NBRESPAWN t="$Now$" down="$int(bTapDown)$" state="$ShooterC.GetStateName()$" pawn="$int(ShooterC.Pawn != None));
            if (ShooterC.Pawn != None && ShooterC.Pawn.Health <= 0)
                ShooterC.Pawn = None;
            Level.Game.RestartPlayer(ShooterC);
        }
    }
}

// death test: the map's spawn points and weapon spots, once
function LogMap()
{
    local NavigationPoint N;
    local xWeaponBase B;
    local Pickup K;

    if (bMapLogged)
        return;
    bMapLogged = true;
    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
        if (PlayerStart(N) != None)
            Log("NBMAP start="$N$" loc="$N.Location$" yaw="$N.Rotation.Yaw);
    foreach AllActors(class'xWeaponBase', B)
        Log("NBMAP base="$B$" weapon="$B.WeaponType$" loc="$B.Location);
    foreach AllActors(class'Pickup', K)
        Log("NBMAP pickup="$K$" class="$K.Class$" inv="$K.InventoryType$" loc="$K.Location);
}

// death test with NBStart: move the new shooter onto that spawn point, as if the game had picked it
function MoveToStart(Pawn P)
{
    local NavigationPoint N;
    local string Nm;

    if (ForceStart == "")
        return;
    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
    {
        Nm = string(N.Name);
        if (PlayerStart(N) != None && (Nm ~= ForceStart || Nm ~= ("PlayerStart" $ ForceStart) || Right(Nm, Len(ForceStart) + 1) ~= ("t" $ ForceStart)))
        {
            P.SetLocation(N.Location);
            P.SetRotation(N.Rotation);
            if (P.Controller != None)
                P.Controller.ClientSetRotation(N.Rotation);
            return;
        }
    }
    Log("NBERR NBStart "$ForceStart$" not found");
}

// death test: every pickup the shooter touches
function PickupQuery(Pawn Other, Pickup Item)
{
    if (AimKind == 15 && Other == ShooterPawn && Item != None)
        Log("NBPICKUP t="$Level.TimeSeconds$" item="$Item$" inv="$Item.InventoryType$" down="$int(bTapDown)$" firing="$int(BenchFiring())
            $" w="$Other.Weapon);
}

// death test: which spawn point the game used
function LogSpawn(Pawn P)
{
    local NavigationPoint N, Best;
    local float D, BestD;

    BestD = 1000000;
    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
        if (PlayerStart(N) != None)
        {
            D = VSize(N.Location - P.Location);
            if (D < BestD)
            {
                BestD = D;
                Best = N;
            }
        }
    Log("NBSPAWN t="$Level.TimeSeconds$" start="$Best$" d="$int(BestD)$" loc="$P.Location$" down="$int(bTapDown)$" deaths="$Deaths);
}

// the server's bench fire mode is in its firing state
function bool BenchFiring()
{
    local WeaponFire FM;

    if (ShooterPawn == None || ShooterPawn.Weapon == None || !IsBenchWeapon(ShooterPawn.Weapon))
        return false;
    FM = ShooterPawn.Weapon.GetFireMode(WMode);
    return FM != None && FM.bIsFiring;
}

// a server shot while the client's button has been up for 0.45 s: no start the client sent can explain it
// (a delayed start fires at most one refire wait after the press, and the client presses only when it is ready)
function CheckStuckShot(float Now)
{
    if (bTapDown || TapSeqSrv == 0 || Now - TapT < 0.45)
        return;
    StuckShots++;
    StuckRun++;
    if (StuckRun == 1)
        StuckRuns++;
    Log("NBSTUCK t="$Now$" run="$StuckRuns$" n="$StuckRun$" up="$int(1000 * (Now - TapT))$" seq="$TapSeqSrv);
}

// tap test: the server's fire mode stays in its firing state with the button up (also between shots)
function CheckStuckState(float Now)
{
    local bool B;

    if (AimKind < 13 || AimKind > 15 || TapSeqSrv == 0)
        return;
    B = !bTapDown && Now - TapT > 0.45 && BenchFiring();
    if (B && !bStuckState)
    {
        StuckStates++;
        StuckStateT = Now;
        Log("NBSTUCKSTATE t="$Now$" on=1 n="$StuckStates$" up="$int(1000 * (Now - TapT))$" seq="$TapSeqSrv);
    }
    else if (!B && bStuckState)
        Log("NBSTUCKSTATE t="$Now$" on=0 dur="$int(1000 * (Now - StuckStateT))$" seq="$TapSeqSrv$" down="$int(bTapDown));
    bStuckState = B;
}

// Diagnostic controller direction, not a reconstruction of a modified rewind trace.
function ViewCheck(string Kind)
{
    local vector D, Side;
    if (AimKind != 8 || ShooterPawn == None || ShooterPawn.Controller == None || TargetPawn == None)
        return;
    D = TargetPawn.Location - ShooterPawn.Location - ShooterPawn.EyePosition();
    Side = Normal(vector(ShooterPawn.Controller.Rotation) cross vect(0,0,1));
    Log("NBVIEW kind="$Kind$" t="$Level.TimeSeconds$" n="$ModeShots[WMode]$" offset="$(D dot Side)$" speed="$(TargetPawn.Velocity dot Side)$" yaw="$ShooterPawn.Controller.Rotation.Yaw$" radius="$TargetPawn.CollisionRadius);
}

// a netcode that fires on the server from its own request (UTComp 1.51's Bio Rifle) never moves the next fire time
// there: while no shot moved it, a new projectile of the bench weapon leaving the shooter (not a glob split off
// a landed one) with no shot counted in the debounce before it is the shot
function bool ProjShot(Projectile Pr)
{
    local WeaponFire FM;

    if (NFTShots > 0 || ShooterPawn == None || !IsBenchWeapon(ShooterPawn.Weapon))
        return false;
    FM = ShooterPawn.Weapon.GetFireMode(WMode);
    if (FM == None || (ProjectileFire(FM) == None && !FM.IsA('TransFire')))
        return false;
    if (VSize(Pr.Location - ShooterPawn.Location - ShooterPawn.EyePosition()) > 200 + 0.3 * VSize(Pr.Velocity))
        return false;
    return Level.TimeSeconds - ModeShotT[WMode] > FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate);
}

// pressing a mode's button while the other, exclusive mode reloads moves its next fire time to the other's
// (Weapon.StartFire): a ball pressed right after a beam would count twice
function bool AlignedNFT(Weapon W, int M, float NFT)
{
    local WeaponFire O;

    O = W.GetFireMode(1 - M);
    return O != None && O.bModeExclusive && Abs(O.NextFireTime - NFT) < 0.0001;
}

// block test: 1 while the target's shield is up (Shield Gun alt fire with ammo), -1 outside the block test
function int ShieldUp()
{
    local WeaponFire FM;

    if (AimKind != 5)
        return -1;
    if (TargetPawn == None || TargetPawn.Weapon == None || !TargetPawn.Weapon.IsA('ShieldGun'))
        return 0;
    FM = TargetPawn.Weapon.GetFireMode(1);
    return int(FM != None && FM.bIsFiring && TargetPawn.Weapon.AmmoAmount(0) > 0);
}

function int TargetSpeed()
{
    if (TargetPawn == None)
        return -1;
    return int(VSize(TargetPawn.Velocity));
}

// block test: angle between the target's view and the direction to the shooter (the shield blocks up to about 68 degrees)
function int BlockAngle()
{
    local vector F, D;

    if (AimKind != 5 || TargetPawn == None || TargetPawn.Controller == None || ShooterPawn == None)
        return -1;
    F = vector(TargetPawn.Controller.Rotation) * vect(1,1,0);
    D = (ShooterPawn.Location + ShooterPawn.EyePosition() - TargetPawn.Location) * vect(1,1,0);
    return int(Acos(FClamp(Normal(F) dot Normal(D), -1.0, 1.0)) * 180.0 / Pi);
}

// every damage event (NBRules zeroes it). NBHIT keeps the Lightning Gun line of older bench versions; NBDMG has every event.
// Momentum stays only where the test measures knockback: own explosions (aim=self) and hits on the target (aim=knock).
function OnDamage(int OriginalDamage, int Damage, Pawn Injured, Pawn InstigatedBy, vector HitLocation, out vector Momentum, class<DamageType> DamageType)
{
    local string Who, TypeName;
    local bool bHeadHit, bKeep;
    local int i;

    if (HitMin > 0 && TargetPawn != None && Injured == TargetPawn && InstigatedBy != None && InstigatedBy != Injured
        && OriginalDamage >= HitMin)
        LogHit(OriginalDamage, Injured, InstigatedBy, HitLocation, DamageType);

    if (Injured == None)
        return;
    if (Injured == TargetPawn)
        Who = "t";
    else if (Injured == ShooterPawn)
        Who = "s";
    else
        Who = "o";
    TypeName = "none";
    if (DamageType != None)
        TypeName = string(DamageType.Name);
    bHeadHit = InStr(Caps(TypeName), "HEAD") >= 0;
    bKeep = (Who == "s" && AimKind == 4) || (Who == "t" && AimKind == 6);
    ViewCheck("damage");
    Log("NBDMG t="$Level.TimeSeconds$" odmg="$OriginalDamage$" dmg="$Damage$" type="$TypeName$" head="$int(bHeadHit)$" who="$Who
        $" by="$int(InstigatedBy == ShooterPawn)$" mz="$int(VSize(Momentum))$" keep="$int(bKeep)$" hz="$int(HitLocation.Z - Injured.Location.Z)
        $" hd="$int(VSize((HitLocation - Injured.Location) * vect(1,1,0)))$" tv="$int(VSize(Injured.Velocity))$" bang="$BlockAngle());
    // TUS asks the rules twice per hit, the second time with the zero damage returned here
    if (Who == "t" && InstigatedBy == ShooterPawn && (OriginalDamage != 0 || LastTDmgT != Level.TimeSeconds))
    {
        LastTDmgT = Level.TimeSeconds;
        LastTDmg = OriginalDamage;
        for (i = 0; i < Clients.Length; i++)
            if (Clients[i] != None && !Clients[i].bTargetRole && Clients[i].Owner == ShooterPawn.Controller)
                Clients[i].ClientHitAck(Level.TimeSeconds, OriginalDamage);
        if (bKeep && bHumanTarget)
        {
            PushN++;
            for (i = 0; i < Clients.Length; i++)
                if (Clients[i] != None && Clients[i].bTargetRole)
                    Clients[i].ClientKnock(Momentum, PushN);
            PushT = Level.TimeSeconds;
            PushDir = Normal(Momentum * vect(1,1,0));
            PushStage = 0;
            // moved: the target moved since the last tick, so it ran into the projectile in its own move.
            // The engine then sets the velocity from that move and the push is gone on the server itself.
            PushLog = "pre="$int(TargetPawn.Velocity dot PushDir)$" push="$int(Momentum dot PushDir)$" moved="$VSize(TargetPawn.Location - LastTargetLoc)
                $" phys="$int(TargetPawn.Physics)$" stamp="$int(PlayerController(TargetPawn.Controller) != None && PlayerController(TargetPawn.Controller).CurrentTimeStamp != LastTargetStamp)
                $" ticked="$int(Level.TimeSeconds == LastTickT);
        }
    }
    if (!bKeep)
        Momentum = vect(0,0,0);
}

function TrackPush()
{
    local float Age;

    if (PushT <= 0 || TargetPawn == None)
        return;
    Age = (Level.TimeSeconds - PushT) / Level.TimeDilation;
    if (PushStage == 0 || (PushStage == 1 && Age >= 0.05) || (PushStage == 2 && Age >= 0.2) || (PushStage == 3 && Age >= 0.5))
    {
        PushLog = PushLog$" v"$PushStage$"="$int(TargetPawn.Velocity dot PushDir)$"/"$int(TargetPawn.Physics);
        PushStage++;
        if (PushStage == 4)
        {
            Log("NBPUSH t="$PushT$" n="$PushN$" "$PushLog);
            PushT = 0;
        }
    }
}

// the shooter's projectiles on the server: spawn (NBPROJ) and end (NBPEND), to compare with what the client saw
function TrackProjectiles(float DeltaTime)
{
    local Projectile Pr;
    local int i, n;
    local bool bKnown;
    local vector V;

    for (i = Projs.Length - 1; i >= 0; i--)
    {
        Pr = Projs[i].P;
        if (Pr == None || Pr.bDeleteMe || (Pr.bHidden && !Projs[i].bHid))
        {
            EndProj(i, DeltaTime);
            continue;
        }
        Projs[i].L = Pr.Location;
        Projs[i].V = Pr.Velocity;
    }
    if (ShooterPawn == None)
        return;
    foreach DynamicActors(class'Projectile', Pr)
    {
        if (Pr.Instigator != ShooterPawn || Pr.bDeleteMe)
            continue;
        // the chunks of an exploding flak shell are not shots of their own (as NBClient.TrackProj)
        if (Pr.IsA('FlakChunk') && BenchWeapon != "flak")
            continue;
        bKnown = false;
        for (i = 0; i < Projs.Length && !bKnown; i++)
            bKnown = Projs[i].P == Pr;
        if (bKnown)
            continue;
        if (ProjShot(Pr))
        {
            ModeShotT[WMode] = Level.TimeSeconds;
            ModeShots[WMode]++;
            ServerShots++;
            Log("NBSSHOT t="$Level.TimeSeconds$" mode="$WMode$" n="$ModeShots[WMode]$" bang="$BlockAngle()$" tv="$TargetSpeed()$" sh="$ShieldUp()$" src=proj");
        }
        n = Projs.Length;
        Projs.Length = n + 1;
        Projs[n].P = Pr;
        Projs[n].Id = ++ProjIds;
        Projs[n].T0 = Level.TimeSeconds;
        Projs[n].L = Pr.Location;
        Projs[n].V = Pr.Velocity;
        Projs[n].bHid = Pr.bHidden;
        Projs[n].Shot = ServerShots;
        V = Normal(Pr.Velocity);
        if (VSize(Pr.Velocity) < 1)
            V = vector(Pr.Rotation);
        Log("NBPROJ t="$Level.TimeSeconds$" id="$Projs[n].Id$" cls="$Pr.Class.Name$" shot="$ServerShots$" hid="$int(Pr.bHidden)
            $" x="$int(Pr.Location.X)$" y="$int(Pr.Location.Y)$" z="$int(Pr.Location.Z)$" v="$int(VSize(Pr.Velocity))
            $" dx="$int(1000 * V.X)$" dy="$int(1000 * V.Y)$" dz="$int(1000 * V.Z));
    }
}

function EndProj(int i, float DeltaTime)
{
    local vector E, HL, HN;
    local float TD;

    E = Projs[i].L;
    if (Projs[i].P != None)
        E = Projs[i].P.Location;
    else if (Trace(HL, HN, E + Projs[i].V * DeltaTime * 1.5, E, true) != None)
        E = HL;
    TD = -1;
    if (TargetPawn != None)
        TD = VSize(E - TargetPawn.Location);
    Log("NBPEND t="$Level.TimeSeconds$" id="$Projs[i].Id$" age="$(Level.TimeSeconds - Projs[i].T0)$" x="$int(E.X)$" y="$int(E.Y)$" z="$int(E.Z)
        $" td="$int(TD)$" hit="$int(LastTDmgT >= Level.TimeSeconds - DeltaTime - 0.02)$" hdmg="$LastTDmg$" shot="$Projs[i].Shot);
    Projs.Remove(i, 1);
}

// endless ammo for the bench weapon (also when it is not in hand), and a new one if it is gone (Redeemer)
function KeepWeapon()
{
    local Inventory Inv;
    local Weapon Found;
    local int i;

    if (ShooterPawn == None || ShooterPawn.Health <= 0 || Level.TimeSeconds < NextGive)
        return;
    NextGive = Level.TimeSeconds + 0.5;
    for (Inv = ShooterPawn.Inventory; Inv != None && i < 100; Inv = Inv.Inventory)
    {
        i++;
        if (Weapon(Inv) != None && WClass != None && ClassIsChildOf(Inv.Class, WClass))
            Found = Weapon(Inv);
    }
    if (Found == None)
    {
        ShooterPawn.GiveWeapon(Level.Game.BaseMutator.GetInventoryClassOverride(WClassName));
        Log("NBCFG weapon given again t="$Level.TimeSeconds);
        return;
    }
    SingleRifle(AssaultRifle(Found));
    Found.SuperMaxOutAmmo();
    // its recoil carried the still shooter off its spot
    if (BenchWeapon == "avril")
        Found.GetFireMode(0).SetPropertyText("KickMomentum", "(X=0,Y=0,Z=0)");
    // the Redeemer ignores SuperMaxOutAmmo: one shot and the client never got it back in hand
    if (!Found.HasAmmo())
        Found.AddAmmo(1, WMode);
}

// UTComp warmup gives the weapons with Weapon.Loaded(), which makes the Assault Rifle dual; F51 then also fires
// it at the dual rate (x0.55) on both ends, the other mods keep 0.16 s. One rifle for every netcode.
function SingleRifle(AssaultRifle AR)
{
    local WeaponFire F;

    if (AR == None || !AR.bDualMode)
        return;
    AR.bDualMode = false;
    F = AR.GetFireMode(0);
    if (F != None)
    {
        F.FireRate = F.default.FireRate;
        F.Spread = F.default.Spread;
    }
    Log("NBCFG single rifle t="$Level.TimeSeconds$" rate="$(F != None && F.FireRate == F.default.FireRate));
}

// translocator test: the server sees the shooter teleport
function CheckTeleport()
{
    if (ShooterPawn == None || WStyle != 5)
        return;
    if (ShooterPawn == LastShooterPawn && VSize(ShooterPawn.Location - LastShooterLoc) > 150)
        Log("NBSTELE t="$Level.TimeSeconds$" jump="$int(VSize(ShooterPawn.Location - LastShooterLoc)));
    LastShooterPawn = ShooterPawn;
    LastShooterLoc = ShooterPawn.Location;
}

// Safety net only: a reset teleports the target in the middle of a measurement. 650 uu was within reach of its normal
// movement on an open map (7-22 resets per run).
function float TargetLeash()
{
    if (AimKind == 22)
        return 2000;    // the pads' circuit is 1400 uu long
    return 1000;
}

// a player-controlled target must stay on its strafe line too
function KeepHumanTarget()
{
    local vector D;

    if (!bHumanTarget || TargetPawn == None || TargetPawn.Health <= 0)
        return;
    D = (TargetPawn.Location - TargetSpot.Location) * vect(1,1,0);
    if (Probe != 0 && Level.TimeSeconds >= NextProbe)
    {
        NextProbe = Level.TimeSeconds + 0.1;
        Log("NBLANE t="$Level.TimeSeconds$" x="$int(D.X)$" y="$int(D.Y)$" z="$int(TargetPawn.Location.Z - TargetSpot.Location.Z)
            $" speed="$int(VSize(TargetPawn.Velocity * vect(1,1,0)))$" phys="$int(TargetPawn.Physics)$" reset="$TargetResets);
    }
    if (VSize(D) > TargetLeash() || TargetPawn.Location.Z < TargetSpot.Location.Z - 200)
    {
        TargetResets++;
        TargetPawn.SetLocation(TargetSpot.Location);
        TargetPawn.Velocity = vect(0,0,0);
        Log("NBMOVE target reset t="$Level.TimeSeconds$" resets="$TargetResets$" d2="$int(VSize(D)));
    }
}

function Tick(float DeltaTime)
{
    local float Now;

    Frames++;
    Now = Level.TimeSeconds;
    CountShots();
    CheckStuckState(Now);
    DeathTest(Now);
    TrackProjectiles(DeltaTime);
    if (DuelTest())
        CheckDuel();
    else if (MoveTest())
        PushManeuver();
    KeepShooter(DeltaTime);
    CheckTeleport();
    TrackPush();
    KeepHumanTarget();
    LastTickT = Level.TimeSeconds;
    if (TargetPawn != None)
    {
        LastTargetLoc = TargetPawn.Location;
        if (PlayerController(TargetPawn.Controller) != None)
            LastTargetStamp = PlayerController(TargetPawn.Controller).CurrentTimeStamp;
    }
    KeepWeapon();
    if (StatStart == 0)
        StatStart = Now;
    if (Now - StatStart < 2.0 * Level.TimeDilation)
        return;
    SpawnWaiting();
    if (ShooterPawn != None && ShooterPawn.Weapon != None)
        ShooterPawn.Weapon.SuperMaxOutAmmo();
    if (ShooterPawn != None && ShooterPawn.PlayerReplicationInfo != None)
        Log("NBSTAT t="$Now$" tick="$(Frames * Level.TimeDilation / (Now - StatStart))$" ping="$(4 * ShooterPawn.PlayerReplicationInfo.Ping)
            $" hits="$Hits$" head="$HeadHits$" shots="$ServerShots$" man="$ManStarts$" sresets="$ShooterResets$" tresets="$TargetResets$" tping="$TargetPing()
            $" presses="$TapPresses$" stuck="$StuckShots$" stuckruns="$StuckRuns$" stuckstates="$StuckStates$" deaths="$Deaths);
    if (DuelFrames > 0)
        Log("NBDUEL t="$Now$" ticks="$DuelFrames$" sstill="$ShooterStill$" tstill="$TargetStill$" dmin="$int(DuelMin)$" dmax="$int(DuelMax));
    LogNetcodeInfo();
    Frames = 0;
    StatStart = Now;
}

function PushManeuver()
{
    local int i;

    for (i = 0; i < Clients.Length; i++)
        if (Clients[i] != None && !Clients[i].bTargetRole)
            Clients[i].CurMan = CurMan;
}

// third-party netcode diagnostics: HexedNET's per-player RTT estimate (read by property name, no package dependency)
function LogNetcodeInfo()
{
    local Actor A;
    local string S;

    foreach DynamicActors(class'Actor', A)
        if (A.IsA('HxNTClient'))
            S = S$" ["$A.Owner$" rtt="$A.GetPropertyText("AvgRTT")$" cdt="$A.GetPropertyText("ClientAvgDT")$" pings="$A.GetPropertyText("PingCount")$"]";
    if (S != "")
        Log("NBNET hexed"$S);
}

defaultproperties
{
    FriendlyName="TRU NetBench"
    Description="Measures hit registration of any weapon with a scripted target. Test servers only."
    Aim="body"
    BenchWeapon="lg"
    Seed=1
    Leash=450
    MinDist=900
    MaxDist=3500
    PreferDist=1600
    DodgeChance=0.30
    JumpChance=0.15
    MinSeg=0.25
    MaxSeg=1.0
}
