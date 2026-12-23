// Runs on the server and on each headless client of test/host.sh.
class HostProbe extends Mutator;

var int Steps;
var bool bArcsDone;

simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(1, true);
}

simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Controller C;
    local Inventory I;
    local string S;
    local int Mode;
    local LinkedReplicationInfo L;

    ++Steps;
    if (Level.NetMode != NM_Client)
    {
        if (Steps % 8 != 0)
            return;
        if (!bArcsDone)
            CheckArcs();
        // Shock Combo cost of the TRUnet core and of stock, as the host set it for this map.
        Log("PROBE combo cost" @ class'TRUnet.NewNet_ShockProjectile'.default.ComboAmmoCost
            @ class'TRUnet.UTComp_ShockProjectile'.default.ComboAmmoCost @ class'XWeapons.ShockProjectile'.default.ComboAmmoCost);
        for (C = Level.ControllerList; C != None; C = C.NextController)
            if (PlayerController(C) != None && C.Pawn != None)
            {
                S = "";
                for (I = C.Pawn.Inventory; I != None; I = I.Inventory)
                    if (Weapon(I) != None)
                        S = S @ I.Class;
                Log("PROBE loadout" @ C.PlayerReplicationInfo.PlayerName @ C.Class @ C.Pawn.Class $ S);
                // A host's own shot counters (UTComp: Lightning Gun is the tenth), if it has any.
                for (L = C.PlayerReplicationInfo.CustomReplicationInfo; L != None; L = L.NextReplicationInfo)
                    if (L.GetPropertyText("NormalWepStatsPrim") != "")
                        Log("PROBE stats" @ C.PlayerReplicationInfo.PlayerName @ L.Class @ L.GetPropertyText("NormalWepStatsPrim"));
            }
        return;
    }
    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.PlayerReplicationInfo == None || PC.Player == None)
        return;
    GUI = GUIController(PC.Player.GUIController);
    if (PC.Pawn == None)
    {
        // Leave whatever menu the game type opened and ask to play.
        if (Steps % 3 == 0)
        {
            GUI.CloseAll(false);
            PC.ServerRestartPlayer();
            PC.Fire();
        }
        return;
    }
    if (Steps == 22)
        PC.ConsoleCommand("trunet");
    if (Steps == 23 && TruMenuPage(GUI.ActivePage) != None)
    {
        TruMenuPage(GUI.ActivePage).Refresh();
        Log("PROBE command" @ Repl(TruMenuPage(GUI.ActivePage).Text, TruMenuPage(GUI.ActivePage).lb_Text.Separator, " | "));
    }
    // Stays open for a few steps: SHOT=1 in host.sh takes pictures of this client.
    if (Steps == 27 && TruMenuPage(GUI.ActivePage) != None)
        GUI.CloseAll(false);
    if (PC.Pawn.Weapon == None)
        return;
    // Lightning Gun first, then Shock beams and cores in turn.
    if (Steps >= 24 && Steps % 4 == 0)
        Mode = 1;
    // By class: the Classic Sniper shares the Lightning Gun's key.
    if (Steps < 22 && SniperRifle(PC.Pawn.Weapon) == None)
        Take(PC, 'SniperRifle');
    else if (Steps >= 24 && ShockRifle(PC.Pawn.Weapon) == None)
        Take(PC, 'ShockRifle');
    else if (Steps % 2 == 0)
        PC.Pawn.Weapon.ClientStartFire(Mode);
    else
        PC.Pawn.Weapon.ClientStopFire(0);
}

