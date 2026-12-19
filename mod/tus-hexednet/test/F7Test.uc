class F7Test extends Mutator;
var int Steps;
simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(1,true);
}
simulated function Timer()
{
    local Controller C;
    local PlayerController PC;
    local Inventory I;
    local GUIController GUI;
    local Menu_Menu3SPN Page;
    local Menu_TabNetcode Tab;
    local moComboBox Box;
    local bool bHex;

    if(Level.NetMode==NM_Client)
    {
        PC = Level.GetLocalPlayerController();
        if (PC == None || PC.PlayerReplicationInfo == None) return;
        ++Steps;
        GUI = GUIController(PC.Player.GUIController);
        bHex = PC.PlayerReplicationInfo.PlayerName == "HexTest";
        Log("F7STEP" @ Steps @ GUI @ GUI.ActivePage @ bHex);
        if (Steps==2 || Steps==8 || Steps==21)
        {
            GUI.CloseAll(true);
            RePlayer(PC).Menu3SPN();
        }
        if (Steps==4 || Steps==10 || Steps==23)
        {
            Page = Menu_Menu3SPN(GUI.ActivePage);
            Tab = Menu_TabNetcode(Page.MenuTabNetcode);
            Box = Tab.CB_NetcodeMode;
            Log("F7BOX" @ Box.ItemCount() @ Box.GetIndex());
            if (Steps==4)
                Box.SetIndex(3 + int(bHex));
            if (Steps==23)
                Box.SetIndex(1);
            Log("F7CHANGED" @ Box.GetIndex());
            GUI.CloseAll(false);
        }
        if (Steps>13 && PC.Pawn!=None && PC.Pawn.Weapon!=None)
        {
            if (PC.Pawn.Weapon.InventoryGroup!=9)
                PC.SwitchWeapon(9);
            else if (Steps%2==0)
                PC.Pawn.Weapon.ClientStartFire(0);
        }
        return;
    }
    for (C=Level.ControllerList; C!=None; C=C.NextController)
    {
        if (AMPlayer(C)==None || C.PlayerReplicationInfo==None) continue;
        C.PlayerReplicationInfo.bReadyToPlay=true;
        if (C.Pawn==None) Level.Game.RestartPlayer(C);
        if (C.Pawn==None) continue;
        for (I=C.Pawn.Inventory; I!=None; I=I.Inventory)
            if (SniperRifle(I)!=None)
                Log("F7RESULT" @ C.PlayerReplicationInfo.PlayerName @ RePRI(C.PlayerReplicationInfo).NetcodeMode @ C.Pawn.Class @ I.Class @ Weapon(I).GetFireMode(0).Class);
    }
}
defaultproperties
{
    bAddToServerPackages=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
