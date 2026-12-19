// TAM's pawn. Spawns with HexedNET weapons when its player chose HexedNET.
class ChoicePawn extends AMPawn;

var MutTUSChoice Hex;   // set while this pawn carries HexedNET weapons

function AddDefaultInventory()
{
    local int i;

    // ReTAM writes the loadout into AMPawn's defaults at runtime, so this class did not inherit it.
    for (i = 0; i < ArrayCount(RequiredEquipment); ++i)
        RequiredEquipment[i] = class'AMPawn'.default.RequiredEquipment[i];
    Hex = ChosenHex();
    Super.AddDefaultInventory();
}

function CreateInventory(string InventoryClassName)
{
    if (Hex != None)
        InventoryClassName = Hex.HexWeapon(InventoryClassName);
    Super.CreateInventory(InventoryClassName);
}

function MutTUSChoice ChosenHex()
{
    local MutTUSChoice M;
    local NetChoice Choice;

    foreach DynamicActors(class'MutTUSChoice', M)
        break;
    if (M != None)
        Choice = M.FindChoice(Controller);
    if (Choice != None && Choice.bUseHex)
        return M;
    return None;
}

// The first choice of a new player can arrive after the spawn: swap the weapons once.
function LateChoice()
{
    local Inventory Inv, Next;
    local int i;

    if (Hex != None || Health <= 0)
        return;
    Hex = ChosenHex();
    if (Hex == None)
        return;
    for (Inv = Inventory; Inv != None; Inv = Next)
    {
        Next = Inv.Inventory;
        // HexedNET has no shield gun: CreateInventory keeps TAM's.
        if (Weapon(Inv) != None && ShieldGun(Inv) == None)
            Inv.Destroy();
    }
    for (i = 0; i < ArrayCount(RequiredEquipment); ++i)
        if (RequiredEquipment[i] != "")
            CreateInventory(RequiredEquipment[i]);
    if (Controller != None)
        Controller.ClientSwitchToBestWeapon();
}
