//-----------------------------------------------------------
// TRUNetBench: measures how many Lightning Gun hits the client saw that the server registered.
// Server side: picks a shooter spot and a target spot with open space for strafing, spawns
// a scripted target (NBTarget), gives the human shooter an LG with endless ammo, zeroes all
// damage (NBRules) and logs every hit on the target. The client side (NBClient) aims and fires.
// Test servers only, never on the live server.
//
// Options (TRUNetBench.ini [<package>.NBMut] or URL ?NBAim=head?NBSeed=7 …):
//   Aim       body | head | miss | move   what the shooter aims at (miss: beside the body, see NBClient);
//             move = smoothness test: the target client (HumanTarget) runs every maneuver next to a wall, the shooter only watches
//   Seed      target movement sequence (same seed = same movement)
//   HumanTarget  1 = the target is a second client named BenchTarget (moves itself, NBMoveInteraction), not a bot (URL NBHumanTarget)
//   MoveSeed  shooter strafes and dodges (NBMoveInteraction) with this seed, 0 = shooter stands (URL NBMove)
//   Leash     how far the target strafes from its spot (uu)
//   MinDist, MaxDist, PreferDist   shooter-target distance (uu)
//   DodgeChance, JumpChance, MinSeg, MaxSeg   target movement pattern
//-----------------------------------------------------------
class NBMut extends Mutator config(TRUNetBench);

var config string Aim;
var config int Seed;
var config int MoveSeed;
var config bool bHumanTarget;
var config float Leash, MinDist, MaxDist, PreferDist;
var config float DodgeChance, JumpChance, MinSeg, MaxSeg;

var NavigationPoint ShooterSpot, TargetSpot;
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
var int ServerShots;            // shooter's LG shots seen by the server (any netcode, also without TRUNET)
var float LastShotNFT;
var Weapon LastShotW;
var float LastShotTime;
var float ShooterHidden;
var byte CurMan;                // smoothness test: maneuver the moving player runs now
var int ManStarts;
var float WallD;                // smoothness test: distance from the target spot to its wall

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
    Log("NBCFG cfg map="$Left(string(Level), InStr(string(Level), "."))$" aim="$Aim$" seed="$Seed$" move="$MoveSeed$" humantarget="$bHumanTarget$" leash="$int(Leash)
        $" dodge="$DodgeChance$" jump="$JumpChance$" seg="$MinSeg$"-"$MaxSeg
        $" tickmax="$ConsoleCommand("get IpDrv.TcpNetDriver NetServerMaxTickRate"));
}

function ReadOptions()
{
    local string URL, S;

    URL = Level.GetLocalURL();
    if (InStr(URL, "?") < 0)
        return;
    URL = Mid(URL, InStr(URL, "?"));
    S = Level.Game.ParseOption(URL, "NBAim");       if (S != "") Aim = S;
    S = Level.Game.ParseOption(URL, "NBSeed");      if (S != "") Seed = int(S);
    S = Level.Game.ParseOption(URL, "NBLeash");     if (S != "") Leash = float(S);
    S = Level.Game.ParseOption(URL, "NBDodge");     if (S != "") DodgeChance = float(S);
    S = Level.Game.ParseOption(URL, "NBJump");      if (S != "") JumpChance = float(S);
    S = Level.Game.ParseOption(URL, "NBDist");      if (S != "") PreferDist = float(S);
    S = Level.Game.ParseOption(URL, "NBMove");      if (S != "") MoveSeed = int(S);
    S = Level.Game.ParseOption(URL, "NBHumanTarget"); if (S != "") bHumanTarget = bool(S);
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

function bool MoveTest()
{
    return Aim ~= "move";
}

// distance to a wall along Dir (world geometry only), 9999 = none within 700 uu
function float WallAt(vector L, vector Dir)
{
    local vector HL, HN;

    if (Trace(HL, HN, L + Dir * 700, L, false) == None)
        return 9999;
    return VSize((HL - L) * vect(1,1,0));
}

function SetManeuver(byte Man)
{
    CurMan = Man;
    ManStarts++;
}

function PickSpots()
{
    local NavigationPoint A, B;
    local float D, Score, Best, Open;
    local vector Dir, P;
    local float W1, W2, Wall;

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
            if (D < MinDist || D > MaxDist || Abs(B.Location.Z - A.Location.Z) > 250)
                continue;
            if (!FastTrace(B.Location, A.Location))
                continue;
            Dir = Normal((B.Location - A.Location) * vect(1,1,0));
            P = Dir cross vect(0,0,1);
            Open = FMin(OpenSpace(B.Location, P, A.Location), OpenSpace(B.Location, -P, A.Location));
            Score = FMin(Open, Leash) * 100 - Abs(D - PreferDist);
            if (MoveTest())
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
        Other.SpawnTime = Level.TimeSeconds - 1000;   // no spawn protection
        Other.SetLocation(TargetSpot.Location);
        Other.SetRotation(rotator(ShooterSpot.Location - TargetSpot.Location));
        Other.Controller.ClientSetRotation(rotator(ShooterSpot.Location - TargetSpot.Location));
        C = ClientFor(Other.Controller);
        C.bTargetRole = true;
        C.MoveSeed = Seed;
        C.bMoveTest = MoveTest();
        Log("NBCFG human target pawn="$Other.Class$" seed="$Seed);
        return;
    }

    ShooterPawn = Other;
    Other.SetLocation(ShooterSpot.Location);
    Other.SetRotation(rotator(TargetSpot.Location - ShooterSpot.Location));
    Other.Controller.ClientSetRotation(rotator(TargetSpot.Location - ShooterSpot.Location));
    Other.GiveWeapon(Level.Game.BaseMutator.GetInventoryClassOverride("XWeapons.SniperRifle"));

    C = ClientFor(Other.Controller);
    C.bHead = (Aim ~= "head");
    C.bMiss = (Aim ~= "miss");
    C.MoveSeed = MoveSeed;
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
    P = Spawn(PawnClass,,, TargetSpot.Location, rotator(ShooterSpot.Location - TargetSpot.Location));
    if (P == None)
    {
        Log("NBERR target pawn spawn failed at "$TargetSpot.Name);
        Target.Destroy();
        Target = None;
        return;
    }
    Target.Possess(P);
    TargetPawn = P;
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
        $" dist="$int(VSize(Injured.Location - ShooterSpot.Location))$" tv="$int(VSize(Injured.Velocity))
        $" ph="$GetEnum(enum'EPhysics', Injured.Physics)$" hz="$int(HitLocation.Z - Injured.Location.Z));
}

