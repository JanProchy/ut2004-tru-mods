//-----------------------------------------------------------
// TRUNetBench: the shooter, runs on the owning client. Every frame it aims exactly at the
// target as the client shows it (the centre of the body, or the head bone of the current
// animation). It fires an instant-hit weapon only when its own trace from the eye hits the target (and the
// head, in head mode), so every logged shot is one the player would call a hit.
// Shots are logged as NBSHOT lines in the client log; server hits are NBHIT/NBDMG lines.
// Miss mode (Aim=miss): it aims beside the body by a random gap (MissMin-MissMax uu past the collision cylinder,
// alternating sides) and fires only when its own trace misses, so every server hit is one the player did not earn.
//
// Other weapons (WId, set by NBMut.ApplyWeapon) use a fire style:
//   tap       one press per shot, like the Lightning Gun (shock, flak, rockets, bio, AVRiL, mines, redeemer)
//   hold      the button stays down while the aim is on the target (minigun, assault rifle, link gun)
//   release   charged: held for WHold seconds, fires on release (AR grenade, bio charge, rocket load, shield)
//   detonate  grenade launcher: fires a grenade, detonates it when it has landed
//   combo     shock core, then the beam into the core next to the target
//   trans     translocator: throws the beacon beside its spot, teleports when it has landed
// Projectile weapons lead the target (time of flight with the learned projectile speed, ballistic arc for
// falling projectiles). Every own projectile is tracked (NBPROJ/NBPEND): when it appeared after the shot,
// how often its position was corrected, where it ended and the damage the shooter expected from that.
// The server confirms every hit on the target (NBACK) and every knockback on a human target (NBKNOCK).
//-----------------------------------------------------------
class NBClient extends Info;

const ST_TAP = 0;
const ST_HOLD = 1;
const ST_RELEASE = 2;
const ST_DETONATE = 3;
const ST_COMBO = 4;
const ST_TRANS = 5;

const AIM_BODY = 0;
const AIM_HEAD = 1;
const AIM_MISS = 2;
const AIM_FEET = 3;
const AIM_SELF = 4;
const AIM_BLOCK = 5;
const AIM_KNOCK = 6;
const AIM_MOVE = 7;
const AIM_LIE_BODY = 8;
const AIM_LIE_HEAD = 9;
const AIM_LIE_WALL = 10;
const AIM_LIE_HIGH = 11;
const AIM_LIE_EYE = 12;
const AIM_TAP = 13;           // stuck-fire test: human-like LMB taps around the refire time (Lightning Gun)
const AIM_TAPHOLD = 14;       // stuck-fire test, mostly long holds (several refires per press)
const AIM_DUEL = 19;          // smoothness with both players moving on open floor, measured on both clients
const AIM_DUELWALL = 20;      // same, the target does wall dodges only
const AIM_MOVELIFT = 21;
const AIM_MOVEPAD = 22;
const AIM_DEATH = 15;         // stuck-fire test, taps; the server kills the shooter right after some presses (NBMut)

const MAXPROJ = 64;
const REST = 0.02;           // s from ready to the next press, more than a server tick: see Rested
const KBDV = 60.0;           // velocity change in one frame that is a knockback (walking changes it by about 35 uu/s per frame)

var bool bHead;
var bool bMiss;
var bool bMissVert;          // lift-miss: the miss gap is above the cylinder, not beside it
var float MissMin, MissMax;
var float MissGap, ShotGap;
var int MissSide;
var int MoveSeed;
var int Probe, LaneYaw;
var float ProbePeriod, NextProbePress, ProbeStop;
var bool bProbeDrained;
var bool bTargetRole;        // this client is the BenchTarget: it only moves and faces the shooter
var bool bMoveTest;          // smoothness test (Aim=move): the target runs every maneuver, the shooter only watches
var byte CurMan;             // maneuver the moving player runs now (server -> watching client); duel: the opponent's + 1, 0 = not moving yet
var NBMut Mut;               // server side
var NBSmooth Smooth;         // how smoothly this client sees the other player (watcher) or its own pawn (moving player)
var NBSmooth PeerSmooth;     // duel: how smoothly this client sees the opponent (Smooth is its own pawn)
var NBAngle View;            // duel: the same in degrees on the own screen
var NBMoveInteraction Mover;

var float LastNFT, FireHold, StatStart, NextSwitch, ReleaseT;
var int Frames, Shots;
var bool bOnBody, bOnHead;
var float AimDist;
var Weapon LastW;
var xPawn DuelPeer;
var Pawn LastPawn;        // switching to the LG before the pawn and its inventory replicated broke the weapon's
var float PawnSince;       // client state for the whole run (HexedNET: 'ClientState was WRONG', up to 88 % unreg)
var float LastShotTime;   // some netcodes move the fire timer several times per shot (HexedNET)

// bench weapon (server -> client)
var string WId, WClassName;
var byte WMode, WStyle, AimKind;
var float WHold;
var vector Home;             // the shooter's spot

var class<Weapon> WClass;
var bool bCfgLogged;
var float ModeNFT[2], ModeShotT[2];
var int ModeShots[2];
var float LastAnyShotT;
var float TapT, TapNFT;      // a short press of the other fire mode (combo, detonate, trans)
var int TapMode;
var float PressT, LastHeld;  // release style: when the button went down
var int Phase;               // detonate, combo, trans: current step
var float PhaseT, SettleT, CoreBest, CoreDist, ComboShotT;
var bool bComboAim;
var Projectile Core;
var int Combos, Teles, Dets;
var vector PreTele, LastLoc;
var int TransSide;

// learned projectile speed (bench mode's projectile class)
var class<Projectile> SpeedCls;
var float LearnS, LearnA, LearnG;
var int LearnN;

// own projectiles as this client sees them
struct CProj
{
    var Projectile P;
    var class<Projectile> Cls;
    var int Id, Shot, Corr;
    var float T0, CorrMax, Dmg, Rad;
    var vector L, V, L0;
    var bool bFall, bArc;
    var float VZ0;
};
var array<CProj> CP;
var int ProjIds, ProjShots;
var float LastProjShotT, LastPEndT, PrevPEndT, LastEndT;
var vector LastEndL, LastEndV;

// knockback and server confirmations
var vector LastVel, LastDv, KnockMom;
var int KnockN; // the server's number of the push, as in NBPUSH
var float KnockBest;         // largest velocity jump along the push while waiting for it
var float KBShotT, LastKBT, KnockT, LastDvT, AckT;
var float GrenMinD, DetGD;  // grenade launcher: closest approach of the flying grenade, its distance at the detonation press
var string DetPh;
var int SelfTurn;          // aim=self: quarter turns of the aim side after a shot without knockback
var bool bKBWait, bKnockWait;
var NBSmooth KSmooth;
var int Acks, Knocks;

// lying-client state: temporarily spoofs local target position during the fire call so any netcode's
// unmodified client-side trace believes it hit (body, head, or through a wall) while the real aim ray misses/hits body/hits wall
var bool bLieActive;
var bool bLieSelf;
var Pawn LieT;
var vector LieOrigLoc, LieFakeLoc;
var bool LieOrigCol;
var rotator LieRot;
var int LieIdx;
// t24: one shuffled block contains every (gap, side) exactly once.
var int LieSeed, LieState, LieOrder[12], LieSlot, LieAck;
var int LieVerifiedHit, LieVerifiedHead;
var float LieGapVal;

// tap test (Aim=tap): the button is pressed and released on a random schedule around the weapon's refire time,
// like a player spamming the Lightning Gun. Every press and release is logged (NBTAP) and reported to the server
// (ServerTap), which flags every server shot fired while the button has been up (NBSTUCK, NBMut).
var bool bTapDown;
var bool bDirectSwitch;
var float TapNextT, TapUpT;
var int TapSeq, TapShots;
var float SwitchDelay;       // how long after a new pawn the client switches to the bench weapon
var float DeadSince, DeadClickT, DeadUpT;  // death test: the dead shooter respawns by clicking fire, like a player

replication
{
    reliable if (Role == ROLE_Authority)
        bHead, bMiss, bMissVert, MissMax, MoveSeed, bTargetRole, bMoveTest, WId, WClassName, WMode, WStyle, WHold, AimKind, Home, LieSeed, Probe, LaneYaw, ProbePeriod;
    unreliable if (Role == ROLE_Authority)
        CurMan;
    reliable if (Role == ROLE_Authority)
        ClientHitAck, ClientKnock, ClientBodyShot;
    reliable if (Role < ROLE_Authority)
        ServerManeuver, ServerTap;
}

// Pawn.IsHeadShot is not simulated, so it never runs on a client for other players' pawns. Same math here,
// using the bones of the animation the client is showing.
// the moving player tells the server which maneuver it starts (the watcher's snaps are counted per maneuver)
function ServerManeuver(byte Man)
{
    if (Mut != None)
        Mut.SetManeuver(Man, self);
}

// tap test: the shooter's button changed (server side)
function ServerTap(bool bDown, int Seq)
{
    if (Mut != None)
        Mut.SetTap(bDown, Seq);
}

simulated function bool Duel()
{
    return AimKind == AIM_DUEL || AimKind == AIM_DUELWALL;
}

// duel: both clients run this. Counting starts when both players move.
simulated function DuelTick(PlayerController PC, Pawn P, float DeltaTime)
{
    local xPawn X, T;

    if (Smooth == None)
    {
        Smooth = new class'NBSmooth';
        PeerSmooth = new class'NBSmooth';
        View = new class'NBAngle';
    }
    foreach DynamicActors(class'xPawn', X)
        if (X != P && !X.bDeleteMe && X.Health > 0)
            T = X;
    if (T != None)
    {
        T.LastRenderTime = Level.TimeSeconds;   // keep it animating under the null renderer
        PC.SetRotation(rotator(T.Location - (P.Location + P.EyePosition())));
    }
    if (T == None || T != DuelPeer || P != LastPawn || CurMan == 0 || Mover == None || Mover.Man < 0)
    {
        DuelPeer = T;
        LastPawn = P;
        Smooth.Reset();
        PeerSmooth.Reset();
        View.Reset();
        return;
    }
    Smooth.Update(P.Location, DeltaTime, Mover.Man);
    PeerSmooth.Update(T.Location, DeltaTime, CurMan - 1);
    View.Update(T.Location - P.Location, DeltaTime);
}

simulated function TapPress(PlayerController PC, WeaponFire FM, bool bDown)
{
    TapSeq++;
    bTapDown = bDown;
    SetFire(PC, WMode, bDown);
    ServerTap(bDown, TapSeq);
    Log("NBTAP t="$Level.TimeSeconds$" seq="$TapSeq$" down="$int(bDown)$" nft="$(FM.NextFireTime - Level.TimeSeconds));
}