// A shot that is moved ahead for lag must fly on along the arc of a stock launch: compare each arcing projectile
// launched 60 ms ahead with a launch of the stock weapon, at several pitches.
function CheckArcs()
{
    local Controller C;
    local Weapon AR, Flak, Bio, Link;
    local int i;
    local rotator R;

    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (PlayerController(C) != None && C.Pawn != None && C.Pawn.PhysicsVolume != None)
            break;
    if (C == None)
        return;
    bArcsDone = true;
    AR = Held(C.Pawn, class'TRUnet.NewNet_AssaultRifle');
    Flak = Held(C.Pawn, class'TRUnet.NewNet_FlakCannon');
    Bio = Held(C.Pawn, class'TRUnet.NewNet_BioRifle');
    Link = Held(C.Pawn, class'TRUnet.NewNet_LinkGun');
    for (i = -1; i < 4; i++)
    {
        R.Pitch = i * 4096;
        Arc(C.Pawn, AR, class'XWeapons.AssaultRifle', 1, R, C.Pawn.PhysicsVolume.Gravity, 0.06, "ar-alt");
        Arc(C.Pawn, Flak, class'XWeapons.FlakCannon', 1, R, C.Pawn.PhysicsVolume.Gravity, 0.06, "flak-alt");
        Arc(C.Pawn, Bio, class'XWeapons.BioRifle', 0, R, C.Pawn.PhysicsVolume.Gravity, 0.06, "bio");
        Arc(C.Pawn, Bio, class'XWeapons.BioRifle', 1, R, C.Pawn.PhysicsVolume.Gravity, 0.06, "bio-charged");
        // Link bolts speed up by 3000 and are moved one step of 20.1 ms further
        Arc(C.Pawn, Link, class'XWeapons.LinkGun', 0, R, vect(0,0,0), 0.0801, "link");
    }
}

// The pawn's own weapon of this class, or a new one
function Weapon Held(Pawn P, class<Weapon> Kind)
{
    local Weapon W;

    W = Weapon(P.FindInventoryType(Kind));
    if (W == None)
    {
        W = Spawn(Kind, P);
        W.GiveTo(P);
    }
    return W;
}

// A: acceleration in flight (the Link's follows its aim), DT: how far the shot is moved ahead for 60 ms of lag
function Arc(Pawn P, Weapon W, class<Weapon> StockKind, int Mode, rotator R, vector A, float DT, string Label)
{
    local vector Start, V0, V1, P1, X, Y, Z;
    local ProjectileFire F;
    local Weapon Stock;
    local Projectile Proj;

    F = ProjectileFire(W.GetFireMode(Mode));
    // Upwards and level from above the player's head; the yaw is the view's, where the player looks
    R.Yaw = P.GetViewRotation().Yaw;
    GetAxes(R, X, Y, Z);
    Start = P.Location + vect(0,0,60) + 40 * X;
    F.SetPropertyText("bUseEnhancedNetCode", "True");
    if (Label == "link")
        A = 3000 * X;

    // The launch to compare with is the stock weapon's
    Stock = Spawn(StockKind, P);
    Stock.Instigator = P;
    Stock.GetFireMode(Mode).Instigator = P;
    Stock.GetFireMode(Mode).SetPropertyText("GoopLoad", "5");
    Proj = ProjectileFire(Stock.GetFireMode(Mode)).SpawnProjectile(Start, R);
    if (Proj == None || Proj.bDeleteMe)
    {
        Log("PROBE arc" @ Label @ R.Pitch @ "blocked");
        return;
    }
    V0 = Proj.Velocity;
    Proj.Destroy();
    Stock.Destroy();

    F.SetPropertyText("GoopLoad", "5");
    F.SetPropertyText("PingDT", "0.06");
    Proj = F.SpawnProjectile(Start, R);
    if (Proj == None || Proj.bDeleteMe)
    {
        Log("PROBE arc" @ Label @ R.Pitch @ "blocked");
        return;
    }
    V1 = Proj.Velocity;
    P1 = Proj.Location;
    Proj.Destroy();
    Log("PROBE arc" @ Label @ R.Pitch @ "dv" @ VSize(V1 - (V0 + A * DT)) @ "dp" @ VSize(P1 - (Start + V0 * DT + 0.5 * Square(DT) * A))
        @ "v0" @ V0 @ "v1" @ V1);
}

simulated function Take(PlayerController PC, name Kind)
{
    local Inventory I;

    for (I = PC.Pawn.Inventory; I != None; I = I.Inventory)
        if (I.IsA(Kind))
        {
            PC.GetWeapon(class<Weapon>(I.Class));
            return;
        }
}

defaultproperties
{
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