// a moving shooter (bench client with a move seed) must stay near its spot and keep the target in sight
function KeepShooter(float DeltaTime)
{
    local vector D;

    if (ShooterPawn == None || ShooterPawn.Health <= 0 || ShooterSpot == None)
        return;
    if (TargetPawn != None && !FastTrace(TargetPawn.Location, ShooterPawn.Location + ShooterPawn.EyePosition()))
        ShooterHidden += DeltaTime;
    else
        ShooterHidden = 0;
    D = (ShooterPawn.Location - ShooterSpot.Location) * vect(1,1,0);
    if (VSize(D) > 450 || ShooterHidden > 2.0 * Level.TimeDilation || ShooterPawn.Location.Z < ShooterSpot.Location.Z - 150)
    {
        ShooterResets++;
        ShooterPawn.SetLocation(ShooterSpot.Location);
        ShooterPawn.Velocity = vect(0,0,0);
        ShooterHidden = 0;
        Log("NBMOVE shooter reset t="$Level.TimeSeconds$" resets="$ShooterResets$" d2="$int(VSize(D))$" dz="$int(ShooterPawn.Location.Z - ShooterSpot.Location.Z)$" hidden="$ShooterHidden);
    }
}

// every shot moves the weapon's next fire time forward on the server too
function CountShots()
{
    local Weapon W;

    if (ShooterPawn == None || ShooterPawn.Weapon == None)
        return;
    W = ShooterPawn.Weapon;
    if (W != LastShotW)
    {
        LastShotW = W;
        LastShotNFT = W.GetFireMode(0).NextFireTime;
        return;
    }
    if (W.GetFireMode(0).NextFireTime != LastShotNFT)
    {
        LastShotNFT = W.GetFireMode(0).NextFireTime;
        // one LG shot can move the timer more than once (HexedNET); the LG refires every 1.6 s
        if (W.IsA('SniperRifle') && Level.TimeSeconds - LastShotTime > 0.5 * Level.TimeDilation)
        {
            ServerShots++;
            LastShotTime = Level.TimeSeconds;
        }
    }
}

// a player-controlled target must stay on its strafe line too
function KeepHumanTarget()
{
    local vector D;

    if (!bHumanTarget || TargetPawn == None || TargetPawn.Health <= 0)
        return;
    D = (TargetPawn.Location - TargetSpot.Location) * vect(1,1,0);
    if (VSize(D) > 650 || TargetPawn.Location.Z < TargetSpot.Location.Z - 200)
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
    if (MoveTest())
        PushManeuver();
    KeepShooter(DeltaTime);
    KeepHumanTarget();
    if (StatStart == 0)
        StatStart = Now;
    if (Now - StatStart < 2.0 * Level.TimeDilation)
        return;
    SpawnWaiting();
    if (ShooterPawn != None && ShooterPawn.Weapon != None)
        ShooterPawn.Weapon.SuperMaxOutAmmo();
    if (ShooterPawn != None && ShooterPawn.PlayerReplicationInfo != None)
        Log("NBSTAT t="$Now$" tick="$(Frames * Level.TimeDilation / (Now - StatStart))$" ping="$(4 * ShooterPawn.PlayerReplicationInfo.Ping)
            $" hits="$Hits$" head="$HeadHits$" shots="$ServerShots$" man="$ManStarts$" sresets="$ShooterResets$" tresets="$TargetResets$" tping="$TargetPing());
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
    Description="Measures Lightning Gun hit registration with a scripted target. Test servers only."
    Aim="body"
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
