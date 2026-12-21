// Career looks: the player "Look" gets TAM's counters above every threshold and goes through the
// Shock Rifle, Lightning Gun, Bio Rifle and Shield Gun, in first and in third person. A player "Cam"
// (spectator) follows "Look" from behind. Both clients log what they draw (LOOKC), the server logs the
// attachments it spawned (LOOKS).
class LookProbe extends Mutator;

var int Steps, Phase, Want;
var float NextStep;
var Actor Seen[64];
var int NextSeen;

function SetCounters(Controller C)
{
    local RePRI PRI;

    PRI = RePRI(C.PlayerReplicationInfo);
    if (PRI == None)
        return;
    PRI.TotalShockCombos = 600;
    PRI.TotalHeadShots = 1200;
    PRI.TotalBioKills = 150;
    PRI.TotalShieldKills = 60;
}

function MakeCombo(Pawn Shooter)
{
    local Weapon Rifle;
    local ShockProjectile Core;

    Rifle = Weapon(Shooter.FindInventoryType(class'ShockRifle'));
    if (Rifle == None || ProjectileFire(Rifle.GetFireMode(1)) == None)
        return;
    Core = ShockProjectile(Rifle.Spawn(ProjectileFire(Rifle.GetFireMode(1)).ProjectileClass,
        Shooter,, Shooter.Location + 200 * vector(Shooter.Controller.Rotation) + vect(0,0,40)));
    if (Core == None)
        return;
    Core.Instigator = Shooter;
    Core.ComboDamage = 0;
    Log("LOOKS combo" @ Core.Class);
    Core.TakeDamage(45, Shooter, Core.Location, vect(0,0,0), class'DamTypeShockBeam');
}

function Timer()
{
    local Controller C;
    local Inventory I;
    local ShockCombo SC;

    ++Steps;
    for (C = Level.ControllerList; C != None; C = C.NextController)
    {
        if (C.PlayerReplicationInfo == None)
            continue;
        if (C.PlayerReplicationInfo.PlayerName != "Look")
        {
            if (Bot(C) != None)
                C.bGodMode = true;
            continue;
        }
        SetCounters(C);
        C.bGodMode = true;
        C.PlayerReplicationInfo.bReadyToPlay = true;
        if (C.Pawn == None)
            Level.Game.RestartPlayer(C);
        if (C.Pawn == None)
            continue;
        if (Steps % 5 == 0)
            for (I = C.Pawn.Inventory; I != None; I = I.Inventory)
                if (Weapon(I) != None && Weapon(I).ThirdPersonActor != None)
                    Log("LOOKS attach" @ I.Class @ Weapon(I).ThirdPersonActor.Class);
        if (C.Pawn.Weapon != None && ShockRifle(C.Pawn.Weapon) != None && Steps % 4 == 0)
            MakeCombo(C.Pawn);
    }
    foreach DynamicActors(class'ShockCombo', SC)
        Log("LOOKS combo actor" @ SC.Class);
}

simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(1, true);
}

simulated function string Skin(Actor A)
{
    if (A.Skins.Length == 0)
        return "none";
    return string(A.Skins[0]);
}

simulated function ClientLog(PlayerController PC)
{
    local Actor A;
    local ShockProjectile Core;

    if (PC.Pawn != None && PC.Pawn.Weapon != None)
        Log("LOOKC weapon" @ PC.Pawn.Weapon.Class @ Skin(PC.Pawn.Weapon) @ PC.Pawn.Weapon.HighDetailOverlay);
    foreach DynamicActors(class'Actor', A)
    {
        Core = ShockProjectile(A);
        if (Core != None && Core.ShockBallEffect != None)
            Log("LOOKC core" @ A.Class @ Core.ShockBallEffect.Class);
        else if (BioGlob(A) != None || NewLightningBolt(A) != None || ShockBeamEffect(A) != None
            || WeaponAttachment(A) != None || ShockCombo(A) != None)
            Log("LOOKC" @ A.Class @ Skin(A) @ A.Instigator);
    }
}

// What the client spawns for itself lives for a moment: log each one once, a frame after it appeared
simulated function LogLocal()
{
    local Actor A;
    local int i;
    local string S;

    foreach DynamicActors(class'Actor', A)
    {
        if (A.Role != ROLE_Authority || !(A.IsA('NewNet_Client_ShockBeamEffect') || A.IsA('NewNet_Fake_ShockProjectile')
            || A.IsA('NewNet_Fake_BioGlob') || A.IsA('NewNet_Client_LightningBolt')))
            continue;
        for (i = 0; i < ArrayCount(Seen); ++i)
            if (Seen[i] == A)
                break;
        if (i < ArrayCount(Seen))
            continue;
        Seen[NextSeen] = A;
        NextSeen = (NextSeen + 1) % ArrayCount(Seen);
        S = "LOOKC own" @ A.Class @ Skin(A);
        if (ShockProjectile(A) != None && ShockProjectile(A).ShockBallEffect != None)
            S = S @ ShockProjectile(A).ShockBallEffect.Class;
        Log(S);
    }
}

simulated function Tick(float DT)
{
    local PlayerController PC;
    local Weapon W;
    local int k;

    if (Level.NetMode != NM_Client)
        return;
    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.PlayerReplicationInfo == None)
        return;
    LogLocal();
    if (Level.TimeSeconds < NextStep)
        return;
    NextStep = Level.TimeSeconds + 1;
    ++Steps;
    ClientLog(PC);
    // TAM opens its info page on joining: keep the view free
    if (GUIController(PC.Player.GUIController) != None && GUIController(PC.Player.GUIController).ActivePage != None)
        GUIController(PC.Player.GUIController).CloseAll(false);
    if (PC.PlayerReplicationInfo.PlayerName == "Cam")
    {
        // Follow "Look" from behind
        if (PC.ViewTarget == None || Pawn(PC.ViewTarget) == None
            || Pawn(PC.ViewTarget).PlayerReplicationInfo == None
            || Pawn(PC.ViewTarget).PlayerReplicationInfo.PlayerName != "Look")
            PC.ServerViewNextPlayer();
        PC.ClientSetBehindView(true);
        return;
    }
    if (PC.Pawn == None || PC.PlayerReplicationInfo.PlayerName != "Look")
        return;
    // 1st person for 7 s per weapon, then 3rd person: Shock, LG, Bio, Shield, from second 8
    Phase = (Steps - 8) / 7;
    if (Steps < 8 || Phase > 7)
        return;
    PC.ClientSetBehindView(Phase >= 4);
    switch (Phase % 4)
    {
        case 0: Want = 4; break;
        case 1: Want = 9; break;
        case 2: Want = 3; break;
        case 3: Want = 1; break;
    }
    if (PC.Pawn.Weapon == None || PC.Pawn.Weapon.InventoryGroup != Want)
    {
        PC.SwitchWeapon(Want);
        return;
    }
    W = PC.Pawn.Weapon;
    k = (Steps - 8) % 7;
    if (Want == 1)
    {
        // Hold the shield up
        if (k == 1)
            W.ClientStartFire(1);
        return;
    }
    if (Want == 3 && k >= 3)
    {
        // A charged glob
        if (k == 3)
        {
            W.ClientStopFire(0);
            W.ClientStartFire(1);
        }
        if (k == 5)
            W.ClientStopFire(1);
        return;
    }
    W.ClientStopFire(0);
    W.ClientStopFire(1);
    if (Want == 4 && Steps % 2 == 1)
        W.ClientStartFire(1);
    else
        W.ClientStartFire(0);
}

defaultproperties
{
    bAddToServerPackages=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
