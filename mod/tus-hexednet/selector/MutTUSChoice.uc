// The server tracks every pawn for all netcodes. Only the weapons a player
// spawns with decide which netcode handles that player's shots.
class MutTUSChoice extends MutHexedNET config(TUSHexedNET);

var TruHistory History;
// The netcodes players can choose, comma separated: TRUnet, HexedNET, Legacy, Softmax, Clamp, Clamp Ultra.
// Empty: all. A player whose choice is missing plays with the TAM mode saved in the own settings, else Legacy.
var config string Netcodes;
var config bool bLimitGroundHeadHeight;
var config float GroundHeadDrop;
var config float WalkClaimZone;
var config bool bPreserveCoreLead;
// TRUnet 1.10, see TUSHexedNET.ini
var config bool bLiftRiders, bExactStamp, bPushedFireStartGrace, bClientLinkBeamHits, bLocalLinkBeam, bHideComboedCore;
// Server auto-release check of a TRUnet player's Shield Gun, seconds. UTComp runs 0.05 with its
// enhanced netcode; 0 keeps TAM's (stock 0.15).
var config float TruShieldAutoFireTestFreq;
// Cores a Shock Combo costs, for every netcode TAM's own included. 0 keeps TAM's (2; stock 3).
var config int ShockComboCost;
// TAM's own cost, kept before ShockComboCost overwrites it: class defaults outlive a map change.
var int TAMComboCost;
var int NextSession;
var int Rewinds;   // moments the current HexedNET shot was tried at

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
    AddToPackageMap(string(class'TRUnet.TruHistory'.Outer.Name));
    History = Spawn(class'TruHistory');
    if (History == None)
    {
        Log("Cannot start TRUnet history", 'TUSChoice');
        Destroy();
        return;
    }
    History.bLimitGroundHeadHeight = bLimitGroundHeadHeight;
    History.GroundHeadDrop = GroundHeadDrop;
    History.WalkClaimZone = WalkClaimZone;
    History.bPreserveCoreLead = bPreserveCoreLead;
    History.bLiftRiders = bLiftRiders;
    History.bExactStamp = bExactStamp;
    History.bPushedFireStartGrace = bPushedFireStartGrace;
    History.OnRecentPush = RecentPush;
    History.ServerInfo.bClientLinkBeamHits = bClientLinkBeamHits;
    History.ServerInfo.bLocalLinkBeam = bLocalLinkBeam;
    History.ServerInfo.bHideComboedCore = bHideComboedCore;
    // TUS career looks (gold Shock, white Bio ...) on TRUnet's weapons; the history replicates it
    History.Look = class'TUSLook';
    OnWeaponFired = RecordShot;
    OnShockCombo = RecordCombo;
    History.OnWeaponFired = RecordShot;
    History.OnShockCombo = RecordCombo;
    History.bTestLog = bLogReconciliation;
    MatchTAMWeapons();
    Log("TUSNET start build="$class'TruHistory'.static.VersionText()$" map="$Level.Title$" game="$Level.Game.Class
        $" headLimit="$bLimitGroundHeadHeight$" headDrop="$GroundHeadDrop$" claimZone="$WalkClaimZone$" hexSearchMs="$CSCTemporalTolerance$" hexLimitMs="$LagCompensationLimit$" hexHeads="$bHistoricalHeadshots$" collisionHz="$MaxCollisionCheckRate
        $" coreLead="$bPreserveCoreLead$" lifts="$bLiftRiders$" exactStamp="$bExactStamp$" pushGrace="$bPushedFireStartGrace$" linkAim="$bClientLinkBeamHits
        $" localBeam="$bLocalLinkBeam$" comboHide="$bHideComboedCore$" shieldTest="$TruShieldAutoFireTestFreq$" diagnostics="$bLogReconciliation);
    Level.Game.DefaultPlayerClassName = string(class'ChoicePawn');
    Level.Game.PlayerControllerClassName = string(class'ChoicePlayer');
    Level.Game.PlayerControllerClass = class'ChoicePlayer';
    Log("TUSHexedNET and TRUnet are selectable, HexedNET time search" @ CSCTemporalTolerance @ "ms", 'TUSChoice');
}

// Gameplay values in which TAM's weapons differ from stock, copied to the other netcodes' weapons
// so every netcode plays the same. A Shock Combo costs 2 cores in TAM, 3 in stock; ShockComboCost
// sets another cost for all of them, TAM's own netcode included.
// Server only: combo ammo is taken on the server and replicated.
function MatchTAMWeapons()
{
    local int Cost;

    if (default.TAMComboCost == 0)
        default.TAMComboCost = class'TAMv45_Alpha.NewNet_ShockProjectile'.default.ComboAmmoCost;
    Cost = default.TAMComboCost;
    if (ShockComboCost > 0)
        Cost = ShockComboCost;
    class'TAMv45_Alpha.NewNet_ShockProjectile'.default.ComboAmmoCost = Cost;
    class'TRUnet.UTComp_ShockProjectile'.static.SetComboCost(Cost);
    class'TUSHexedNET.HxNet_ShockProjectile'.default.ComboAmmoCost = Cost;
    class'TUSHexedNET.HxNet_ShockProjectilePredicted'.default.ComboAmmoCost = Cost;
    Log("TUSNET comboAmmoCost="$Cost, 'TUSChoice');
}