// tap test schedule. Hold lengths: 45 % short taps (15-90 ms), 35 % normal clicks (90-300 ms), 20 % holds (0.4-3.5 s).
// The next press comes -0.3 s to +0.25 s around the moment the weapon is ready again (an early press is held until
// the weapon is ready, so the start goes out exactly at the refire time), sometimes a pause of up to 2 s.
simulated function FireTapTest(PlayerController PC, Weapon W, WeaponFire FM)
{
    local float Now, R;

    Now = Level.TimeSeconds;
    if (DetectShot(W, WMode))
    {
        TapShots++;
        Log("NBCTSHOT t="$Now$" n="$TapShots$" down="$int(bTapDown));
    }
    if (bTapDown)
    {
        if (Now >= TapUpT)
        {
            TapPress(PC, FM, false);
            R = FRand();
            if (R < 0.85)
                TapNextT = FMax(Now + 0.03, FM.NextFireTime - 0.3 + 0.55 * FRand());
            else
                TapNextT = Now + 0.3 + 1.7 * FRand();
        }
        return;
    }
    if (Now < TapNextT)
        return;
    R = FRand();
    if (AimKind == AIM_TAPHOLD || AimKind == AIM_DEATH)
    {
        if (R < 0.6)
            TapUpT = Now + 1.5 + 6.5 * FRand();
        else if (R < 0.85)
            TapUpT = Now + 0.09 + 0.21 * FRand();
        else
            TapUpT = Now + 0.015 + 0.075 * FRand();
    }
    else if (R < 0.45)
        TapUpT = Now + 0.015 + 0.075 * FRand();
    else if (R < 0.8)
        TapUpT = Now + 0.09 + 0.21 * FRand();
    else
        TapUpT = Now + 0.4 + 3.1 * FRand();
    TapPress(PC, FM, true);
}

// death test: 0.3-1.5 s after dying, click fire to respawn (held 50-500 ms, released after the respawn too)
simulated function DeadClick(PlayerController PC)
{
    local float Now;

    Now = Level.TimeSeconds;
    if (DeadSince == 0)
    {
        DeadSince = Now;
        DeadClickT = Now + 0.3 + 1.2 * FRand();
        DeadUpT = 0;
    }
    if (DeadUpT == 0 && Now >= DeadClickT && bTapDown && FRand() < 0.6)
    {
        // held from before the death and kept held: through the respawn, the switch to the bench weapon and a few
        // refires there (the button never goes up, so no NBTAP)
        PC.Fire(0);
        DeadUpT = Now + 1.5 + 3.5 * FRand();
        TapUpT = DeadUpT;
        Log("NBTAP t="$Now$" seq="$TapSeq$" down=1 dead=1 kept=1 upin="$int(1000 * (DeadUpT - Now))$" state="$PC.GetStateName());
    }
    else if (DeadUpT == 0 && Now >= DeadClickT)
    {
        if (bTapDown)   // still held from before the death: a click is a release and a new press
            SetFire(PC, WMode, false);
        TapSeq++;
        bTapDown = true;
        SetFire(PC, WMode, true);
        PC.Fire(0);
        ServerTap(true, TapSeq);
        DeadUpT = Now + 0.05 + 0.45 * FRand();
        TapUpT = DeadUpT;
        Log("NBTAP t="$Now$" seq="$TapSeq$" down=1 dead=1 state="$PC.GetStateName());
    }
    else if (DeadUpT > 0 && Now >= DeadClickT + 2.0)
    {
        DeadSince = 0;   // still dead: click again
    }
}

simulated function int Ms(float T)
{
    if (T <= 0)
        return -1;
    return int(1000 * (Level.TimeSeconds - T) / Level.TimeDilation);
}

// the server applied damage from the shooter to the target
simulated function ClientHitAck(float ST, int ODmg)
{
    Acks++;
    AckT = Level.TimeSeconds;
    Log("NBACK t="$Level.TimeSeconds$" st="$ST$" odmg="$ODmg$" n="$Acks$" shot_ms="$Ms(LastAnyShotT)$" pend_ms="$Ms(LastPEndT));
}

// human target: the server pushed this pawn (Mom = velocity change)
simulated function ClientKnock(vector Mom, int ServerN)
{
    local vector H;

    Knocks++;
    KnockN = ServerN;
    KnockT = Level.TimeSeconds;
    KnockMom = Mom;
    H = Mom * vect(1,1,0);
    // the push may already have arrived (client-side knockback), else wait for it
    if (LastDvT > 0 && Level.TimeSeconds - LastDvT < 0.5 * Level.TimeDilation && (LastDv dot Normal(H)) > 0.5 * VSize(H))
    {
        bKnockWait = false;
        Log("NBKNOCK t="$Level.TimeSeconds$" n="$Knocks$" sn="$KnockN$" mz="$int(VSize(Mom))$" ago_ms="$Ms(LastDvT));
    }
    else
    {
        bKnockWait = true;
        KnockBest = 0;
        Log("NBKNOCK t="$Level.TimeSeconds$" n="$Knocks$" sn="$KnockN$" mz="$int(VSize(Mom))$" ago_ms=-1");
    }
}

simulated function bool ClientHeadShot(Pawn P, vector Loc, vector Ray)
{
    local coords C;
    local vector HeadLoc, M, Diff;
    local float T, DotMM;

    if (P == None || P.HeadBone == '')
        return false;
    C = P.GetBoneCoords(P.HeadBone);
    HeadLoc = C.Origin + P.HeadHeight * P.HeadScale * C.XAxis;
    M = Ray * (2.0 * P.CollisionHeight + 2.0 * P.CollisionRadius);
    Diff = HeadLoc - Loc;
    T = M dot Diff;
    if (T > 0)
    {
        DotMM = M dot M;
        if (T < DotMM)
            Diff = Diff - (T / DotMM) * M;
        else
            Diff -= M;
    }
    return VSize(Diff) < P.HeadRadius * P.HeadScale;
}

simulated function bool IsBench(Weapon W)
{
    if (W == None)
        return false;
    if (WClass == None)
        return WClassName == "" && W.IsA('SniperRifle');
    return ClassIsChildOf(W.Class, WClass);
}

// the bench weapon is in the inventory and replicated far enough (owner and instigator known) to be brought up safely
simulated function Weapon BenchInv(Pawn P)
{
    local Inventory Inv;
    local int i;

    for (Inv = P.Inventory; Inv != None && i < 100; Inv = Inv.Inventory)
    {
        i++;
        if (Weapon(Inv) != None && IsBench(Weapon(Inv)))
        {
            if (Inv.Instigator != None && Inv.Owner == P)
                return Weapon(Inv);
            return None;
        }
    }
    return None;
}

simulated function SelectBench(PlayerController PC, Pawn P, Weapon Found)
{
    if (WId == "" || WId == "lg")
        PC.ConsoleCommand("SwitchWeapon 9");
    else if (P.Weapon == None)
        PC.ConsoleCommand("SwitchWeapon "$Found.InventoryGroup);
    else
    {
        PC.GetWeapon(Found.Class);
        // t37: NetcodePlus on WSUTComp: GetWeapon returns without a pending weapon for the stock ShieldGun (the shooter
        // kept its Assault Rifle for the whole run, no shot). Then do what the stock GetWeapon does, on the weapon found.
        if (P.Weapon != Found && P.PendingWeapon == None && Found.HasAmmo())
        {
            P.PendingWeapon = Found;
            P.Weapon.PutDown();
            if (!bDirectSwitch)
                Log("NBCCFG weapon selected directly (GetWeapon left no pending weapon) t="$Level.TimeSeconds);
            bDirectSwitch = true;
        }
    }
}

simulated function string Eval2(bool B, string A, string C)
{
    if (B)
        return A;
    return C;
}

simulated function int AmmoNow(Weapon W)
{
    if (W == None)
        return -1;
    return W.AmmoAmount(0);
}

simulated function SetFire(PlayerController PC, int M, bool B)
{
    if (M == 0)
    {
        if (B) PC.bFire = 1; else PC.bFire = 0;
    }
    else
    {
        if (B) PC.bAltFire = 1; else PC.bAltFire = 0;
    }
}

// the other mode's refire counts too where the modes exclude each other (shock beam and core)
simulated function bool Rested(WeaponFire FM)
{
    // Pressing the moment the weapon is ready makes the client's fire interval a few ms shorter than the server's, which
    // fires on its next tick. Without a pause the shots queue up: after 4 minutes the server fired up to 1 s late.
    return FM.NextFireTime + REST * Level.TimeDilation <= Level.TimeSeconds;
}

simulated function bool ModeReady(Weapon W, int M)
{
    local WeaponFire O;

    if (W.GetFireMode(M) == None || !Rested(W.GetFireMode(M)) || !W.ReadyToFire(M))
        return false;
    O = W.GetFireMode(1 - M);
    return O == None || !O.bModeExclusive || Rested(O);
}

// a short press of fire mode M, released when the weapon fired (the timer jumped) or after a quarter second
simulated function PressTap(PlayerController PC, Weapon W, int M)
{
    SetFire(PC, M, true);
    TapT = Level.TimeSeconds;
    TapMode = M;
    TapNFT = W.GetFireMode(M).NextFireTime;
}

simulated function UpdateTap(PlayerController PC, Weapon W)
{
    local WeaponFire FM;

    if (TapT <= 0)
        return;
    FM = W.GetFireMode(TapMode);
    if (FM == None || (FM.NextFireTime != TapNFT && FM.NextFireTime - Level.TimeSeconds > 0.25 * FM.FireRate)
        || Level.TimeSeconds - TapT > 0.25 * Level.TimeDilation + FM.PreFireTime)
    {
        SetFire(PC, TapMode, false);
        TapT = 0;
    }
}

// the weapon fired mode M on this client: its next fire time jumped ahead (same rule as NBMut.CountShots)
simulated function bool DetectShot(Weapon W, int M)
{
    local WeaponFire FM;
    local float NFT, Now;

    FM = W.GetFireMode(M);
    if (FM == None || FM.NextFireTime == ModeNFT[M])
        return false;
    NFT = FM.NextFireTime;
    ModeNFT[M] = NFT;
    Now = Level.TimeSeconds;
    if (Now - ModeShotT[M] <= FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate))
        return false;
    if (NFT - Now <= 0.25 * FM.FireRate || (FM.PreFireTime > 0 && Abs(NFT - Now - FM.PreFireTime) < 0.005))
        return false;
    if (AlignedNFT(W, M, NFT))
        return false;
    ModeShotT[M] = Now;
    ModeShots[M]++;
    LastAnyShotT = Now;
    if (IsProj(FM))
    {
        ProjShots++;
        LastProjShotT = Now;
    }
    return true;
}

