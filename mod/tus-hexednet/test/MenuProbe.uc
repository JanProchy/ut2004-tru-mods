// Opens TAM's F7 menu on its netcode tab, picks from the list and opens F3, for menu-shot.sh, which takes a
// picture after each MENUSHOT line.
class MenuProbe extends Mutator;

var int Steps;

simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(1.0, true);
}

// A pawn for everybody, and one shot of each weapon in the statistics.
function FakeShots()
{
    local Controller C;
    local Inventory I;

    for (C = Level.ControllerList; C != None; C = C.NextController)
    {
        if (AMPlayer(C) == None || C.PlayerReplicationInfo == None)
            continue;
        C.PlayerReplicationInfo.bReadyToPlay = true;
        if (C.Pawn == None)
            Level.Game.RestartPlayer(C);
        if (C.Pawn == None)
            continue;
        for (I = C.Pawn.Inventory; I != None; I = I.Inventory)
            if (Weapon(I) != None)
                class'WeaponStats'.static.Record(Weapon(I), 0, 1);
    }
}

simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Menu_Menu3SPN Menu;
    local Menu_TabNetcode Tab;
    local int i;

    if (Level.NetMode != NM_Client)
    {
        FakeShots();
        return;
    }
    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.PlayerReplicationInfo == None)
        return;
    GUI = GUIController(PC.Player.GUIController);
    ++Steps;
    if (Steps == 6)
    {
        GUI.CloseAll(true);
        RePlayer(PC).Menu3SPN();
    }
    Menu = Menu_Menu3SPN(GUI.ActivePage);
    if (Menu != None)
    {
        Tab = Menu_TabNetcode(Menu.MenuTabNetcode);
        if (Steps == 8)
            for (i = 0; i < Menu.Controls.Length; ++i)
                if (GUITabControl(Menu.Controls[i]) != None)
                    GUITabControl(Menu.Controls[i]).ActivateTab(Tab.MyButton, true);
        if (Steps == 10)
            Say("first", Tab);
        if (Steps == 13)
            Tab.CB_NetcodeMode.MyComboBox.ShowListBox(Tab.CB_NetcodeMode.MyComboBox);
        if (Steps == 14)
            Say("list", Tab);
        if (Steps == 17)
        {
            Tab.CB_NetcodeMode.MyComboBox.HideListBox();
            Tab.CB_NetcodeMode.SetIndex(2);
            Say("clamp", Tab);
        }
        if (Steps == 20)
            GUI.CloseAll(false);
    }
    if (Steps == 21)
    {
        Log("MENUMODE" @ RePRI(PC.PlayerReplicationInfo).NetcodeMode @ class'NetChoice'.static.WantedTitle());
        RePlayer(PC).Statistics_ServerRequest_Update();
        PC.MyHUD.bShowLocalStats = true;
    }
    if (Steps > 21)   // TAM opens F7 by itself for a new player
        GUI.CloseAll(true);
    if (Steps == 24)
        Say("f3", None);
    if (Steps == 27)
    {
        Log("MENUDONE");
        Flush();
    }
}

simulated function Say(string Name, Menu_TabNetcode Tab)
{
    local int i;
    local string S;

    if (Tab != None)
    {
        for (i = 0; i < Tab.CB_NetcodeMode.ItemCount(); ++i)
            S = S $ Tab.CB_NetcodeMode.GetItem(i) $ ", ";
        Log("MENUSTATE" @ Name @ "shown="$Tab.CB_NetcodeMode.GetText() @ "wanted="$class'NetChoice'.static.WantedTitle() @ "list="$S);
    }
    Log("MENUSHOT" @ Name);
    Flush();
}

// The game writes its log in blocks: push the line out, menu-shot.sh waits for it.
simulated function Flush()
{
    local string S;
    local int i;

    for (i = 0; i < 40; ++i)
        S = S $ "....................";
    for (i = 0; i < 16; ++i)
        Log("MENUPAD" @ S);
}

defaultproperties
{
    bAddToServerPackages=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
