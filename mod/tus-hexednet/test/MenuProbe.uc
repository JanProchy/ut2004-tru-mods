// Opens TAM's F7 menu on the netcode page and walks through its states for menu-shot.sh, which takes a picture
// after each MENUSHOT line. The page is in TUSNetSelect: this package is compiled against it.
class MenuProbe extends Mutator;

var int Steps;

simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(1.0, true);
}

// Numbers for the pictures: the player never shoots here.
function FakeShots()
{
    local NewNet_PRI P;
    local int i;

    foreach DynamicActors(class'TRUnet.NewNet_PRI', P)
        for (i = 0; i < 4; ++i)
        {
            P.Shots[i] = 40 + 100 * i;
            P.Hits[i] = 21 + 10 * i;
            P.Fixed[i] = 3;
            P.Unreg[i] = 1 + i;
            P.Cores[i] = 2 + i;
            P.Blocked[i] = 1;
        }
}

simulated function Timer()
{
    local PlayerController PC;
    local Menu_Menu3SPN Menu;
    local Menu_TabNetcode Tab;
    local NetPage Page;
    local NetChoice N;
    local int i;

    if (Level.NetMode != NM_Client)
    {
        FakeShots();
        return;
    }
    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.PlayerReplicationInfo == None)
        return;
    ++Steps;
    if (Steps == 2)   // FPS is measured with no menu open
        GUIController(PC.Player.GUIController).CloseAll(true);
    if (Steps == 6)
    {
        GUIController(PC.Player.GUIController).CloseAll(true);
        RePlayer(PC).Menu3SPN();
    }
    if (Steps == 31)
    {
        GUIController(PC.Player.GUIController).CloseAll(false);
        PC.ConsoleCommand("trunet");
    }
    if (Steps == 33)   // the core's own window
    {
        Log("MENUSHOT trunet");
        Flush();
    }
    if (Steps == 36)
    {
        Log("MENUDONE");
        Flush();
    }
    Menu = Menu_Menu3SPN(GUIController(PC.Player.GUIController).ActivePage);
    if (Menu == None)
        return;
    Tab = Menu_TabNetcode(Menu.MenuTabNetcode);
    if (Steps == 8)
        for (i = 0; i < Menu.Controls.Length; ++i)
            if (GUITabControl(Menu.Controls[i]) != None)
                GUITabControl(Menu.Controls[i]).ActivateTab(Tab.MyButton, true);
    for (i = 0; i < Tab.Controls.Length; ++i)
        if (NetPage(Tab.Controls[i]) != None)
            Page = NetPage(Tab.Controls[i]);
    if (Page == None)
    {
        Log("MENUPAGE missing");
        return;
    }
    N = Page.Choice();
    if (Steps == 16)
    {
        if (N.TickLow == 0)   // no pawn in this test, so nothing was measured
        {
            N.MeterSum = 100;
            N.TickSum = 23960;
            N.MoveSum = 11930;
            N.TickLow = 181.6;
        }
        Say("first", N, Page);
        for (i = 0; i < Len(Page.Report()); i += 800)   // the log cuts long lines
            Log("MENUREPORT" @ Repl(Repl(Mid(Page.Report(), i, 800), Chr(13), ""), Chr(10), " | "));
    }
    // The switch must change TAM's own setting, both ways
    if (Steps == 20)
    {
        Page.b_Enable.OnClick(Page.b_Enable);
        Say("off", N, Page);
    }
    if (Steps == 24)
    {
        Page.b_Enable.OnClick(Page.b_Enable);
        Say("on", N, Page);
    }
    if (Steps == 26)
    {
        Page.b_Row[2].OnClick(Page.b_Row[2]);
        Page.b_Copy.OnClick(Page.b_Copy);
        Log("MENUCLIPBOARD" @ Len(PC.PasteFromClipboard()) @ Len(Page.Report()));
        Say("clamp", N, Page);
    }
    if (Steps == 28)
    {
        Page.b_Bench.OnClick(Page.b_Bench);
        Log("MENULINK" @ PC.PasteFromClipboard());
    }
    if (Steps == 29)
    {
        Log("MENUMODE" @ RePRI(PC.PlayerReplicationInfo).NetcodeMode @ N.Active());
        GUIController(PC.Player.GUIController).CloseAll(false);
    }
}

simulated function Say(string Name, NetChoice N, NetPage Page)
{
    Log("MENUSTATE" @ Name @ "enabled="$class'RePlayer'.default.bEnableEnhancedNetCode @ "offered="$N.Offered
        @ "wanted="$N.WantedTitle() @ "gives="$N.Title(N.Resolve()) @ "active="$N.Active() @ "line="$Page.LineText @ "rates="$Page.RateText @ "warning="$Page.Warning);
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
