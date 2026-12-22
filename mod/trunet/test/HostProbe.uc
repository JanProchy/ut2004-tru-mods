// Runs on the server and on each headless client of test/host.sh.
class HostProbe extends Mutator;

var int Steps;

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
