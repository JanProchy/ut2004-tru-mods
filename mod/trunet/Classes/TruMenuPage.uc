// Opened with the console command "trunet": version, link and the owner's hitscan verdicts.
class TruMenuPage extends FloatingWindow;

var automated GUISectionBackground sb_Main;
var automated GUIScrollTextBox lb_Text;
var automated GUIButton b_Copy;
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
static function bool UsesTRUnet(PlayerController PC)
{
    local Inventory I;

    if (PC.Pawn == None)
        return false;
    for (I = PC.Pawn.Inventory; I != None; I = I.Inventory)
        if (Weapon(I) != None && I.Class.Outer == class'TruHistory'.Outer)
            return true;
    return false;
}

static function string Share(int Part, int Whole)
{
    local int Tenths;

    if (Whole == 0)
        return string(Part);
    Tenths = int(1000.0 * Part / Whole + 0.5);
    return Part @ "(" $ (Tenths / 10) $ "." $ int(Tenths % 10) $ " %)";
}

static function string GunText(NewNet_PRI P, int Gun, string Title, string N)
{
    local int Seen;
    local string Tolerance, Core;

    Seen = P.Hits[Gun] + P.Fixed[Gun] + P.Tolerated[Gun] + P.Unreg[Gun];
    if (Gun < 2)   // a host's netcode does not say it
        Tolerance = "  registered by tolerance:" @ Share(P.Tolerated[Gun], Seen) $ N;
    if (Gun % 2 == 0)
        Core = "Stopped by a shock core (CORE):" @ P.Cores[Gun] $ N
            $ "Stopped by another projectile (BLOCK):" @ P.Blocked[Gun] $ N;
    return Title $ ", this match" $ N
        $ "Shots:" @ P.Shots[Gun] $ N
        $ "Hits you saw:" @ Seen $ N
        $ "  registered directly:" @ Share(P.Hits[Gun], Seen) $ N
        $ "  registered after the time search:" @ Share(P.Fixed[Gun], Seen) $ N
        $ Tolerance
        $ "  not registered (unreg):" @ Share(P.Unreg[Gun], Seen) $ N
        $ "Server hits removed because you missed:" @ P.Revoked[Gun] $ N
        $ "Server hits you did not see:" @ P.Ghosts[Gun] $ N
        $ Core
        $ "Latest shots, newest first:" @ P.LastVerdicts[Gun] $ N;
}

// The text of the window. A host puts it into its own report, with its own line separator N.
static function string ReportText(PlayerController PC, string N)
{
    local NewNet_PRI Mine;
    local string S;
    local int i;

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
        return S $ N $ N $ "No data from the server yet.";
    S = S $ N $ "Ping:" @ int(1000 * Mine.PredictedPing) @ "ms measured," @ (4 * PC.PlayerReplicationInfo.Ping) @ "ms on the server"
        $ N $ N $ GunText(Mine, 0, "Lightning Gun", N) $ "Headshots you saw that counted as body:" @ Mine.HeadsLost
        $ N $ N $ GunText(Mine, 1, "Shock beam", N) $ "Shots at shock cores are left out.";
    if (Mine.Shots[2] + Mine.Shots[3] > 0)
        S = S $ N $ N $ GunText(Mine, 2, Mine.HostNetcode @ "Lightning Gun", N)
            $ N $ GunText(Mine, 3, Mine.HostNetcode @ "Shock beam", N)
            $ "Shots at shock cores are left out. Hits by tolerance count as registered directly.";
    if (Mine.UnregLines > 0)
        S = S $ N $ N $ "Latest unregs, newest first:";
    for (i = Mine.UnregLines - 1; i >= 0 && i >= Mine.UnregLines - ArrayCount(Mine.UnregLine); --i)
        S = S $ N $ Mine.UnregLine[i % ArrayCount(Mine.UnregLine)];
    return S;
}

// What a bug report needs to find the player and the moment in the server's log.
static function string SessionText(PlayerController PC, string N)
{
    local string S;

    S = "Time:" @ PC.Level.Year $ "-" $ Right("0" $ PC.Level.Month, 2) $ "-" $ Right("0" $ PC.Level.Day, 2)
        @ Right("0" $ PC.Level.Hour, 2) $ ":" $ Right("0" $ PC.Level.Minute, 2) $ " (your clock), map time" @ int(PC.Level.TimeSeconds) @ "s" $ N
        $ "Server:" @ PC.Level.GetAddressURL();
    if (PC.GameReplicationInfo != None)
        S = S @ PC.GameReplicationInfo.ServerName;
    S = S $ N $ "Map:" @ PC.Level.Title;
    if (PC.PlayerReplicationInfo != None)
        S = S $ N $ "Player:" @ PC.PlayerReplicationInfo.PlayerName $ ", id" @ PC.PlayerReplicationInfo.PlayerID
            $ ", packet loss" @ PC.PlayerReplicationInfo.PacketLoss;
    if (PC.Player != None)
        S = S $ N $ "Netspeed:" @ PC.Player.CurrentNetSpeed;
    return S $ N $ "Engine:" @ PC.Level.EngineVersion;
}

function bool CopyClick(GUIComponent Sender)
{
    local PlayerController PC;
    local string N;

    PC = PlayerOwner();
    N = Chr(13) $ Chr(10);
    PC.CopyToClipboard(SessionText(PC, N) $ N $ N $ ReportText(PC, N) $ N);
    b_Copy.Caption = "Copied";
    return true;
}

function Refresh()
{
    local string S;

    // New content starts at the top again: leave it alone while somebody reads further down
    if (PlayerOwner() == None || (Text != "" && lb_Text.MyScrollText.Top > 0))
        return;
    S = ReportText(PlayerOwner(), lb_Text.Separator);
    if (S == Text)
        return;
    Text = S;
    lb_Text.SetContent(Text, lb_Text.Separator);
}

defaultproperties
{
    Begin Object Class=AltSectionBackground Name=sbMain
        Caption="Hit registration"
        bFillClient=True
        WinTop=0.08
        WinLeft=0.03
        WinWidth=0.94
        WinHeight=0.80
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

    Begin Object Class=GUIButton Name=CopyButton
        Caption="Copy report"
        WinTop=0.90
        WinLeft=0.35
        WinWidth=0.30
        WinHeight=0.06
        bBoundToParent=True
        bScaleToParent=True
        OnClick=CopyClick
        OnKeyEvent=CopyButton.InternalOnKeyEvent
    End Object
    b_Copy=CopyButton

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