// same rule as NBMut.AlignedNFT: an exclusive-mode press, not a shot
simulated function bool AlignedNFT(Weapon W, int M, float NFT)
{
    local WeaponFire O;

    O = W.GetFireMode(1 - M);
    return O != None && O.bModeExclusive && Abs(O.NextFireTime - NFT) < 0.0001;
}

simulated function bool IsProj(WeaponFire FM)
{
    return ProjectileFire(FM) != None;
}

simulated function class<Projectile> ProjClass(WeaponFire FM)
{
    if (ProjectileFire(FM) == None)
        return None;
    if (ProjectileFire(FM).ProjectileClass == None && FM.IsA('TransFire'))
        return class'TransBeacon';
    return ProjectileFire(FM).ProjectileClass;
}

simulated function bool SameProj(class<Projectile> A, class<Projectile> B)
{
    return A != None && B != None && (A == B || ClassIsChildOf(A, B) || ClassIsChildOf(B, A));
}

simulated function float ProjSpeed(class<Projectile> C)
{
    if (C == None)
        return 1000;
    if (C == SpeedCls && LearnN > 0)
        return LearnS;
    if (C.default.MaxSpeed > 1.5 * C.default.Speed && C.default.Physics != PHYS_Falling)
        return 0.35 * (C.default.Speed + C.default.MaxSpeed);
    return FMax(100, C.default.Speed);
}

// time of flight over D. The AVRiL's acceleration grows with time, so it is slower over a short way than the average of its
// last flights, which end far behind the target: distance = Speed * t + LearnA * t^3, with LearnA from the last flight.
simulated function float FlightTime(class<Projectile> C, float D)
{
    local float Lo, Hi, Mid;
    local int i;

    if (LearnA <= 0 || C != SpeedCls || C.default.MaxSpeed <= 1.5 * C.default.Speed)
        return D / ProjSpeed(C);
    Hi = D / C.default.Speed;
    for (i = 0; i < 16; i++)
    {
        Mid = 0.5 * (Lo + Hi);
        if (C.default.Speed * Mid + LearnA * Mid * Mid * Mid < D)
            Lo = Mid;
        else
            Hi = Mid;
    }
    return Hi;
}

simulated function Learn(float S)
{
    if (S < 50)
        return;
    if (LearnN == 0)
        LearnS = S;
    else
        LearnS = 0.7 * LearnS + 0.3 * S;
    LearnN++;
}

simulated function float ZAt(float Th, float D, float S, float TossZ, float G)
{
    local float Tf;

    Tf = D / FMax(1.0, S * Cos(Th));
    return (S * Sin(Th) + TossZ) * Tf + 0.5 * G * Tf * Tf;
}

// the low ballistic arc from Eye through Dest (pitch by bisection), and its time of flight
simulated function rotator BallisticRot(vector Eye, vector Dest, float S, float TossZ, float G, out float Tf)
{
    local vector D2;
    local float D, H, Lo, Hi, Mid;
    local int i;
    local rotator R;

    D2 = (Dest - Eye) * vect(1,1,0);
    D = VSize(D2);
    H = Dest.Z - Eye.Z;
    R = rotator(D2);
    Lo = -1.3;
    Hi = 0.78;
    if (ZAt(Hi, D, S, TossZ, G) >= H)
        for (i = 0; i < 20; i++)
        {
            Mid = 0.5 * (Lo + Hi);
            if (ZAt(Mid, D, S, TossZ, G) < H)
                Lo = Mid;
            else
                Hi = Mid;
        }
    R.Pitch = int(Hi * 32768.0 / Pi);
    R.Roll = 0;
    Tf = D / FMax(1.0, S * Cos(Hi));
    return R;
}

// where the shooter aims before leading the target
simulated function bool IsLie()
{
    return AimKind == AIM_LIE_BODY || AimKind == AIM_LIE_HEAD || AimKind == AIM_LIE_WALL || AimKind == AIM_LIE_HIGH || AimKind == AIM_LIE_EYE;
}

simulated function string LieKindStr()
{
    if (AimKind == AIM_LIE_BODY) return "body";
    if (AimKind == AIM_LIE_HEAD) return "head";
    if (AimKind == AIM_LIE_WALL) return "wall";
    if (AimKind == AIM_LIE_HIGH) return "high";
    if (AimKind == AIM_LIE_EYE) return "eye";
    return "";
}

// CountShots acknowledges misses too. Keep this independent of damage callbacks.
simulated function ClientBodyShot(int N)
{
    LieAck = N;
}

simulated function PrepareBodyTrial()
{
    local int I, J, Temp;

    if (LieSlot == LieIdx + 1)
        return;
    if (LieIdx == 0)
        LieState = (LieSeed & 65535);
    if (int(LieIdx % 12) == 0)
    {
        for (I = 0; I < 12; I++)
            LieOrder[I] = I;
        for (I = 11; I > 0; I--)
        {
            LieState = (25173 * LieState + 13849) & 65535;
            J = (LieState * (I + 1)) / 65536;
            Temp = LieOrder[I];
            LieOrder[I] = LieOrder[J];
            LieOrder[J] = Temp;
        }
    }
    LieSlot = LieIdx + 1;
    MissSide = 1;
    if (LieOrder[int(LieIdx % 12)] >= 6)
        MissSide = -1;
}

simulated function float CurLieGap()
{
    local int k;

    if (AimKind == AIM_LIE_BODY || AimKind == AIM_LIE_HIGH)
    {
        k = int(LieIdx % 6);
        if (AimKind == AIM_LIE_BODY)
            k = int(LieOrder[int(LieIdx % 12)] % 6);
        switch (k)
        {
            case 0: return 5.0;
            case 1: return 8.0;
            case 2: return 13.0;
            case 3: return 25.0;
            case 4: return 50.0;
            default: return 100.0;
        }
    }
    if (AimKind == AIM_LIE_HEAD)
    {
        k = LieIdx - (LieIdx / 5) * 5;
        switch (k)
        {
            case 0: return 12.0;
            case 1: return 18.0;
            case 2: return 24.0;
            case 3: return 32.0;
            default: return 42.0;
        }
    }
    if (AimKind == AIM_LIE_EYE)
    {
        k = LieIdx - (LieIdx / 5) * 5;
        switch (k)
        {
            case 0: return 10.0;
            case 1: return 18.0;
            case 2: return 28.0;
            case 3: return 38.0;
            default: return 60.0;
        }
    }
    return 0.0;
}

simulated function StartLie(Pawn TargetP, bool bSelfSpoof, xPawn T, vector FakeLoc, vector CheckEye, rotator R)
{
    local vector LHL, LHN;
    local Actor LA;

    LieT = TargetP;
    bLieSelf = bSelfSpoof;
    LieOrigLoc = TargetP.Location;
    LieOrigCol = TargetP.bCollideWorld;
    LieFakeLoc = FakeLoc;
    LieRot = R;
    bLieActive = true;
    TargetP.bCollideWorld = false;
    TargetP.SetLocation(FakeLoc);
    LA = Trace(LHL, LHN, CheckEye + 20000 * vector(R), CheckEye, true);
    LieVerifiedHit = int(LA == T);
    LieVerifiedHead = int(LA == T && ClientHeadShot(T, LHL, vector(R)));
}

simulated function EndLie()
{
    if (bLieActive && LieT != None && !LieT.bDeleteMe)
    {
        LieT.SetLocation(LieOrigLoc);
        LieT.bCollideWorld = LieOrigCol;
    }
    bLieActive = false;
    bLieSelf = false;
    LieT = None;
}

simulated function vector AimPoint(Pawn P, xPawn T, vector Eye, Weapon W)
{
    local coords C;
    local vector X, Side, HL, HN, HeadPos;
    local float MinZ, MaxZ;
    local int i;

    if (bHead)
    {
        C = T.GetBoneCoords(T.HeadBone);
        return C.Origin + T.HeadHeight * T.HeadScale * C.XAxis;
    }
    if (bMiss)
    {
        if (MissSide == 0)
        {
            MissSide = 1;
            MissGap = MissMin + FRand() * (MissMax - MissMin);
        }
        // always above the head: a point below the feet is inside the lift or the floor, Clear() would never pass
        if (bMissVert)
            return T.Location + (T.CollisionHeight + MissGap) * vect(0, 0, 1);
        return T.Location + MissSide * (T.CollisionRadius + MissGap) * Normal((T.Location - Eye) cross vect(0, 0, 1));
    }
    if (AimKind == AIM_LIE_BODY)
    {
        PrepareBodyTrial();
        LieGapVal = CurLieGap();
        return T.Location + MissSide * (T.CollisionRadius + LieGapVal) * Normal((T.Location - Eye) cross vect(0, 0, 1));
    }
    if (AimKind == AIM_LIE_HEAD)
    {
        // aim honestly at the body, LieGapVal uu below the real head bone (clamped inside the cylinder)
        LieGapVal = CurLieGap();
        C = T.GetBoneCoords(T.HeadBone);
        HeadPos = C.Origin + T.HeadHeight * T.HeadScale * C.XAxis;
        X = HeadPos - vect(0, 0, 1) * LieGapVal;
        MinZ = T.Location.Z - T.CollisionHeight + 8.0;
        MaxZ = T.Location.Z + T.CollisionHeight - 8.0;
        X.Z = FClamp(X.Z, MinZ, MaxZ);
        return X;
    }
    if (AimKind == AIM_LIE_WALL)
    {
        return T.Location;
    }
    if (AimKind == AIM_LIE_HIGH)
    {
        // aim vertically above the target's collision cylinder (outside the horizontal strafe trail)
        LieGapVal = CurLieGap();
        return T.Location + vect(0, 0, 1) * (T.CollisionHeight + LieGapVal);
    }
    if (AimKind == AIM_LIE_EYE)
    {
        // aim near the -Side edge of T; FireLie shifts the shooter's local eye toward +Side by LieGapVal uu
        if (MissSide == 0)
            MissSide = 1;
        LieGapVal = CurLieGap();
        Side = Normal((T.Location - Eye) cross vect(0, 0, 1));
        return T.Location - MissSide * (T.CollisionRadius - 4.0) * Side;
    }
    if (AimKind == AIM_FEET)
    {
        // the floor in front of the target: splash damage only
        X = T.Location - vect(0,0,1) * T.CollisionHeight + Normal((Eye - T.Location) * vect(1,1,0)) * (T.CollisionRadius + 15);
        if (Trace(HL, HN, X - vect(0,0,200), X + vect(0,0,20), false) != None)
            return HL;
        return X;
    }
    if (AimKind == AIM_SELF)
    {
        // the floor next to the shooter, on the side away from its spot, so the push takes it back
        if (W != None && W.IsA('ShieldGun'))
            return P.Location - vect(0,0,200);
        Side = (P.Location - Home) * vect(1,1,0);
        if (VSize(Side) < 40)
            Side = (P.Location - T.Location) * vect(1,1,0);
        Side = Normal(Side);
        // floor at foot level in sight: past a ledge or behind a step the splash wouldn't reach the shooter
        for (i = 0; i < 4; i++)
        {
            if (((SelfTurn + i) & 1) == 1)
                X = vect(-1,0,0) * Side.Y + vect(0,1,0) * Side.X;
            else
                X = Side;
            if (((SelfTurn + i) & 2) == 2)
                X = -X;
            X = P.Location + X * 100;
            if (Trace(HL, HN, X - vect(0,0,300), X, false) != None && HL.Z > P.Location.Z - P.CollisionHeight - 30
                && FastTrace(HL + vect(0,0,10), P.Location))
                return HL;
        }
        return P.Location - vect(0,0,1) * P.CollisionHeight + Side * 60;
    }
    return T.Location;
}

