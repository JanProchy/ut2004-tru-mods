class ChoicePawn extends AMPawn;

var MutTUSChoice Selector;
var byte Family;

var bool bInOwnMove;
var vector OwnMovePush, OwnMoveOldVelocity;
// Pushes this pawn got lately, less than PUSH_BURST_GAP apart: first, latest, sum of sizes (MutTUSChoice.RecentPush)
var float PushStart, PushLast, PushSpeed;
const PUSH_BURST_GAP = 0.5;

// Smoothing of another player's pawn on this client (see SmoothProxy)
var bool bSmoothReady;
var vector SmoothShown, SmoothVel, SmoothOff, SmoothBaked;  // shown position and velocity when SmoothProxy last ran
var float SmoothDT;                                          // and that frame's DeltaTime
var bool bSetUp;                  // xPawn's PostNetReceive has set the character up


function BeginOwnMove()
{
    bInOwnMove = true;
    OwnMovePush = vect(0,0,0);
}

function AddVelocity(vector NewVelocity)
{
    local vector PrevVelocity;

    PrevVelocity = Velocity;
    super.AddVelocity(NewVelocity);
    if (Velocity != PrevVelocity)
    {
        if (Level.TimeSeconds - PushLast > PUSH_BURST_GAP)
        {
            PushStart = Level.TimeSeconds;
            PushSpeed = 0;
        }
        PushSpeed += VSize(Velocity - PrevVelocity);
        PushLast = Level.TimeSeconds;
    }
    if (bInOwnMove && (Selector == None || Selector.History == None
        || Selector.History.ProjectileContacts == 0))
    {
        // A later opposing push must not look like physics erased the projectile push.
        if (OwnMovePush != vect(0,0,0))
            OwnMoveOldVelocity += Velocity - PrevVelocity;
        return;
    }
    if (!bInOwnMove)
        return;
    if (OwnMovePush == vect(0,0,0))
        OwnMoveOldVelocity = PrevVelocity;
    OwnMovePush += Velocity - PrevVelocity;
}

// A player who walks into a projectile is hit inside the own move. The engine then sets the
// velocity from the distance walked, and the knockback is gone. Give it back after the move.
function EndOwnMove()
{
    bInOwnMove = false;
    if (OwnMovePush == vect(0,0,0) || Health <= 0 || Physics != PHYS_Falling)
        return;
    if (((Velocity - OwnMoveOldVelocity) Dot OwnMovePush) < 0.5 * (OwnMovePush Dot OwnMovePush))
    {
        Velocity += OwnMovePush;
        if (Selector != None && Selector.bLogReconciliation)
            Log("TUSNET push t="$Level.TimeSeconds$" pid="$LogPlayerID(Self)$" restored="$OwnMovePush);
    }
}

function AddDefaultInventory()
{
    local int i;

    // ReTAM writes the loadout into AMPawn's defaults at runtime, so this class did not inherit it.
    for (i = 0; i < ArrayCount(RequiredEquipment); ++i)
        RequiredEquipment[i] = class'AMPawn'.default.RequiredEquipment[i];
    LoadChoice();
    Super.AddDefaultInventory();
    TuneShield();
    if (Selector != None && Selector.bLogReconciliation && Controller != None)
        Log("TUSNET spawn t="$Level.TimeSeconds$" pid="$LogPlayerID(Self)$" pc="$Controller$" pawn="$Self$" active="$Family
            $" shieldTest="$ShieldTestFreq());
}

// The Shield Gun stays TAM's for everyone. For TRUnet players its server auto-release check runs
// at UTComp's rate when TruShieldAutoFireTestFreq is set (see MutTUSChoice).
function TuneShield()
{
    local Inventory Inv;
    local ShieldFire F;

    if (Family != 2 || Selector == None || Selector.TruShieldAutoFireTestFreq <= 0)
        return;
    for (Inv = Inventory; Inv != None; Inv = Inv.Inventory)
        if (ShieldGun(Inv) != None)
        {
            F = ShieldFire(ShieldGun(Inv).GetFireMode(0));
            if (F != None)
                F.AutoFireTestFreq = Selector.TruShieldAutoFireTestFreq;
        }
}

