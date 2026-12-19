// Adds HexedNET to TUS TAM as a fifth mode in its menu (F7 > NetCodeSettings).
// The server tracks every pawn for both netcodes. Only the weapons a player
// spawns with decide which netcode handles that player's shots.
class MutTUSChoice extends MutHexedNET config(TUSHexedNET);

function bool MutatorIsAllowed()
{
    if (!Super.MutatorIsAllowed())
        return false;
    // TUS weapons need EnableNewNet=True, and ChoicePawn extends TAM's pawn.
    if (string(Level.Game.Class) != "TAMv45_Alpha.ReTAM"
        || !(Level.Game.GetPropertyText("EnableNewNet") ~= "True"))
    {
        Log("Needs TAMv45_Alpha.ReTAM with EnableNewNet=True. Not started.", 'TUSChoice');
        return false;
    }
    return true;
}

event PostBeginPlay()
{
    Super.PostBeginPlay();
    if (bDeleteMe || bPendingDelete)
        return;
    AddToPackageMap("TUSHexedNET");
    Level.Game.DefaultPlayerClassName = string(class'ChoicePawn');
    Log("TUSHexedNET is selectable in the netcode menu, spike tolerance" @ PingSpikeTolerance, 'TUSChoice');
}

function bool CheckReplacement(Actor Other, out byte bSuperRelevant)
{
    local NetChoice Choice;

    if (AMPlayer(Other) != None)
    {
        Choice = Spawn(class'NetChoice', Other);
        if (Choice != None)
            Choice.PlayerOwner = PlayerController(Other);
    }
    return Super.CheckReplacement(Other, bSuperRelevant);
}

function NotifyLogout(Controller Exiting)
{
    local NetChoice Choice;

    Choice = FindChoice(Exiting);
    if (Choice != None)
        Choice.Destroy();
    Super.NotifyLogout(Exiting);
}

function NetChoice FindChoice(Controller C)
{
    local NetChoice Choice;

    foreach DynamicActors(class'NetChoice', Choice)
        if (Choice.Owner == C)
            return Choice;
    return None;
}

// HexedNET would replace the weapons of every player. Leave that to ChoicePawn.
function string GetInventoryClassOverride(string InventoryClassName)
{
    return Super(Mutator).GetInventoryClassOverride(InventoryClassName);
}

// The same for the other places HexedNET swaps weapons for everyone: other mutators'
// default weapon, weapon bases, pickups and lockers stay as the map and TAM have them.
function ApplyClassOverridesToMutator(Mutator M);
function ApplyClassOverridesToWeaponBase(xWeaponBase B);
function ApplyClassOverridesToWeaponPickup(WeaponPickup P);
function ApplyClassOverridesToWeaponLocker(WeaponLocker L);

// The HexedNET weapon for a weapon class name, or the name unchanged when HexedNET has none.
function string HexWeapon(string InventoryClassName)
{
    local class<Weapon> W;
    local string Direct;
    local int i;

    Direct = Super.GetInventoryClassOverride(InventoryClassName);
    if (!(Direct ~= InventoryClassName))
        return Direct;
    // TAM hands out its own subclasses of the stock weapons (NewNet_*): match those by parent class.
    W = class<Weapon>(DynamicLoadObject(InventoryClassName, class'Class', true));
    if (W == None)
        return InventoryClassName;
    // Backwards: a derived target (SuperShockRifle) comes after its parent (ShockRifle) in the list.
    for (i = ClassOverrides.Length - 1; i >= 0; --i)
        if (ClassOverrides[i].NETClass != None && ClassIsChildOf(W, ClassOverrides[i].TargetClass))
        {
            if (!ClassIsChildOf(W, ClassOverrides[i].NETClass) && IsWeaponEnabled(ClassOverrides[i].TargetClass))
                return string(ClassOverrides[i].NETClass);
            break;
        }
    return InventoryClassName;
}

defaultproperties
{
    FriendlyName="TUSHexedNET"
    Description="Adds HexedNET to the netcode modes of the TUS TAM menu."
    // Values of the MiA server, the HexedNET setup measured in NetBench.
    MaxCollisionCheckRate=200
    PingSpikeTolerance=45
}