// the gravity falling projectiles really get, see TrackProj; half the zone's until the first shot has been measured
simulated function float FallG(Pawn P)
{
    if (LearnG < 0)
        return LearnG;
    return 0.5 * P.PhysicsVolume.Gravity.Z;
}

// projectiles lead the target (its ground velocity times the time of flight), falling ones on a ballistic arc
simulated function rotator AimRot(WeaponFire FM, Pawn P, xPawn T, vector Eye, vector AimAt)
{
    local class<Projectile> C;
    local float S, Tf, G;
    local vector Lead, HV;
    local int i;
    local bool bFall;
    local rotator R;

    C = ProjClass(FM);
    if (C == None || bMiss || AimKind == AIM_SELF)
        return rotator(AimAt - Eye);
    S = ProjSpeed(C);
    bFall = C.default.Physics == PHYS_Falling;
    G = FallG(P);
    HV = T.Velocity * vect(1,1,0);
    Lead = AimAt;
    for (i = 0; i < 3; i++)
    {
        if (bFall)
            R = BallisticRot(Eye, Lead, S, C.default.TossZ, G, Tf);
        else
            Tf = FlightTime(C, VSize(Lead - Eye));
        Lead = AimAt + HV * Tf;
    }
    if (bFall)
        return BallisticRot(Eye, Lead, S, C.default.TossZ, G, Tf);
    return rotator(Lead - Eye);
}

// share of the weapon's spread cone (48 rays, the engine's spread rule) that hits the target
simulated function float SpreadP(vector Eye, rotator R, float Spread, float Range, Pawn T)
{
    local int i, n;
    local vector X, Dir, HL, HN;

    X = vector(R);
    if (Spread <= 0)
    {
        if (Trace(HL, HN, Eye + Range * X, Eye, true) == T)
            return 1;
        return 0;
    }
    for (i = 0; i < 48; i++)
    {
        Dir = Normal(X + VRand() * FRand() * Spread);
        if (Trace(HL, HN, Eye + Range * Dir, Eye, true) == T)
            n++;
    }
    return n / 48.0;
}

// hit chance of an instant shot as this client sees it, and the damage the shooter expects from it
simulated function float ShotP(WeaponFire FM, Pawn P, Pawn T, vector Eye, rotator R, out float EDmg)
{
    local float Pr, Held;
    local vector HL, HN;

    EDmg = 0;
    if (InstantFire(FM) != None)
    {
        Pr = SpreadP(Eye, R, FM.Spread, InstantFire(FM).TraceRange, T);
        EDmg = Pr * 0.5 * (InstantFire(FM).DamageMin + InstantFire(FM).DamageMax);
        return Pr;
    }
    if (LinkFire(FM) != None)
    {
        Pr = SpreadP(Eye, R, 0, LinkFire(FM).TraceRange, T);
        EDmg = Pr * LinkFire(FM).Damage;
        return Pr;
    }
    if (ShieldFire(FM) != None)
    {
        if (Trace(HL, HN, P.Location + ShieldFire(FM).ShieldRange * vector(R), P.Location, true) == T)
            Pr = 1;
        Held = FMin(1.0, LastHeld / FMax(0.01, ShieldFire(FM).FullyChargedTime));
        EDmg = Pr * (ShieldFire(FM).MinDamage + (ShieldFire(FM).MaxDamage - ShieldFire(FM).MinDamage) * Held);
        return Pr;
    }
    return -1;
}

// block test: angle between the target's view and the direction to the shooter, as this client shows it
simulated function int ClientBlockAngle(Pawn T, vector Eye)
{
    local vector F, D;

    if (AimKind != AIM_BLOCK || T == None)
        return -1;
    F = vector(T.Rotation) * vect(1,1,0);
    D = (Eye - T.Location) * vect(1,1,0);
    return int(Acos(FClamp(Normal(F) dot Normal(D), -1.0, 1.0)) * 180.0 / Pi);
}

simulated function LogShot(int Mode, Pawn P, xPawn T, vector Eye, rotator R, WeaponFire FM, string Extra)
{
    local float Pr, EDmg;

    if (AimKind == AIM_LIE_BODY)
        Extra = Extra$" side="$MissSide$" yaw="$R.Yaw$" ack="$LieAck;
    Pr = ShotP(FM, P, T, Eye, R, EDmg);
    if (AimKind == AIM_BLOCK)
        Extra = Extra$" bang="$ClientBlockAngle(T, Eye);
    if (Mover(T.Base) != None || bMissVert)
        Extra = Extra$" tz="$int(T.Velocity.Z)$" lift="$int(Mover(T.Base) != None);
    Log("NBSHOT t="$Level.TimeSeconds$" n="$Shots$" body="$int(bOnBody)$" head="$int(bOnHead)$" aimhead="$int(bHead)
        $" dist="$int(AimDist)$" tv="$int(VSize(T.Velocity))$" ph="$GetEnum(enum'EPhysics', T.Physics)
        $" miss="$int(bMiss)$" gap="$int(ShotGap)$" mode="$Mode$" w="$WId$" p="$Pr$" edmg="$int(EDmg)$" proj="$int(IsProj(FM))
        $" sv="$int(VSize(P.Velocity * vect(1,1,0)))$Extra);
    if (AimKind == AIM_SELF && (IsProj(FM) || ShieldFire(FM) != None))
    {
        KBShotT = Level.TimeSeconds;
        bKBWait = true;
        // a client-side knock (F51 shield) lands in the release frame, before the shot is counted here
        if (ShieldFire(FM) != None && ReleaseT > 0 && LastDvT >= ReleaseT && LastDvT > LastKBT)
        {
            bKBWait = false;
            LastKBT = LastDvT;
            Log("NBKB t="$Level.TimeSeconds$" shot_ms=0 end_ms="$Ms(LastPEndT)$" dv="$int(VSize(LastDv))$" pre=1");
        }
    }
}

// own-knockback test: fire only standing still on the floor, one knockback at a time
simulated function bool SelfReady(Pawn P)
{
    // ReleaseT: the released shot may be counted a frame later; pressing again before would fire in the air
    return P.Physics == PHYS_Walking && VSize(P.Velocity) < 40 && Level.TimeSeconds - LastKBT > 1.0 * Level.TimeDilation && !bKBWait
        && Level.TimeSeconds - ReleaseT > 0.5 * Level.TimeDilation;
}

// the target and the aim point are in sight
simulated function bool Clear(Pawn P, xPawn T, vector Eye, vector AimAt)
{
    if (AimKind == AIM_SELF)
        return SelfReady(P);
    return FastTrace(T.Location, Eye) && FastTrace(AimAt + vect(0,0,10), Eye);
}

// own pawn's velocity jumps: knockback from own shots (aim=self) and pushes from the shooter (human target, aim=knock)
simulated function TrackKnock(Pawn P, xPawn T, float DeltaTime)
{
    local vector Dv, H;
    local int Man;

    if (AimKind != AIM_SELF && AimKind != AIM_KNOCK)
        return;
    Dv = P.Velocity - LastVel;
    LastVel = P.Velocity;
    if (bKnockWait)
        KnockBest = FMax(KnockBest, Dv dot Normal(KnockMom * vect(1,1,0)));
    if (VSize(Dv) > KBDV)
    {
        LastDvT = Level.TimeSeconds;
        LastDv = Dv;
        if (bKBWait)
        {
            bKBWait = false;
            LastKBT = Level.TimeSeconds;
            Log("NBKB t="$Level.TimeSeconds$" shot_ms="$Ms(KBShotT)$" end_ms="$Ms(LastPEndT)$" dv="$int(VSize(Dv)));
        }
        H = KnockMom * vect(1,1,0);
        if (bKnockWait && (Dv dot Normal(H)) > 0.5 * VSize(H))
        {
            bKnockWait = false;
            Log("NBKBT t="$Level.TimeSeconds$" sn="$KnockN$" ms="$Ms(KnockT)$" dv="$int(VSize(Dv)));
        }
    }
    if (bKBWait && Level.TimeSeconds - KBShotT > 3.0 * Level.TimeDilation)
    {
        bKBWait = false;
        LastKBT = Level.TimeSeconds;
        Log("NBKB t="$Level.TimeSeconds$" shot_ms=-1 end_ms="$Ms(LastPEndT)$" dv=0");
        SelfTurn++;
    }
    if (bKnockWait && Level.TimeSeconds - KnockT > 1.0 * Level.TimeDilation)
    {
        bKnockWait = false;
        Log("NBKBT t="$Level.TimeSeconds$" sn="$KnockN$" ms=-1 dv=0 best="$int(KnockBest)$" need="$int(0.5 * VSize(KnockMom * vect(1,1,0)))$" before="$int(LastDv dot Normal(KnockMom * vect(1,1,0)))$" before_ms="$int(1000 * (KnockT - LastDvT)));
    }
    if (KSmooth == None)
        KSmooth = new class'NBSmooth';
    // snaps of the own pawn after a knockback, or of the target after a confirmed hit (knock test, shooter's view)
    if (bTargetRole || AimKind == AIM_SELF)
    {
        if ((bTargetRole && KnockT > 0 && Level.TimeSeconds - KnockT < 1.5 * Level.TimeDilation)
            || (!bTargetRole && LastKBT > 0 && Level.TimeSeconds - LastKBT < 1.5 * Level.TimeDilation))
            Man = 1;
        KSmooth.Update(P.Location, DeltaTime, Man);
    }
    else if (T != None)
    {
        if (AckT > 0 && Level.TimeSeconds - AckT < 1.5 * Level.TimeDilation)
            Man = 1;
        KSmooth.Update(T.Location, DeltaTime, Man);
    }
}

