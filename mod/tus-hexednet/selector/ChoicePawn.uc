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

// Every way a weapon reaches a HexedNET player gives the HexedNET one.
function CreateInventory(string InventoryClassName)
{
    if (Hex != None)
        InventoryClassName = Hex.HexWeapon(InventoryClassName);
    Super.CreateInventory(InventoryClassName);
}

function GiveWeapon(string aClassName)
{
    if (Hex != None)
        aClassName = Hex.HexWeapon(aClassName);
    Super.GiveWeapon(aClassName);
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

// The first choice of a new player can arrive after the spawn: swap the weapons once, keeping their ammo.
function LateChoice()
{
    local Inventory Inv, Next;
    local Weapon W;
    local array<string> Names;
    local array<int> Ammo;
    local string HexName;
    local int i;

    if (Hex != None || Health <= 0)
        return;
    Hex = ChosenHex();
    if (Hex == None)
        return;
    for (Inv = Inventory; Inv != None; Inv = Next)
    {
        Next = Inv.Inventory;
        W = Weapon(Inv);
        if (W == None)
            continue;
        HexName = Hex.HexWeapon(string(W.Class));
        if (HexName ~= string(W.Class))   // no HexedNET version (Shield Gun): keep it
            continue;
        i = Names.Length;
        Names[i] = HexName;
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