function float ShieldTestFreq()
{
    local Inventory Inv;

    for (Inv = Inventory; Inv != None; Inv = Inv.Inventory)
        if (ShieldGun(Inv) != None && ShieldFire(ShieldGun(Inv).GetFireMode(0)) != None)
            return ShieldFire(ShieldGun(Inv).GetFireMode(0)).AutoFireTestFreq;
    return -1;
}

static function int LogPlayerID(Pawn P)
{
    if (P == None || P.PlayerReplicationInfo == None)
        return -1;
    return P.PlayerReplicationInfo.PlayerID;
}

simulated function TakeDamage(int Damage, Pawn InstigatedBy, vector HitLocation,
    vector Momentum, class<DamageType> DamageType)
{
    local int Before, SourceID, TargetID;
    local bool bReport;

    bReport = Role == ROLE_Authority && Selector != None && Selector.bLogReconciliation;
    if (bReport)
    {
        SourceID = LogPlayerID(InstigatedBy);
        TargetID = LogPlayerID(Self);
    }
    Before = Health;
    Super.TakeDamage(Damage, InstigatedBy, HitLocation, Momentum, DamageType);
    if (bReport)
        Log("TUSNET damage t="$Level.TimeSeconds$" sourcePid="$SourceID$" targetPid="$TargetID
            $" type="$DamageType$" incoming="$Damage$" healthBefore="$Before$" healthAfter="$Health);
}

function string SelectedWeapon(string Original)
{
    if (Family == 1)
        return Selector.HexWeapon(Original);
    if (Family == 2)
        return Selector.TruWeapon(Original);
    return Original;
}

function CreateInventory(string InventoryClassName)
{
    Super.CreateInventory(SelectedWeapon(InventoryClassName));
    TuneShield();
}

function GiveWeapon(string aClassName)
{
    Super.GiveWeapon(SelectedWeapon(aClassName));
    TuneShield();
}

function LoadChoice()
{
    local NetChoice Choice;

    foreach DynamicActors(class'MutTUSChoice', Selector)
        break;
    if (Selector != None)
        Choice = Selector.FindChoice(Controller);
    if (Choice != None)
    {
        Family = Choice.Family;
        Choice.Played = Family;
        Choice.NotePlayed();
    }
}

// The first choice of a new player can arrive after the spawn: swap the weapons once, keeping their ammo.
function LateChoice()
{
    local Inventory Inv, Next;
    local Weapon W;
    local array<string> Names;
    local array<int> Ammo;
    local string Replacement;
    local int i;

    if (Family != 0 || Health <= 0)
        return;
    LoadChoice();
    if (Family == 0)
        return;
    for (Inv = Inventory; Inv != None; Inv = Next)
    {
        Next = Inv.Inventory;
        W = Weapon(Inv);
        if (W == None)
            continue;
        Replacement = SelectedWeapon(string(W.Class));
        if (Replacement ~= string(W.Class))
            continue;
        i = Names.Length;
        Names[i] = Replacement;
        Ammo[2 * i] = W.AmmoCharge[0];
        Ammo[2 * i + 1] = W.AmmoCharge[1];
        W.Destroy();
    }
    for (i = 0; i < Names.Length; ++i)
    {
        GiveWeapon(Names[i]);
        W = Weapon(FindInventoryType(class<Weapon>(DynamicLoadObject(Names[i], class'Class'))));
        if (W != None)
        {
            W.AmmoCharge[0] = Ammo[2 * i];
            W.AmmoCharge[1] = Ammo[2 * i + 1];
        }
    }
    TuneShield();
    if (Controller != None)
        Controller.ClientSwitchToBestWeapon();
}

simulated function Tick(float DeltaTime)
{
    Super.Tick(DeltaTime);
    if (Role == ROLE_SimulatedProxy)
        SmoothProxy(DeltaTime);
}

// xPawn sets the character up in its first PostNetReceive that knows the player, then turns bNetNotify off. With
// smoothing on it stays on, so that a new replicated position is taken in here: before any actor ticks this frame,
// so whatever reads the pawn's location in its Tick (aim, traces, effects) sees the smoothed position, never the
// replicated one for a frame.
simulated event PostNetReceive()
{
    if (!bSetUp)
        SetUpCharacter();
    if (Role == ROLE_SimulatedProxy && class'NetChoice'.default.ProxySmoothTime > 0)
    {
        bNetNotify = true;
        if (SmoothOn())
            TakeCorrection(0);
    }
    else if (bSetUp)
        bNetNotify = false;
}

