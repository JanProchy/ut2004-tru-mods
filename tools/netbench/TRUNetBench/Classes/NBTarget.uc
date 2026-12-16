//-----------------------------------------------------------
// TRUNetBench: scripted target. Faces the shooter and strafes sideways in segments of
// random length, sometimes starting a segment with a dodge or a jump. The sequence comes
// from its own generator, so the same seed gives the same movement in every run.
// Block test (aim=block): holds the Shield Gun's shield up and sweeps its view left and right
// (a triangle wave of BlockSweep degrees at BlockRate degrees/s), so shots arrive at every angle to the shield.
//-----------------------------------------------------------
class NBTarget extends AIController;

var NBMut M;
var int RandState;
var int Dir;
var float SegEnd, StuckTime;
var vector Anchor, Perp;
var int Dodges, Jumps, Resets;
var float HiddenTime;
var float SweepPhase;
var float BlockSweep, BlockRate;
var float NextLiftJump;

function Init(NBMut InM)
{
    M = InM;
    RandState = M.Seed;
    Anchor = M.TargetSpot.Location;
    Perp = M.Perp;
    NextSegment();
    if (M.AimKind == 5)
        EquipShield();
}

// GiveWeapon does not switch an AI pawn to the new weapon on a dedicated server (ClientWeaponSet returns early),
// so the Shield Gun is put in the hands here
function EquipShield()
{
    local Inventory Inv;
    local int i;

    Pawn.GiveWeapon(Level.Game.BaseMutator.GetInventoryClassOverride("XWeapons.ShieldGun"));
    for (Inv = Pawn.Inventory; Inv != None && i < 100; Inv = Inv.Inventory)
    {
        i++;
        if (Inv.IsA('ShieldGun'))
        {
            if (Pawn.Weapon != Inv)
            {
                Pawn.PendingWeapon = Weapon(Inv);
                Pawn.ChangedWeapon();
            }
            Log("NBCFG target weapon="$Inv.Class$" held="$int(Pawn.Weapon == Inv));
            return;
        }
    }
    Log("NBERR target has no Shield Gun");
}

// keep the shield up: the native weapon code stops firing when bAltFire is 0
function HoldShield()
{
    if (Pawn.Weapon == None || !Pawn.Weapon.IsA('ShieldGun'))
        return;
    bFire = 0;
    bAltFire = 1;
    if (Pawn.Weapon.GetFireMode(1) != None && !Pawn.Weapon.GetFireMode(1).bIsFiring)
        Pawn.Weapon.StartFire(1);
    if (Pawn.Weapon.AmmoAmount(1) < 50)
        Pawn.Weapon.SuperMaxOutAmmo();
}

function int SweepYaw(float DeltaTime)
{
    local float A, Period;

    Period = 4 * BlockSweep / BlockRate;
    SweepPhase += DeltaTime;
    if (SweepPhase > Period)
        SweepPhase -= Period;
    A = SweepPhase * BlockRate;          // 0 .. 4*BlockSweep
    if (A >= 3 * BlockSweep)
        A = A - 4 * BlockSweep;
    else if (A >= BlockSweep)
        A = 2 * BlockSweep - A;
    return int(A * 65536.0 / 360.0);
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

    if (M.LiftTest())
    {
        LiftTick(DeltaTime);
        return;
    }

    if (M.AimKind == 12)
    {
        // lie-eye: target stands still at Anchor so eye-spoof acceptance has zero movement noise
        Pawn.Acceleration = vect(0,0,0);
        if (M.ShooterPawn != None)
            Look = M.ShooterPawn.Location;
        else
            Look = M.ShooterHome;
        R = rotator((Look - Pawn.Location) * vect(1,1,0));
        SetRotation(R);
        FocalPoint = Look;
        return;
    }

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

    // out of the shooter's sight (or fell off) for too long: back to the spot (inverted for lie-wall)
    if (M.ShooterPawn != None && ((M.AimKind != 10 && !FastTrace(Pawn.Location, M.ShooterPawn.Location + M.ShooterPawn.EyePosition()))
        || (M.AimKind == 10 && FastTrace(Pawn.Location, M.ShooterPawn.Location + M.ShooterPawn.EyePosition()))))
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
        Look = M.ShooterHome;
    R = rotator((Look - Pawn.Location) * vect(1,1,0));
    if (M.AimKind == 5)
    {
        R.Yaw += SweepYaw(DeltaTime);
        HoldShield();
        Look = Pawn.Location + vector(R) * 500;
    }
    SetRotation(R);
    Pawn.SetRotation(R);
    Focus = None;
    FocalPoint = Look;
}

// lift-*: stay centred on the lift and jump every 0.6-2.0 s (seeded). Landing on a StandOpenTimed lift starts it,
// so the jumps keep the lift cycling and the target is also airborne over a moving lift, as players are.
function LiftTick(float DeltaTime)
{
    local vector Off, Look;
    local rotator R;

    Off = (Anchor - Pawn.Location) * vect(1,1,0);
    if (VSize(Off) > 250 || Pawn.Location.Z < Anchor.Z - 150)
    {
        Resets++;
        Pawn.SetLocation(Anchor);
        Pawn.Velocity = vect(0,0,0);
        Log("NBMOVE reset t="$Level.TimeSeconds$" resets="$Resets);
        return;
    }
    if (VSize(Off) > 20)
        Pawn.Acceleration = Normal(Off) * Pawn.AccelRate * 0.5;
    else
        Pawn.Acceleration = vect(0,0,0);
    if (Level.TimeSeconds >= NextLiftJump && Pawn.Physics == PHYS_Walking)
    {
        if (Pawn.DoJump(false))
            Jumps++;
        NextLiftJump = Level.TimeSeconds + 0.6 + Rand01() * 1.4;
    }
    if (M.ShooterPawn != None)
        Look = M.ShooterPawn.Location;
    else
        Look = M.ShooterHome;
    R = rotator((Look - Pawn.Location) * vect(1,1,0));
    SetRotation(R);
    Pawn.SetRotation(R);
    Focus = None;
    FocalPoint = Look;
}

defaultproperties
{
    BlockSweep=110
    BlockRate=55
    bIsPlayer=true
    PlayerReplicationInfoClass=Class'XGame.xPlayerReplicationInfo'
}
