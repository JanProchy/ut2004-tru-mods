// Opens TAM's F7 menu on the netcode page and leaves it open for a picture (menu-shot.sh).
class MenuProbe extends Mutator;

var int Steps;

simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    if (Level.NetMode == NM_Client)
        SetTimer(1.0, true);
}

simulated function Timer()
{
    local PlayerController PC;
    local Menu_Menu3SPN Page;
    local Menu_TabNetcode Tab;
    local int i;

    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.PlayerReplicationInfo == None)
        return;
    ++Steps;
    if (Steps == 6)
    {
        GUIController(PC.Player.GUIController).CloseAll(true);
        RePlayer(PC).Menu3SPN();
    }
    Page = Menu_Menu3SPN(GUIController(PC.Player.GUIController).ActivePage);
    if (Page == None)
        return;
    Tab = Menu_TabNetcode(Page.MenuTabNetcode);
    if (Steps == 8)
        for (i = 0; i < Page.Controls.Length; ++i)
            if (GUITabControl(Page.Controls[i]) != None)
                GUITabControl(Page.Controls[i]).ActivateTab(Tab.MyButton, true);
    if (Steps == 14)
    {
        for (i = 0; i < Tab.Controls.Length; ++i)
            Log("MENUCONTROL" @ Tab.Controls[i].Class @ Tab.Controls[i].WinLeft @ Tab.Controls[i].WinTop
                @ Tab.Controls[i].WinWidth @ Tab.Controls[i].WinHeight);
        // A click on the moved switch must still change TAM's own setting, both ways.
        for (i = 0; i < 2; ++i)
        {
            Page.DamageTab.Netcodeenable.Checked(!Page.DamageTab.Netcodeenable.IsChecked());
            Log("MENUSWITCH" @ Page.DamageTab.Netcodeenable.MenuOwner.Class @ Page.DamageTab.Netcodeenable.IsChecked()
                @ class'RePlayer'.default.bEnableEnhancedNetCode);
        }
    }
}

defaultproperties
{
    bAddToServerPackages=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