// xPawn calls PostNetReceive when the player's team arrives, to set the character up again
simulated function NotifyTeamChanged()
{
    SetUpCharacter();
    if (Role == ROLE_SimulatedProxy && class'NetChoice'.default.ProxySmoothTime > 0)
        bNetNotify = true;
}

simulated function SetUpCharacter()
{
    Super.PostNetReceive();
    bSetUp = !bNetNotify;
}

// The server moves a pawn in steps of whole client moves: at 75 Hz a tick takes one or two of them, so the position it
// replicates jumps back and forth by several uu around the true path, and a dodge arrives a tick or two late. The engine
// puts another player's pawn on each new position at once. Here a correction is spread out instead: the pawn keeps
// where it was shown (offset SmoothOff from the replicated position) and closes the gap over ProxySmoothTime.
// The collision goes with it, so what this client shows is what it hits.
// On a lift (a Base that is not world geometry) the engine replicates the position relative to the lift and the lift
// moves the pawn itself, so there is nothing to smooth and a lift step must not be taken for a correction.
simulated function bool SmoothOn()
{
    return class'NetChoice'.default.ProxySmoothTime > 0 && Physics != PHYS_None && Physics != PHYS_Karma && Health > 0
        && DrivenVehicle == None && (Base == None || Base.bWorldGeometry);
}

// Without a new replicated position the pawn is where SmoothProxy left it, or one step of its physics further (the
// last frame's step, or this frame's in Tick): which depends on whether its physics ran before or after its script
// Tick (walking or in the air), so the nearest is taken. A difference from it is a new replicated position: the engine
// put the pawn on it, so nothing of SmoothBaked is left in Location.
simulated function TakeCorrection(float ThisDT)
{
    local vector Jump, Moved;

    if (!bSmoothReady)
        return;
    Jump = Location - SmoothShown;
    Moved = Jump - SmoothVel * SmoothDT;
    if (VSize(Moved) < VSize(Jump))
        Jump = Moved;
    Moved = Location - SmoothShown - SmoothVel * ThisDT;
    if (VSize(Moved) < VSize(Jump))
        Jump = Moved;
    // A walking pawn keeps the new height (below), so a step shows at once; a jump or dodge that starts late on this
    // client (still walking here, already in the air on the server) is smoothed like any other correction.
    if (VSize(Jump) > 150)
    {
        SmoothOff = vect(0,0,0);          // a teleport or respawn: show it
        SmoothBaked = vect(0,0,0);
    }
    else if (VSize(Jump) > 0.25)
    {
        SmoothOff = -Jump;                // a new replicated position: keep showing the old one
        if (Physics == PHYS_Walking)
            SmoothOff.Z = 0;              // on the floor: its height is right
        SmoothBaked = vect(0,0,0);
        if (SetLocation(Location + SmoothOff))
            SmoothBaked = SmoothOff;
        else
            SmoothOff = vect(0,0,0);
    }
    SmoothShown = Location;               // a second bunch of this frame finds the pawn where it is now
    SmoothVel = Velocity;                 // the replicated velocity, which this frame's physics uses
    SmoothDT = 0;
}

simulated function SmoothProxy(float DT)
{
    if (DT <= 0 || !SmoothOn())
    {
        bSmoothReady = false;
        SmoothOff = vect(0,0,0);
        SmoothBaked = vect(0,0,0);
        return;
    }
    TakeCorrection(DT);                   // a position PostNetReceive did not see
    if (bSmoothReady)
    {
        SmoothOff *= Exp(-DT / class'NetChoice'.default.ProxySmoothTime);
        if (Physics == PHYS_Walking)
            SmoothOff.Z = 0;
        if (VSize(SmoothOff) < 0.05)
            SmoothOff = vect(0,0,0);
        // Location holds the replicated position plus SmoothBaked; show it plus SmoothOff instead
        if (SmoothOff != SmoothBaked)
        {
            if (SetLocation(Location + SmoothOff - SmoothBaked))
                SmoothBaked = SmoothOff;
            else
                SmoothOff = SmoothBaked;
        }
    }
    SmoothShown = Location;
    SmoothVel = Velocity;
    SmoothDT = DT;
    bSmoothReady = true;
}