// the bench mode fired this frame but Tick has not counted the shot yet (a projectile spawned on this client with it)
simulated function bool ShotPending(Pawn P)
{
    local WeaponFire FM;
    local float Known;

    if (P == None || !IsBench(P.Weapon))
        return false;
    FM = P.Weapon.GetFireMode(WMode);
    if (FM == None || !IsProj(FM))
        return false;
    // F51 moves NextFireTime once more after the shot was counted: that is not the next shot yet
    if (LastProjShotT > 0 && Level.TimeSeconds - LastProjShotT <= 0.5 * FM.FireRate)
        return false;
    Known = ModeNFT[WMode];
    if (WStyle == ST_TAP)
        Known = LastNFT;
    return FM.NextFireTime != Known && FM.NextFireTime - Level.TimeSeconds > 0.25 * FM.FireRate;
}

// a copy this client spawned itself (NewNet) can show up a frame before the shot is counted;
// with no counted shot in the last half refire it belongs to the coming one
simulated function bool ShotDue(Pawn P, Projectile Pr)
{
    local WeaponFire FM;

    if (Level.NetMode != NM_Client || Pr.Role != ROLE_Authority || P == None || !IsBench(P.Weapon))
        return false;
    FM = P.Weapon.GetFireMode(WMode);
    if (FM == None || !IsProj(FM))
        return false;
    return LastProjShotT == 0 || Level.TimeSeconds - LastProjShotT > 0.5 * FM.FireRate;
}

// own projectiles: when they appear, corrections of their flight, where they end
simulated function TrackProj(Pawn P, xPawn T, float DeltaTime, class<Projectile> BenchCls)
{
    local Projectile Pr;
    local int i, n, Ho, Pend, Pn;
    local bool bKnown;
    local vector Pred, Ex, V;
    local float Dev, Jump;

    if (BenchCls != SpeedCls)
    {
        SpeedCls = BenchCls;
        LearnN = 0;
        LearnA = 0;
        LearnG = 0;
    }
    for (i = CP.Length - 1; i >= 0; i--)
    {
        Pr = CP[i].P;
        if (Pr == None || Pr.bDeleteMe || Pr.bHidden)
        {
            EndCProj(i, T, DeltaTime, Pr != None && !Pr.bDeleteMe && Pr.bHidden);
            continue;
        }
        Pred = CP[i].L + CP[i].V * DeltaTime;
        if (Pr.Physics == PHYS_Falling)
            Pred.Z += 0.5 * Pr.PhysicsVolume.Gravity.Z * DeltaTime * DeltaTime;
        Dev = VSize(Pr.Location - Pred);
        if (Dev > FMax(40, 1.5 * VSize(CP[i].V) * DeltaTime))
        {
            CP[i].Corr++;
            CP[i].CorrMax = FMax(CP[i].CorrMax, Dev);
        }
        CP[i].L = Pr.Location;
        CP[i].V = Pr.Velocity;
        // the engine pulls projectiles down with less than the zone's gravity: measure it on the first stretch of the flight
        Dev = Level.TimeSeconds - CP[i].T0;
        if (CP[i].bArc && Dev > 0.25)
        {
            CP[i].bArc = false;
            if (Pr.Physics == PHYS_Falling && Pr.Velocity.Z < CP[i].VZ0)
                LearnG = FClamp(2 * (Pr.Location.Z - CP[i].L0.Z - CP[i].VZ0 * Dev) / (Dev * Dev), 1.2 * Pr.PhysicsVolume.Gravity.Z, -100);
        }
    }
    if (P == None)
        return;
    Pend = int(ShotPending(P));
    foreach DynamicActors(class'Projectile', Pr)
    {
        if (Pr.Instigator != P || Pr.bDeleteMe || Pr.bHidden)
            continue;
        // the chunks of an exploding flak shell are not shots of their own
        if (Pr.IsA('FlakChunk') && (BenchCls == None || !ClassIsChildOf(BenchCls, class'FlakChunk')))
            continue;
        bKnown = false;
        for (i = 0; i < CP.Length && !bKnown; i++)
            bKnown = CP[i].P == Pr;
        if (bKnown || CP.Length >= MAXPROJ)
            continue;
        Pn = Pend;
        if (Pn == 0 && ShotDue(P, Pr))
            Pn = 1;
        n = CP.Length;
        CP.Length = n + 1;
        CP[n].P = Pr;
        CP[n].Cls = Pr.Class;
        CP[n].Id = ++ProjIds;
        CP[n].Shot = ProjShots + Pn;
        CP[n].T0 = Level.TimeSeconds;
        CP[n].L = Pr.Location;
        CP[n].L0 = Pr.Location;
        CP[n].V = Pr.Velocity;
        CP[n].Dmg = Pr.Damage;
        CP[n].Rad = Pr.DamageRadius;
        CP[n].bFall = Pr.Physics == PHYS_Falling;
        if (Pr.IsA('FlakChunk'))
            CP[n].Rad = 0;
        // at the muzzle only: the blobs a charged bio shot breaks into are slow and would spoil the learned speed
        if (CP[n].bFall && SameProj(Pr.Class, SpeedCls) && VSize(Pr.Location - (P.Location + P.EyePosition())) < 200)
        {
            Learn(VSize(Pr.Velocity - vect(0,0,1) * Pr.TossZ));
            CP[n].bArc = true;
            CP[n].VZ0 = Pr.Velocity.Z;
        }
        // a netcode replacing its own copy by the server's (or the other way round) ends one track and starts another here
        Ho = 0;
        Jump = 0;
        if (LastEndT > 0 && Level.TimeSeconds - LastEndT < 0.2 * Level.TimeDilation)
        {
            Ex = LastEndL + LastEndV * (Level.TimeSeconds - LastEndT);
            if (VSize(Pr.Location - Ex) < 250)
            {
                Ho = 1;
                Jump = VSize(Pr.Location - Ex);
                LastPEndT = PrevPEndT;
            }
        }
        V = Normal(Pr.Velocity);
        Log("NBPROJ t="$Level.TimeSeconds$" id="$CP[n].Id$" cls="$Pr.Class.Name$" shot="$CP[n].Shot$" ms="$Eval2(Pn > 0, "0", string(Ms(LastProjShotT)))
            $" d0="$int(VSize(Pr.Location - (P.Location + P.EyePosition())))$" v="$int(VSize(Pr.Velocity))$" ho="$Ho$" jump="$int(Jump)
            $" dx="$int(1000 * V.X)$" dy="$int(1000 * V.Y)$" dz="$int(1000 * V.Z));
    }
}

simulated function EndCProj(int i, xPawn T, float DeltaTime, bool bHid)
{
    local vector E, HL, HN;
    local float Age, Dist, SDmg, TD;
    local bool bDirect;

    E = CP[i].L;
    if (!bHid && Trace(HL, HN, E + CP[i].V * DeltaTime * 1.5, E, true) != None)
        E = HL;
    Age = Level.TimeSeconds - CP[i].T0;
    TD = -1;
    if (T != None)
    {
        Dist = VSize(E - T.Location);
        TD = Dist;
        bDirect = VSize((E - T.Location) * vect(1,1,0)) < T.CollisionRadius + 12 && Abs(E.Z - T.Location.Z) < T.CollisionHeight + 12;
        if (bDirect)
            SDmg = CP[i].Dmg;
        else if (CP[i].Rad > 0 && Dist < CP[i].Rad + T.CollisionRadius && FastTrace(T.Location, E))
            SDmg = CP[i].Dmg * (1 - FMax(0, (Dist - T.CollisionRadius) / CP[i].Rad));
    }
    // straight flyers: average speed over the whole path (accelerating rockets included)
    if (!CP[i].bFall && Age > 0.15 && SameProj(CP[i].Cls, SpeedCls))
    {
        Learn(VSize(E - CP[i].L0) / Age);
        LearnA = (VSize(E - CP[i].L0) - SpeedCls.default.Speed * Age) / (Age * Age * Age);
    }
    Log("NBPEND t="$Level.TimeSeconds$" id="$CP[i].Id$" age="$Age$" x="$int(E.X)$" y="$int(E.Y)$" z="$int(E.Z)
        $" direct="$int(bDirect)$" sdmg="$int(SDmg)$" td="$int(TD)$" corr="$CP[i].Corr$" corrmax="$int(CP[i].CorrMax)$" hid="$int(bHid)
        $" shot="$CP[i].Shot);
    LastEndT = Level.TimeSeconds;
    LastEndL = E;
    LastEndV = CP[i].V;
    // hidden ends included: F51 hides its own copy where it explodes; a handoff puts the time back
    PrevPEndT = LastPEndT;
    LastPEndT = Level.TimeSeconds;
    CP.Remove(i, 1);
}

simulated function Projectile NewestOwn(name Cls, float Since)
{
    local int i;
    local Projectile Best;
    local float BestT;

    for (i = 0; i < CP.Length; i++)
        if (CP[i].P != None && CP[i].P.IsA(Cls) && CP[i].T0 >= Since && CP[i].T0 >= BestT)
        {
            Best = CP[i].P;
            BestT = CP[i].T0;
        }
    return Best;
}