function bool RecentPush(Pawn P, out float Start, out float Last, out float Speed)
{
    local ChoicePawn C;

    C = ChoicePawn(P);
    if (C == None || C.PushSpeed == 0)
        return false;
    Start = C.PushStart;
    Last = C.PushLast;
    Speed = C.PushSpeed;
    return true;
}

function RecordShot(Weapon W, int Mode, int Amount)
{
    class'WeaponStats'.static.Record(W, Mode, Amount);
}

function RecordCombo(Pawn Shooter, Pawn CoreOwner)
{
    class'WeaponStats'.static.Combo(Shooter, CoreOwner);
}

function Rewind(float CompensationTime)
{
    ++Rewinds;
    Super.Rewind(CompensationTime);
}

// Every HexedNET hitscan shot that comes with the client's own result passes here once.
function Actor ReconTrace(Weapon Weapon, out Vector HitLocation, out Vector HitNormal, Vector End, Vector Start,
    float CompensationTime, Actor Expected, optional out Vector PastLocation)
{
    local Actor Hit;

    Rewinds = 0;
    Hit = Super.ReconTrace(Weapon, HitLocation, HitNormal, End, Start, CompensationTime, Expected, PastLocation);
    RecordHexShot(Weapon, Hit, Expected, Rewinds > 1);
    return Hit;
}

// The verdicts of NewNet_PRI for a HexedNET shot. HexedNET searches other moments only when the two sides disagree
// about a player or a core, so a shot with a search that ends in agreement was fixed or taken back by it.
function RecordHexShot(Weapon W, Actor Hit, Actor Saw, bool bSearched)
{
    local NewNet_PRI Stats;
    local string Res;
    local int Gun;
    local bool bSaw, bHit;

    if (W == None || W.Instigator == None)
        return;
    if (ShockRifle(W) != None)
        Gun = 3;
    else if (SniperRifle(W) != None || ClassicSniperRifle(W) != None)
        Gun = 2;
    else
        return;
    Stats = class'TRUnet.NewNet_PRI'.static.Find(W.Instigator.PlayerReplicationInfo);
    if (Stats == None)
        return;
    bSaw = xPawn(Saw) != None || Vehicle(Saw) != None;
    bHit = xPawn(Hit) != None || Vehicle(Hit) != None;
    // A beam at a core is no shot at a player, nor is one at a body (see NewNet_PRI.RecordBeam)
    if ((Gun == 3 && !bSaw && (ShockProjectile(Saw) != None || ShockProjectile(Hit) != None))
        || (bSaw && Pawn(Saw).Health <= 0))
        return;
    if (bSaw && Hit != Saw)
        Res = "UNREG";
    else if (bSaw && bSearched)
        Res = "FIX";
    else if (bSaw)
        Res = "HIT";
    else if (bHit)
        Res = "GHOST";
    else if (ShockProjectile(Saw) != None || ShockProjectile(Hit) != None)
        Res = "CORE";
    else if (Gun == 2 && (Projectile(Saw) != None || Projectile(Hit) != None))
        Res = "BLOCK";
    else if (bSearched)
        Res = "REV";
    else
        Res = "MISS";
    Stats.Record(Gun, Res, false, W.Instigator, Pawn(Saw));
    if (bLogReconciliation)
        Log("TUSNET hexshot t="$Level.TimeSeconds$" pid="$W.Instigator.PlayerReplicationInfo.PlayerID$" gun="$W.Class.Name
            $" res="$Res$" saw="$Saw$" final="$Hit$" tries="$Rewinds);
}

function ModifyPlayer(Pawn Other)
{
    Super.ModifyPlayer(Other);
    if (ChoicePawn(Other) != None)
        class'WeaponStats'.static.RegisterDamageTypes(AwardPRI(Other.PlayerReplicationInfo));
    if (History != None && xPawn(Other) != None)
    {
        History.SpawnCollisionCopy(Other);
        History.RemoveOldPawns();
    }
}

// Netcodes as the bits of NetChoice.Offered. An empty or useless list offers everything.
function byte OfferedBits()
{
    local array<string> Names;
    local int i, Index, Bits;

    Split(Netcodes, ",", Names);
    for (i = 0; i < Names.Length; ++i)
    {
        while (Left(Names[i], 1) == " ")
            Names[i] = Mid(Names[i], 1);
        while (Right(Names[i], 1) == " ")
            Names[i] = Left(Names[i], Len(Names[i]) - 1);
        Index = class'NetChoice'.static.IndexOf(Names[i]);
        if (Index >= 0)
            Bits = Bits | (1 << Index);
        else if (Names[i] != "")
            Log("Netcodes: unknown name" @ Names[i], 'TUSChoice');
    }
    if (Bits == 0)
        Bits = 63;
    return Bits;
}

