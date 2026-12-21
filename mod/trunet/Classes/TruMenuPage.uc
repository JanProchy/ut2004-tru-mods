// Opened with the console command "trunet": version, link and the owner's Lightning Gun verdicts.
class TruMenuPage extends FloatingWindow;

var automated GUISectionBackground sb_Main;
var automated GUIScrollTextBox lb_Text;
var string Text;

function InitComponent(GUIController MyController, GUIComponent MyOwner)
{
    Super.InitComponent(MyController, MyOwner);
    sb_Main.ManageComponent(lb_Text);
    Refresh();
    SetTimer(1.0, true);
}

event Timer()
{
    Refresh();
}

// Only weapons of this package use TRUnet. A game type may give some players others.
function bool UsesTRUnet(PlayerController PC)
{
    local Inventory I;

    if (PC.Pawn == None)
        return false;
    for (I = PC.Pawn.Inventory; I != None; I = I.Inventory)
        if (Weapon(I) != None && I.Class.Outer == class'TruHistory'.Outer)
            return true;
    return false;
}

function string Share(int Part, int Whole)
{
    if (Whole == 0)
        return string(Part);
    return Part @ "(" $ Left(string(100.0 * Part / Whole), 4) $ " %)";
}

function Refresh()
{
    local PlayerController PC;
    local NewNet_PRI Mine;
    local string S, N;
    local int Seen;

    PC = PlayerOwner();
    if (PC == None)
        return;
    N = lb_Text.Separator;
    S = "TRUnet" @ class'TruHistory'.static.VersionText() $ N $ "Package:" @ string(class'TruHistory'.Outer.Name);
    if (PC.GameReplicationInfo != None)
        S = S $ N $ "Game:" @ PC.GameReplicationInfo.GameClass;
    if (PC.Pawn != None)
    {
        if (UsesTRUnet(PC))
            S = S $ N $ "Your weapons use TRUnet.";
        else
            S = S $ N $ "Your weapons use another netcode.";
    }
    // Not by Owner: a ReplicationInfo sends it once, often before the controller exists here.
    Mine = class'NewNet_PRI'.static.Find(PC.PlayerReplicationInfo);
    if (Mine == None)
        S = S $ N $ N $ "No data from the server yet.";
    else
    {
        if (PC.PlayerReplicationInfo != None)
            S = S $ N $ "Ping:" @ int(1000 * Mine.PredictedPing) @ "ms measured," @ (4 * PC.PlayerReplicationInfo.Ping) @ "ms on the server";
        Seen = Mine.Hits + Mine.Fixed + Mine.Tolerated + Mine.Unreg;
        S = S $ N $ N $ "Lightning Gun, this match" $ N
            $ "Shots:" @ Mine.Shots $ N
            $ "Hits you saw:" @ Seen $ N
            $ "  registered directly:" @ Share(Mine.Hits, Seen) $ N
            $ "  registered after the time search:" @ Share(Mine.Fixed, Seen) $ N
            $ "  registered by tolerance:" @ Share(Mine.Tolerated, Seen) $ N
            $ "  not registered (unreg):" @ Share(Mine.Unreg, Seen) $ N
            $ "Headshots you saw that counted as body:" @ Mine.HeadsLost $ N
            $ "Server hits removed because you missed:" @ Mine.Revoked $ N
            $ "Server hits you did not see:" @ Mine.Ghosts $ N $ N
            $ "Latest shots, newest first:" $ N $ Mine.LastVerdicts;
    }
    Text = S;
    lb_Text.SetContent(S, N);
}

defaultproperties
{
    Begin Object Class=AltSectionBackground Name=sbMain
        Caption="Hit registration"
        bFillClient=True
        WinTop=0.08
        WinLeft=0.03
        WinWidth=0.94
        WinHeight=0.88
        bBoundToParent=True
        bScaleToParent=True
        OnPreDraw=sbMain.InternalPreDraw
    End Object
    sb_Main=sbMain

    Begin Object Class=GUIScrollTextBox Name=InfoText
        bNoTeletype=True
        CharDelay=0.0
        EOLDelay=0.0
        OnCreateComponent=InfoText.InternalOnCreateComponent
        bBoundToParent=True
        bScaleToParent=True
        bNeverFocus=True
    End Object
    lb_Text=InfoText

    WindowName="TRUnet"
    bAllowedAsLast=True
    bRenderWorld=True
    bRequire640x480=False
    DefaultLeft=0.25
    DefaultTop=0.15
    DefaultWidth=0.5
    DefaultHeight=0.7
    WinLeft=0.25
    WinTop=0.15
    WinWidth=0.5
    WinHeight=0.7
}
