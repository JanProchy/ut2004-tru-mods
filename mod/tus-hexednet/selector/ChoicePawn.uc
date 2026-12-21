class ChoicePawn extends AMPawn;

var MutTUSChoice Selector;
var byte Family;

var bool bInOwnMove;
var vector OwnMovePush, OwnMoveOldVelocity;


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
        Family = Choice.Family;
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