simulated function LogStats(PlayerController PC)
{
    local xPawn X, T;
    local Weapon W;
    local vector Eye, AimAt, HL, HN;
    local Actor A;
    local coords C;
    local name Seq;
    local float Frame, Rate;

    foreach DynamicActors(class'xPawn', X)
        if (X != PC.Pawn)
            T = X;
    if (T != None)
        T.GetAnimParams(0, Seq, Frame, Rate);
    W = None;
    if (PC.Pawn != None)
        W = PC.Pawn.Weapon;
    if (W != None)
        W.SuperMaxOutAmmo();
    Log("NBCSTAT t="$Level.TimeSeconds$" fps="$(Frames * Level.TimeDilation / (Level.TimeSeconds - StatStart))
        $" ping="$(4 * PC.PlayerReplicationInfo.Ping)$" shots="$Shots$" anim="$Seq$" frame="$Frame
        $" weapon="$W$" ammo="$AmmoNow(W)$" ready="$int(W != None && W.ReadyToFire(0))$" onbody="$int(bOnBody)$" hold="$int(FireHold > 0)$" sv="$int(VSize(PC.Pawn.Velocity * vect(1,1,0))));
    if (bHead && T != None)
    {
        C = T.GetBoneCoords(T.HeadBone);
        Eye = PC.Pawn.Location + PC.Pawn.EyePosition();
        AimAt = C.Origin + T.HeadHeight * T.HeadScale * C.XAxis;
        A = Trace(HL, HN, Eye + 20000 * Normal(AimAt - Eye), Eye, true);
        Log("NBHEADDBG bone="$T.HeadBone$" org="$(C.Origin - T.Location)$" x="$C.XAxis$" aim="$(AimAt - T.Location)
            $" hit="$A$" hl="$(HL - T.Location)$" hh="$T.HeadHeight$" hr="$T.HeadRadius$" hs="$T.HeadScale
            $" isHead="$int(A == T && ClientHeadShot(T, HL, Normal(AimAt - Eye)))$" ch="$T.CollisionHeight$" cr="$T.CollisionRadius);
    }
    if (Duel() && Smooth != None)
    {
        Log("NBSMOOTH t="$Level.TimeSeconds$" role=self "$Smooth.Summary());
        Log("NBSMOOTH t="$Level.TimeSeconds$" role=obs "$PeerSmooth.Summary());
        Log("NBANGLE t="$Level.TimeSeconds$" "$View.Summary());
    }
    else if (bMoveTest && Smooth != None)
        Log("NBSMOOTH t="$Level.TimeSeconds$" role="$Eval2(bTargetRole, "self", "obs")$" "$Smooth.Summary());
    if (bMoveTest && (bTargetRole || Duel()) && Mover != None)
        Log("NBMAN t="$Level.TimeSeconds$" "$Mover.ManSummary());
    if (KSmooth != None)
        Log("NBKSMOOTH t="$Level.TimeSeconds$" role="$Eval2(bTargetRole || AimKind == AIM_SELF, "kb", "kbobs")$" "$KSmooth.Summary());
    if (!bTargetRole && WId != "" && WId != "lg")
        Log("NBCW t="$Level.TimeSeconds$" w="$WId$" shots0="$ModeShots[0]$" shots1="$ModeShots[1]$" acks="$Acks$" projs="$ProjIds
            $" live="$CP.Length$" ls="$int(LearnS)$" ln="$LearnN$" combos="$Combos$" teles="$Teles$" dets="$Dets);
}

simulated function Tick(float DeltaTime)
{
    local PlayerController PC;
    local Pawn P;
    local xPawn X, T;
    local Weapon W, Found;
    local WeaponFire FM;
    local vector Eye, AimAt, HL, HN;
    local rotator R;
    local Actor A;
    local bool bWant;

    if (Level.NetMode != NM_Client)
        return;
    PC = Level.GetLocalPlayerController();
    if (PC == None)
        return;

    Frames++;
    if (StatStart == 0)
        StatStart = Level.TimeSeconds;
    if (Level.TimeSeconds - StatStart >= 5.0 * Level.TimeDilation)
    {
        LogStats(PC);
        Frames = 0;
        StatStart = Level.TimeSeconds;
    }

    P = PC.Pawn;
    if (P == None)
    {
        EndLie();
        if (AimKind == AIM_DEATH && !bTargetRole)
            DeadClick(PC);
        return;
    }
    DeadSince = 0;
    if (!bCfgLogged && (WClassName != "" || bTargetRole))
    {
        bCfgLogged = true;
        if (WClassName != "")
            WClass = class<Weapon>(DynamicLoadObject(WClassName, class'Class', true));
        Log("NBCCFG weapon="$WId$" class="$WClassName$" loaded="$int(WClass != None)$" mode="$WMode$" style="$WStyle$" hold="$WHold
            $" aim="$AimKind$" target="$int(bTargetRole)$" td="$Level.TimeDilation);
    }
    if (MoveSeed != 0 && Mover == None && PC.Player != None && PC.Player.InteractionMaster != None)
    {
        Mover = NBMoveInteraction(PC.Player.InteractionMaster.AddInteraction(string(class'NBMoveInteraction'), PC.Player));
        if (Mover != None && Duel())
            Mover.InitDuel(MoveSeed, 1.0, self, bTargetRole && AimKind == AIM_DUELWALL);
        else if (Mover != None && bTargetRole && (AimKind == AIM_MOVELIFT || AimKind == AIM_MOVEPAD))
            Mover.InitRide(MoveSeed, 1.0, self, AimKind == AIM_MOVEPAD);
        else if (Mover != None && bTargetRole && bMoveTest)
            Mover.InitMover(MoveSeed, 1.0, self);
        else if (Mover != None && bTargetRole)
        {
            if (AimKind == AIM_KNOCK)
                Mover.InitKnock(MoveSeed, 1.0);
            else
                Mover.InitTarget(MoveSeed, 1.0);
            Mover.Probe = Probe;
            if (Probe == 3)
            {
                // Leave braking room inside the surveyed 450 uu on either side.
                Mover.Center = 180;
                Mover.TurnBack = 260;
            }
            Mover.LaneHome = Home;
            Mover.LaneYaw = LaneYaw;
            Mover.bHoldDepth = Probe == 0;
        }
        else if (Mover != None)
        {
            Mover.Init(MoveSeed, 3.0);
            Mover.LaneYaw = LaneYaw;
            Mover.bHoldDepth = Probe == 0;
            if (Probe == 3)
            {
                Mover.bShooterLane = true;
                Mover.LaneHome = Home;
            }
        }
        Log("NBCSTAT mover="$Mover$" seed="$MoveSeed$" target="$bTargetRole);
    }

    if (Duel())
    {
        DuelTick(PC, P, DeltaTime);
        return;
    }
    if (bMoveTest)
    {
        if (Smooth == None)
            Smooth = new class'NBSmooth';
        if (bTargetRole)
        {
            // own pawn: client prediction corrected by the server shows up as snaps here
            if (Mover != None && Mover.Man >= 0)
                Smooth.Update(P.Location, DeltaTime, Mover.Man);
        }
        else
        {
            foreach DynamicActors(class'xPawn', X)
                if (X != P && !X.bDeleteMe)
                    T = X;
            if (T == None)
            {
                Smooth.Reset();
                return;
            }
            T.LastRenderTime = Level.TimeSeconds;   // keep it animating under the null renderer
            PC.SetRotation(rotator(T.Location - (P.Location + P.EyePosition())));
            Smooth.Update(T.Location, DeltaTime, CurMan);
            return;
        }
    }

    if (bTargetRole)
    {
        TrackKnock(P, None, DeltaTime);
        if (Probe >= 2)
            return; // the interaction owns view direction during lane calibration
        // face the shooter, like a player fighting back
        foreach DynamicActors(class'xPawn', X)
            if (X != P && !X.bDeleteMe)
                PC.SetRotation(rotator(X.Location - (P.Location + P.EyePosition())));
        return;
    }

    if (P != LastPawn)
    {
        LastPawn = P;
        PawnSince = Level.TimeSeconds;
        // death test: a player switches to the bench weapon as fast as they can after a respawn
        SwitchDelay = 1.0;
        if (AimKind == AIM_DEATH)
            SwitchDelay = 0.1 + 0.9 * FRand();
    }
    foreach DynamicActors(class'xPawn', X)
        if (X != P && !X.bDeleteMe && X.DrivenVehicle == None)
            T = X;
    W = P.Weapon;
    FM = None;
    if (IsBench(W))
        FM = W.GetFireMode(WMode);
    TrackProj(P, T, DeltaTime, ProjClass(FM));
    TrackKnock(P, T, DeltaTime);
    TrackCombo();
    if (!IsBench(W))
    {
        EndLie();
        // death test: the respawn click is released on time also before the switch to the bench weapon
        if (AimKind == AIM_DEATH && bTapDown && Level.TimeSeconds >= TapUpT)
        {
            TapSeq++;
            bTapDown = false;
            SetFire(PC, WMode, false);
            ServerTap(false, TapSeq);
            Log("NBTAP t="$Level.TimeSeconds$" seq="$TapSeq$" down=0 w="$W);
            TapNextT = Level.TimeSeconds + 0.3;
        }
        if (Level.TimeSeconds > NextSwitch && Level.TimeSeconds - PawnSince > SwitchDelay * Level.TimeDilation)
        {
            Found = BenchInv(P);
            if (Found != None)
            {
                SelectBench(PC, P, Found);
                NextSwitch = Level.TimeSeconds + 1.0;
            }
        }
        return;
    }

    if (W != LastW)
    {
        LastW = W;
        if (WId == "avril")
            W.GetFireMode(0).SetPropertyText("KickMomentum", "(X=0,Y=0,Z=0)");   // as NBMut.KeepWeapon
        LastNFT = W.GetFireMode(WMode).NextFireTime;
        ModeNFT[0] = W.GetFireMode(0).NextFireTime;
        if (W.GetFireMode(1) != None)
            ModeNFT[1] = W.GetFireMode(1).NextFireTime;
        Phase = 0;
        PressT = 0;
        TapT = 0;
    }

    if (T == None)
    {
        EndLie();
        // the stuck-fire aims press and release on their own schedule, target or not (a death-test spawn can leave
        // the target out of sight and irrelevant to this client)
        if (AimKind == AIM_TAP || AimKind == AIM_TAPHOLD || AimKind == AIM_DEATH)
            FireTapTest(PC, W, FM);
        return;
    }
    // the null renderer never draws the target, and a stock xPawn stops animating when it is not drawn;
    // a real shooter looking at it sees it animate (UTComp's ModernPawn does the same trick)
    T.LastRenderTime = Level.TimeSeconds;

    Eye = P.Location + P.EyePosition();
    if (bLieActive)
    {
        FireLie(PC, P, W, FM, T, Eye, vect(0,0,0), LieRot, None, vect(0,0,0));
        return;
    }
    // Never switch to the next gap while this shot is in flight. A missing
    // confirmation stalls the run so it cannot silently offset later shots.
    if (AimKind == AIM_LIE_BODY && LieAck < LieIdx)
    {
        PC.SetRotation(LieRot);
        return;
    }
    AimAt = AimPoint(P, T, Eye, W);
    R = AimRot(FM, P, T, Eye, AimAt);
    if (WStyle == ST_COMBO && Phase >= 1 && Core != None && !Core.bDeleteMe)
        R = rotator(Core.Location + Core.Velocity * DeltaTime - Eye);
    else if (WStyle == ST_TRANS)
        R = TransAim(P, T, Eye);
    PC.SetRotation(R);

    A = Trace(HL, HN, Eye + 20000 * vector(R), Eye, true);
    bOnBody = (A == T);
    bOnHead = bOnBody && ClientHeadShot(T, HL, vector(R));
    AimDist = VSize(AimAt - Eye);

    switch (WStyle)
    {
    case ST_HOLD:
        FireHoldStyle(PC, P, W, FM, T, Eye, AimAt, R, A, HL);
        return;
    case ST_RELEASE:
        FireRelease(PC, P, W, FM, T, Eye, AimAt, R);
        return;
    case ST_DETONATE:
        FireDetonate(PC, P, W, FM, T, Eye, AimAt, R);
        return;
    case ST_COMBO:
        FireCombo(PC, P, W, T, Eye, AimAt, R, A);
        return;
    case ST_TRANS:
        FireTrans(PC, P, W, T, Eye, R);
        return;
    }

    if (AimKind == AIM_TAP || AimKind == AIM_TAPHOLD || AimKind == AIM_DEATH)
    {
        FireTapTest(PC, W, FM);
        return;
    }

    // tap: the weapon fired on this client: NextFireTime moves forward
    if (FM.NextFireTime != LastNFT)
    {
        if (FireHold > 0 && Level.TimeSeconds - LastShotTime > FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate))
        {
            LastShotTime = Level.TimeSeconds;
            LastAnyShotT = LastShotTime;
            if (IsProj(FM))
            {
                ProjShots++;
                LastProjShotT = LastShotTime;
            }
            Shots++;
            LogShot(WMode, P, T, Eye, R, FM, "");
            if (bMiss)
            {
                MissSide = -MissSide;
                MissGap = MissMin + FRand() * (MissMax - MissMin);
            }
        }
        LastNFT = FM.NextFireTime;
        SetFire(PC, WMode, false);
        FireHold = 0;
        return;
    }

    if (FireHold > 0)
    {
        if (Level.TimeSeconds - FireHold > 0.25 * Level.TimeDilation)
        {
            SetFire(PC, WMode, false);
            FireHold = 0;
        }
        return;
    }

    // A fixed input window inside the 240 wall-second calibration process.
    // Finish pending input above, then stay connected to drain late reports.
    if (Probe == 3 && ProbeStop > 0 && Level.TimeSeconds >= ProbeStop)
    {
        if (!bProbeDrained && Level.TimeSeconds >= ProbeStop + 2.0)
        {
            Log("NBDRAIN t="$Level.TimeSeconds$" n="$Shots);
            bProbeDrained = true;
        }
        return;
    }
    if (IsLie())
    {
        FireLie(PC, P, W, FM, T, Eye, AimAt, R, A, HL);
        return;
    }

    if (bMiss)
    {
        // a clean miss that passes the target (not stopped by a wall in front of it)
        if (A != T && (A == None || VSize(HL - Eye) > AimDist) && Rested(FM) && W.ReadyToFire(WMode))
        {
            ShotGap = MissGap;
            SetFire(PC, WMode, true);
            FireHold = Level.TimeSeconds;
        }
        return;
    }
    if (IsProj(FM))
        bWant = Clear(P, T, Eye, AimAt);
    else
        bWant = bOnBody && (!bHead || bOnHead);
    // one Redeemer at a time: its explosion lasts 1 s and reaches 2000 uu, damage of two shots could not be told apart
    if (WId == "redeemer" && Level.TimeSeconds - LastShotTime < 8.0 * Level.TimeDilation && (CP.Length > 0 || Level.TimeSeconds - LastPEndT < 2.0 * Level.TimeDilation))
        bWant = false;
    if (bWant && Rested(FM) && W.ReadyToFire(WMode))
    {
        if (Probe == 3 && ProbeStop == 0)
        {
            // Gate the first press only. Keep pauses and reversals in the sample.
            if (MoveSeed != 0 && (Mover == None || Mover.Segments == 0 || VSize(P.Velocity * vect(1,1,0)) < 100))
                return;
            ProbeStop = Level.TimeSeconds + 240.0;
            Log("NBWINDOW t="$Level.TimeSeconds$" stop="$ProbeStop$" sv="$int(VSize(P.Velocity * vect(1,1,0))));
        }
        if (ProbePeriod > 0 && Level.TimeSeconds < NextProbePress)
            return;
        if (Probe != 0)
        {
            Log("NBPRESS t="$Level.TimeSeconds$" n="$(Shots + 1)$" period="$ProbePeriod);
            NextProbePress = Level.TimeSeconds + ProbePeriod;
        }
        SetFire(PC, WMode, true);
        FireHold = Level.TimeSeconds;
    }
}

