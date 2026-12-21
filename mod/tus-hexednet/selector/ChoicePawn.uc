class ChoicePawn extends AMPawn;

var MutTUSChoice Selector;
var byte Family;

function AddDefaultInventory()
{
    local int i;

    // ReTAM writes the loadout into AMPawn's defaults at runtime, so this class did not inherit it.
    for (i = 0; i < ArrayCount(RequiredEquipment); ++i)
        RequiredEquipment[i] = class'AMPawn'.default.RequiredEquipment[i];
    LoadChoice();
    Super.AddDefaultInventory();
    if (Selector != None && Selector.bLogReconciliation && Controller != None)
        Log("TUSNET spawn t="$Level.TimeSeconds$" pid="$LogPlayerID(Self)$" pc="$Controller$" pawn="$Self$" active="$Family);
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
}

function GiveWeapon(string aClassName)
{
    Super.GiveWeapon(SelectedWeapon(aClassName));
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
    if (Controller != None)
        Controller.ClientSwitchToBestWeapon();
}