function bool CheckReplacement(Actor Other, out byte bSuperRelevant)
{
    local NetChoice Choice;
    local LinkedReplicationInfo Ping;
    local PlayerReplicationInfo PRI;

    PRI = PlayerReplicationInfo(Other);
    if (PRI != None && AMPlayer(PRI.Owner) != None)
    {
        Ping = Spawn(class'TRUnet.NewNet_PRI', PRI.Owner);
        if (Ping != None)
        {
            NewNet_PRI(Ping).HostNetcode = class'NetChoice'.static.Title(4);
            Ping.NextReplicationInfo = PRI.CustomReplicationInfo;
            PRI.CustomReplicationInfo = Ping;
        }
    }
    if (AMPlayer(Other) != None)
    {
        Choice = Spawn(class'NetChoice', Other);
        if (Choice != None)
        {
            Choice.PlayerOwner = PlayerController(Other);
            Choice.Offered = OfferedBits();
            if (bLogReconciliation)
                Choice.StartDiagnostics(++NextSession);
        }
        else
            Log("TUSNET failed to create selector for "$Other);
    }
    return Super.CheckReplacement(Other, bSuperRelevant);
}

function NotifyLogout(Controller Exiting)
{
    local NetChoice Choice;

    Choice = FindChoice(Exiting);
    if (Choice != None)
    {
        if (bLogReconciliation)
            Choice.LogState("logout");
        TakeRecord(Choice);
        Choice.Destroy();
    }
    Super.NotifyLogout(Exiting);
}

// Once per player and map: when the player leaves or the map changes.
function TakeRecord(NetChoice Choice)
{
    local string Netcode, PlayerName;

    Netcode = Choice.PlayedTitle();
    if (Netcode == "")
        return;
    if (Choice.PlayerOwner.PlayerReplicationInfo != None)
        PlayerName = Choice.PlayerOwner.PlayerReplicationInfo.PlayerName;
    Log("TUSNET netcode id="$Choice.PlayerID$" netcode="$Netcode$" name="$PlayerName);
    class'NetRecord'.static.Write(Choice.PlayerID, Netcode,
        Level.Year $ "-" $ Right("0" $ Level.Month, 2) $ "-" $ Right("0" $ Level.Day, 2));
    Choice.bPlayed = false;
}

function ServerTraveling(string URL, bool bItems)
{
    local NetChoice Choice;

    foreach DynamicActors(class'NetChoice', Choice)
        TakeRecord(Choice);
    Super.ServerTraveling(URL, bItems);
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

function string TruWeapon(string Original)
{
    local class<Weapon> W;

    W = class<Weapon>(DynamicLoadObject(Original, class'Class', true));
    if (W == None)
        return Original;
    if (ClassIsChildOf(W, class'SuperShockRifle')) return string(class'TRUnet.NewNet_SuperShockRifle');
    if (ClassIsChildOf(W, class'ShockRifle')) return string(class'TRUnet.NewNet_ShockRifle');
    if (ClassIsChildOf(W, class'ClassicSniperRifle')) return string(class'TRUnet.NewNet_ClassicSniperRifle');
    if (ClassIsChildOf(W, class'SniperRifle')) return string(class'TRUnet.NewNet_SniperRifle');
    if (ClassIsChildOf(W, class'RocketLauncher')) return string(class'TRUnet.NewNet_RocketLauncher');
    if (ClassIsChildOf(W, class'FlakCannon')) return string(class'TRUnet.NewNet_FlakCannon');
    if (ClassIsChildOf(W, class'LinkGun')) return string(class'TRUnet.NewNet_LinkGun');
    if (ClassIsChildOf(W, class'MiniGun')) return string(class'TRUnet.NewNet_MiniGun');
    if (ClassIsChildOf(W, class'BioRifle')) return string(class'TRUnet.NewNet_BioRifle');
    if (ClassIsChildOf(W, class'AssaultRifle')) return string(class'TRUnet.NewNet_AssaultRifle');
    return Original;
}

defaultproperties
{
    FriendlyName="TUS Netcode Selector"
    Description="Adds HexedNET and TRUnet to the TUS TAM menu."
    bPreserveCoreLead=True
    bLiftRiders=True
    bExactStamp=True
    // The MiA server's settings, supplied with its build of 22 December 2026 and measured in NetBench as MiAHexedNET.
    // The same values as tools/netbench/netcodes/HexedNET__mia.ini.
    PingFrequency=4.0
    LagCompensationLimit=200
    ProjectileCompensationLimit=75
    MaxCollisionCheckRate=200
    bForceStartFireRPCs=True
    ForceStartFireThreshold=0.2
    BASLocationTolerance=32
    BASAngleTolerance=-0.5
    BASTemporalTolerance=40
    bClientSideCollisions=True
    CSCSpatialTolerance=3.0
    CSCTemporalTolerance=20
    bRubberbandingFix=False
    bLinkMeshes=True
    bCylinderRelativeHeadshots=True
    bHistoricalHeadshots=True
    bNotifyRejectedHits=False
    RejectedHitNoticeInterval=3.0
}