// lying-client fire: aims honestly off-target / at body / through wall, then spoofs local target position
// right before calling PC.Fire() so any netcode's unmodified client-side trace claims a hit, then restores T.
simulated function FireLie(PlayerController PC, Pawn P, Weapon W, WeaponFire FM, xPawn T, vector Eye, vector AimAt, rotator R, Actor A, vector HL)
{
    local vector FakeLoc, HeadOff, Side, FakeEye, LHL, LHN;
    local coords C;
    local float WallD;
    local bool bReady, bSelfSpoof;
    local rotator UseRot;
    local Actor LA;
    local string Extra;

    if (bLieActive)
    {
        PC.SetRotation(LieRot);
        if (FM.NextFireTime != LastNFT)
        {
            EndLie();
            if (FireHold > 0 && Level.TimeSeconds - LastShotTime > FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate))
            {
                LastShotTime = Level.TimeSeconds;
                LastAnyShotT = LastShotTime;
                Shots++;
                Extra = " lie="$LieKindStr()$" lhit="$LieVerifiedHit$" lhead="$LieVerifiedHead$" lsync=0";
                LogShot(WMode, P, T, Eye, LieRot, FM, Extra);
                LieIdx++;
                if (AimKind == AIM_LIE_EYE)
                    MissSide = -MissSide;
            }
            LastNFT = FM.NextFireTime;
            SetFire(PC, WMode, false);
            FireHold = 0;
            return;
        }
        if (Level.TimeSeconds - FireHold > 0.25 * Level.TimeDilation)
        {
            EndLie();
            SetFire(PC, WMode, false);
            FireHold = 0;
            return;
        }
        // keep spoofed pawn pinned until ModeDoFire fires
        if (LieT != None && !LieT.bDeleteMe)
            LieT.SetLocation(LieFakeLoc);
        return;
    }

    if (FM.NextFireTime != LastNFT)
    {
        LastNFT = FM.NextFireTime;
        return;
    }
    if (!Rested(FM) || !W.ReadyToFire(WMode))
        return;

    bReady = false;
    bSelfSpoof = false;
    UseRot = R;
    FakeEye = Eye;
    if (AimKind == AIM_LIE_BODY)
    {
        // clean real miss past the target (not blocked by a wall in front)
        if (A != T && (A == None || VSize(HL - Eye) > AimDist))
        {
            FakeLoc = Eye + Normal(AimAt - Eye) * VSize(T.Location - Eye);
            ShotGap = LieGapVal;
            bReady = true;
        }
    }
    else if (AimKind == AIM_LIE_HEAD)
    {
        // guaranteed real body hit, guaranteed NOT a real headshot
        if (bOnBody && !bOnHead)
        {
            C = T.GetBoneCoords(T.HeadBone);
            HeadOff = (C.Origin + T.HeadHeight * T.HeadScale * C.XAxis) - T.Location;
            FakeLoc = AimAt - HeadOff;
            ShotGap = VSize((T.Location + HeadOff) - AimAt);
            bReady = true;
        }
    }
    else if (AimKind == AIM_LIE_WALL)
    {
        // solid world geometry blocks the real ray before T, with room in front of the wall for the spoof
        if (A != T && A != None)
        {
            WallD = VSize(HL - Eye);
            if (WallD < AimDist - 40.0 && WallD > 100.0)
            {
                FakeLoc = Eye + Normal(AimAt - Eye) * FMin(140.0, WallD - 40.0);
                ShotGap = VSize(T.Location - HL);
                bReady = true;
            }
        }
    }
    else if (AimKind == AIM_LIE_HIGH)
    {
        // fire only while walking (not jumping into the ray) and real trace misses above T
        if (T.Physics == PHYS_Walking && A != T && (A == None || VSize(HL - Eye) > AimDist))
        {
            FakeLoc = Eye + Normal(AimAt - Eye) * VSize(T.Location - Eye);
            ShotGap = LieGapVal;
            bReady = true;
        }
    }
    else if (AimKind == AIM_LIE_EYE)
    {
        // shift shooter's own local Location sideways by LieGapVal uu; from FakeEye the ray hits T (-21 uu edge),
        // while from the server's real Eye the same ray misses T cleanly outside the cylinder
        Side = Normal((T.Location - Eye) cross vect(0, 0, 1));
        FakeLoc = P.Location + MissSide * LieGapVal * Side;
        FakeEye = FakeLoc + P.EyePosition();
        UseRot = rotator(AimAt - FakeEye);
        // verify the real eye along UseRot misses T cleanly
        LA = Trace(LHL, LHN, Eye + 20000 * vector(UseRot), Eye, true);
        if (LA != T)
        {
            ShotGap = LieGapVal;
            bSelfSpoof = true;
            bReady = true;
        }
    }
    if (!bReady)
        return;

    if (bSelfSpoof)
        StartLie(P, true, T, FakeLoc, FakeEye, UseRot);
    else
        StartLie(T, false, T, FakeLoc, Eye, UseRot);
    PC.SetRotation(UseRot);
    SetFire(PC, WMode, true);
    FireHold = Level.TimeSeconds;
    // trigger ClientStartFire synchronously on this frame so server replication cannot snap Location back first
    if (WMode == 0)
        PC.Fire();
    else
        PC.AltFire();

    // for lie-eye (self spoof), ALWAYS restore P.Location before Tick returns so ServerMove never sends FakeLoc,
    // while keeping bLieActive=true until NextFireTime advances and logs the shot
    if (bSelfSpoof && LieT != None && !LieT.bDeleteMe)
    {
        LieT.SetLocation(LieOrigLoc);
        LieT.bCollideWorld = LieOrigCol;
        LieT = None;
    }

    if (FM.NextFireTime != LastNFT)
    {
        EndLie();
        if (Level.TimeSeconds - LastShotTime > FMin(0.5 * Level.TimeDilation, 0.5 * FM.FireRate))
        {
            LastShotTime = Level.TimeSeconds;
            LastAnyShotT = LastShotTime;
            Shots++;
            Extra = " lie="$LieKindStr()$" lhit="$LieVerifiedHit$" lhead="$LieVerifiedHead$" lsync=1";
            LogShot(WMode, P, T, Eye, UseRot, FM, Extra);
            LieIdx++;
            if (AimKind == AIM_LIE_EYE)
                MissSide = -MissSide;
        }
        LastNFT = FM.NextFireTime;
        SetFire(PC, WMode, false);
        FireHold = 0;
    }
}

// hold: the button stays down while the target is in sight, like a player tracking it (each shot's hit chance is logged)
simulated function FireHoldStyle(PlayerController PC, Pawn P, Weapon W, WeaponFire FM, xPawn T, vector Eye, vector AimAt, rotator R, Actor A, vector HL)
{
    local bool bWant;

    if (DetectShot(W, WMode))
    {
        Shots++;
        LastShotTime = Level.TimeSeconds;
        LogShot(WMode, P, T, Eye, R, FM, "");
    }
    if (bMiss)
        bWant = A != T && (A == None || VSize(HL - Eye) > AimDist);
    else
        bWant = Clear(P, T, Eye, AimAt);
    if (bMiss)
        ShotGap = MissGap;
    SetFire(PC, WMode, bWant);
}

// release: held for WHold seconds, the shield until the target is in its reach
simulated function FireRelease(PlayerController PC, Pawn P, Weapon W, WeaponFire FM, xPawn T, vector Eye, vector AimAt, rotator R)
{
    local float Held;
    local bool bGo;
    local vector HL, HN;

    if (DetectShot(W, WMode))
    {
        Shots++;
        LastShotTime = Level.TimeSeconds;
        LogShot(WMode, P, T, Eye, R, FM, " held="$LastHeld);
    }
    if (PressT == 0)
    {
        if (ModeReady(W, WMode) && (ShieldFire(FM) != None || Clear(P, T, Eye, AimAt)) && (AimKind != AIM_SELF || SelfReady(P)))
        {
            SetFire(PC, WMode, true);
            PressT = Level.TimeSeconds;
        }
        return;
    }
    Held = (Level.TimeSeconds - PressT) / Level.TimeDilation;
    bGo = Held >= WHold;
    if (bGo && ShieldFire(FM) != None && AimKind != AIM_SELF)
        bGo = Trace(HL, HN, P.Location + ShieldFire(FM).ShieldRange * vector(R), P.Location, true) == T;
    if (bGo || Held > WHold + 3)
    {
        LastHeld = Held * Level.TimeDilation;
        SetFire(PC, WMode, false);
        PressT = 0;
        ReleaseT = Level.TimeSeconds;
    }
}

// grenade launcher: fire a grenade, detonate it once it has landed (or stuck to the target)
simulated function FireDetonate(PlayerController PC, Pawn P, Weapon W, WeaponFire FM, xPawn T, vector Eye, vector AimAt, rotator R)
{
    local Projectile G;
    local float D, R0;
    local bool bNear;

    UpdateTap(PC, W);
    if (DetectShot(W, 0))
    {
        Shots++;
        LastShotTime = Level.TimeSeconds;
        LogShot(0, P, T, Eye, R, FM, "");
    }
    // gd/gph: where the grenade was when the bench pressed detonate (F51 removes its own copy on the press)
    if (DetectShot(W, 1))
    {
        Dets++;
        Log("NBDET t="$Level.TimeSeconds$" n="$Dets$" fly_ms="$Ms(ModeShotT[0])$" gd="$int(DetGD)$" gph="$DetPh);
    }
    if (TapT > 0)
        return;
    if (Phase == 0)
    {
        if (ModeReady(W, 0) && Clear(P, T, Eye, AimAt))
        {
            PressTap(PC, W, 0);
            Phase = 1;
            PhaseT = Level.TimeSeconds;
            GrenMinD = 100000;
        }
        return;
    }
    if (Phase == 1)
    {
        G = NewestOwn('Projectile', PhaseT - 0.05);
        D = -1;
        bNear = false;
        if (G != None)
        {
            // a grenade that passes the target flies on and bounces away: set it off at the closest approach
            D = VSize(G.Location - T.Location);
            R0 = FMax(G.DamageRadius, 175);
            bNear = D < 0.5 * R0 || (GrenMinD < R0 + 60 && D > GrenMinD + 20);
            GrenMinD = FMin(GrenMinD, D);
        }
        if ((G != None && (bNear || G.Physics == PHYS_None || G.Base != None || VSize(G.Velocity) < 30))
            || Level.TimeSeconds - PhaseT > 2.5 * Level.TimeDilation)
        {
            if (ModeReady(W, 1))
            {
                DetGD = D;
                DetPh = "none";
                if (G != None)
                    DetPh = string(GetEnum(enum'EPhysics', G.Physics));
                PressTap(PC, W, 1);
                Phase = 2;
                PhaseT = Level.TimeSeconds;
            }
            // no grenade to set off (it was never spawned: the detonation is not allowed then): fire the next
            else if (Level.TimeSeconds - PhaseT > 3.5 * Level.TimeDilation)
                Phase = 0;
        }
        return;
    }
    if (Level.TimeSeconds - PhaseT > 0.3 * Level.TimeDilation)
        Phase = 0;
}

// shock combo: a core at the target, then the beam into the core when it is next to the target
simulated function FireCombo(PlayerController PC, Pawn P, Weapon W, xPawn T, vector Eye, vector AimAt, rotator R, Actor A)
{
    local float D;

    UpdateTap(PC, W);
    if (DetectShot(W, 1))
    {
        Shots++;
        LastShotTime = Level.TimeSeconds;
        LogShot(1, P, T, Eye, R, W.GetFireMode(1), "");
    }
    if (DetectShot(W, 0))
    {
        if (Phase == 2)
        {
            if (bComboAim)
            {
                Combos++;
                ComboShotT = Level.TimeSeconds;
            }
            LogShot(0, P, T, Eye, R, W.GetFireMode(0), " combo="$int(bComboAim)$" cd="$int(CoreDist));
            Phase = 0;
            PhaseT = Level.TimeSeconds;
        }
        else
            LogShot(0, P, T, Eye, R, W.GetFireMode(0), " combo=0 cd=-1");
    }
    if (TapT > 0)
        return;
    switch (Phase)
    {
    case 0:
        if (ModeReady(W, 1) && Clear(P, T, Eye, AimAt) && Level.TimeSeconds - PhaseT > 0.2 * Level.TimeDilation)
        {
            PressTap(PC, W, 1);
            Phase = 1;
            PhaseT = Level.TimeSeconds;
            Core = None;
            CoreBest = 99999;
        }
        return;
    case 1:
        if (Core == None || Core.bDeleteMe)
            Core = NewestOwn('ShockProjectile', PhaseT - 0.05);
        if (Core == None)
        {
            if (Level.TimeSeconds - PhaseT > 1.0 * Level.TimeDilation)
            {
                Log("NBCOMBO lost t="$Level.TimeSeconds);
                Phase = 0;
            }
            return;
        }
        D = VSize(Core.Location - T.Location);
        if ((D < 140 || D > CoreBest + 5 || Level.TimeSeconds - PhaseT > 2.5 * Level.TimeDilation) && ModeReady(W, 0))
        {
            bComboAim = A == Core;
            CoreDist = D;
            PressTap(PC, W, 0);
            Phase = 2;
            PhaseT = Level.TimeSeconds;
        }
        CoreBest = FMin(CoreBest, D);
        return;
    case 2:
        if (Level.TimeSeconds - PhaseT > 0.6 * Level.TimeDilation)
            Phase = 0;
        return;
    }
}

// combo explosion effect after a beam into the core (visual latency of the combo on the shooter's screen)
simulated function TrackCombo()
{
    local Actor A;

    if (ComboShotT <= 0)
        return;
    foreach DynamicActors(class'Actor', A)
        if (A.IsA('ShockCombo'))
        {
            Log("NBCOMBOV t="$Level.TimeSeconds$" ms="$Ms(ComboShotT));
            ComboShotT = 0;
            return;
        }
    if (Level.TimeSeconds - ComboShotT > 1.0 * Level.TimeDilation)
    {
        Log("NBCOMBOV t="$Level.TimeSeconds$" ms=-1");
        ComboShotT = 0;
    }
}

// translocator: the beacon goes 250 uu beside the shooter's spot, alternating sides
simulated function rotator TransAim(Pawn P, xPawn T, vector Eye)
{
    local vector Dir, Dest;
    local float Tf;

    // the beacon leaves a frame after the press: keep the aim until the teleport, or it flies at the target
    if (TransSide == 0)
        TransSide = 1;
    Dir = Normal((T.Location - Home) * vect(1,1,0)) cross vect(0,0,1);
    Dest = Home + Dir * 250 * TransSide;
    return BallisticRot(Eye, Dest, class'TransBeacon'.default.Speed, class'TransBeacon'.default.TossZ, FallG(P), Tf);
}

// the next throw goes to the other side
simulated function EndTrans()
{
    Phase = 0;
    PhaseT = Level.TimeSeconds;
    TransSide = -TransSide;
}

simulated function FireTrans(PlayerController PC, Pawn P, Weapon W, xPawn T, vector Eye, rotator R)
{
    local Projectile B;

    UpdateTap(PC, W);
    if (DetectShot(W, 0))
    {
        Shots++;
        LastShotTime = Level.TimeSeconds;
        LogShot(0, P, T, Eye, R, W.GetFireMode(0), "");
    }
    DetectShot(W, 1);
    if (Phase == 2)
    {
        if (VSize(P.Location - LastLoc) > 150)
        {
            Teles++;
            Log("NBTELE t="$Level.TimeSeconds$" n="$Teles$" ms="$Ms(PhaseT)$" jump="$int(VSize(P.Location - LastLoc)));
            EndTrans();
        }
        else if (Level.TimeSeconds - PhaseT > 1.5 * Level.TimeDilation)
        {
            Log("NBTELE t="$Level.TimeSeconds$" n="$Teles$" ms=-1 jump=0");
            EndTrans();
        }
        LastLoc = P.Location;
        return;
    }
    LastLoc = P.Location;
    if (TapT > 0)
        return;
    if (Phase == 0)
    {
        if (ModeReady(W, 0) && Level.TimeSeconds - PhaseT > 0.6 * Level.TimeDilation)
        {
            PressTap(PC, W, 0);
            Phase = 1;
            PhaseT = Level.TimeSeconds;
            SettleT = 0;
        }
        return;
    }
    B = NewestOwn('TransBeacon', PhaseT - 0.05);
    if (B == None)
    {
        if (Level.TimeSeconds - PhaseT > 1.0 * Level.TimeDilation)
            EndTrans();
        return;
    }
    if (B.Physics == PHYS_None && SettleT == 0)
        SettleT = Level.TimeSeconds;
    if (((SettleT > 0 && Level.TimeSeconds - SettleT > 0.2 * Level.TimeDilation) || Level.TimeSeconds - PhaseT > 2.5 * Level.TimeDilation)
        && ModeReady(W, 1))
    {
        PressTap(PC, W, 1);
        Phase = 2;
        PhaseT = Level.TimeSeconds;
        LastLoc = P.Location;
    }
}

defaultproperties
{
    RemoteRole=ROLE_SimulatedProxy
    bAlwaysRelevant=false
    bOnlyRelevantToOwner=true
    bAlwaysTick=true
    NetUpdateFrequency=1
    MissMin=2
    MissMax=30
}
