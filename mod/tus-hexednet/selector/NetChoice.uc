// One per player. Native TAM modes share family 0, HexedNET is 1 and TRUnet is 2.
// The choice is kept here, in User.ini, because TAM resets a saved mode above 3.
class NetChoice extends ReplicationInfo config(User);

const HEX_INDEX = 4;   // TAM's own modes are 0 to 3
const TRU_INDEX = 5;

var config bool bPreferHex;       // client: the saved choice
var config bool bPreferTru;
// client: how long another player's network correction is spread out on this screen, in seconds (0 = off)
var config float ProxySmoothTime;
var byte Family;
var bool bChosen;                 // server: the client has sent its choice
var bool bSent;                   // client: the saved choice was sent
var PlayerController PlayerOwner;
var Menu_TabNetcode Tab;
var bool bTestLog, bWasSpectator;
var float NextSample;
var Pawn LastPawn;
var int SessionID;

replication
{
    reliable if (Role == ROLE_Authority)
        PlayerOwner;
    reliable if (Role < ROLE_Authority)
        ServerChoose;
}

function StartDiagnostics(int NewSessionID)
{
    SessionID = NewSessionID;
    bTestLog = true;
    LogState("join");
    SetTimer(1.0, true);
}

function LogState(string EventName)
{
    local PlayerReplicationInfo PRI;
    local ChoicePawn P;
    local NetChoice N;
    local Inventory I;
    local int Count;
    local string S;

    if (PlayerOwner == None)
        return;
    PRI = PlayerOwner.PlayerReplicationInfo;
    P = ChoicePawn(PlayerOwner.Pawn);
    foreach DynamicActors(class'NetChoice', N)
        if (N.Owner == PlayerOwner)
            ++Count;
    S = "TUSNET "$EventName$" t="$Level.TimeSeconds$" session="$SessionID$" pc="$PlayerOwner$" selectors="$Count
        $" chosen="$bChosen$" requested="$Family;
    if (PRI != None)
    {
        bWasSpectator = PRI.bOnlySpectator;
        S = S$" pid="$PRI.PlayerID$" spectator="$bWasSpectator$" pingMs="$(4 * PRI.Ping);
        if (PRI.Team != None)
            S = S$" team="$PRI.Team.TeamIndex;
        if (RePRI(PRI) != None)
            S = S$" tusMode="$RePRI(PRI).NetcodeMode;
    }
    LastPawn = P;
    if (P != None)
    {
        S = S$" pawn="$P$" active="$P.Family$" weapon="$P.Weapon;
        for (I = P.Inventory; I != None; I = I.Inventory)
            if (SniperRifle(I) != None || ShockRifle(I) != None)
                S = S$" item="$I.Class;
    }
    Log(S);
    NextSample = Level.TimeSeconds + 15;
}

function ServerChoose(byte NewFamily)
{
    if (NewFamily > 2)
    {
        Log("Invalid netcode family" @ NewFamily, 'TUSChoice');
        return;
    }
    if (bChosen && Family == NewFamily)
        return;
    Family = NewFamily;
    if (!bChosen && PlayerOwner != None && ChoicePawn(PlayerOwner.Pawn) != None)
        ChoicePawn(PlayerOwner.Pawn).LateChoice();
    bChosen = true;
    if (bTestLog)
        LogState("choice");
}

simulated event PostNetBeginPlay()
{
    Super.PostNetBeginPlay();
    if (Level.NetMode == NM_Client)
        SetTimer(0.1, true);
}

// TAM builds its menu again each time it opens, so watch for it.
simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Menu_Menu3SPN Page;
    local moComboBox Box;
    local string NL, Gap;

    if (Role == ROLE_Authority)
    {
        if (bTestLog && PlayerOwner != None && PlayerOwner.PlayerReplicationInfo != None
            && (LastPawn != PlayerOwner.Pawn || bWasSpectator != PlayerOwner.PlayerReplicationInfo.bOnlySpectator
                || Level.TimeSeconds >= NextSample))
            LogState("state");
        return;
    }
    PC = Level.GetLocalPlayerController();
    if (PC == None || PlayerOwner != PC || PC.Player == None)
        return;
    if (!bSent)
    {
        SetOwner(PC);
        bSent = true;
        if (default.bPreferTru)
            ServerChoose(2);
        else
            ServerChoose(byte(default.bPreferHex));
    }
    GUI = GUIController(PC.Player.GUIController);
    if (GUI == None)
        return;
    Page = Menu_Menu3SPN(GUI.ActivePage);
    if (Page == None)
    {
        Tab = None;
        return;
    }
    Tab = Menu_TabNetcode(Page.MenuTabNetcode);
    if (Tab == None || Tab.CB_NetcodeMode == None)
        return;
    Box = Tab.CB_NetcodeMode;
    if (Box.ItemCount() != HEX_INDEX)   // already added, or a TAM with another list
        return;
    MoveEnableBox(Page.DamageTab, Box);
    Box.AddItem("TUSHexedNET");
    Box.AddItem("TRUnet");
    Box.OnChange = SelectionChanged;
    if (default.bPreferTru)
        Box.SilentSetIndex(TRU_INDEX);
    else if (default.bPreferHex)
        Box.SilentSetIndex(HEX_INDEX);
    // Like TAM's own text: a heading line, the text, then two empty lines before the next heading.
    NL = Tab.TextBox.Separator;
    Gap = NL $ NL $ NL;
    Tab.TextBox.SetContent("TUSHexedNET:" $ NL
        $ "HexedNET lag compensation, the netcode of the MiA server." $ Gap
        $ "TRUnet:" $ NL
        $ "The Real Unreal lag compensation (" $ class'TruHistory'.static.VersionText() $ ")." $ Gap
        $ "Switching netcode families takes effect on your next spawn." $ Gap
        $ Tab.JoinArray(Tab.InfoText, NL, true), NL);
}

// TAM has its "Enable Netcode" switch on the Extra tab. Show it above the mode list, as the TUS server does.
// Extra keeps handling the click, so the saved setting and its effect (TAM's own modes only) stay the same.
simulated function MoveEnableBox(Menu_TabDamage Extra, moComboBox Box)
{
    local moCheckBox Enable;
    local float Top;

    if (Extra == None || Extra.Netcodeenable == None || Extra.Netcodeenable.MenuOwner != Extra)
        return;
    Enable = Extra.Netcodeenable;
    Top = Box.WinTop - Box.WinHeight - 0.012;
    if (Top < 0)   // no free row above the list: leave it on Extra
        return;
    if (Extra.FocusedControl == Enable)
        Enable.LoseFocus(None);
    if (!Extra.RemoveComponent(Enable))
        return;
    Enable.MenuOwner = Tab;
    Enable.bScaleToParent = Box.bScaleToParent;
    Enable.bBoundToParent = Box.bBoundToParent;
    Enable.SetPosition(Box.WinLeft, Top, Box.WinWidth, Box.WinHeight);
    Tab.AppendComponent(Enable);
    Enable.OnChange = Extra.InternalOnChange;
}

simulated function SelectionChanged(GUIComponent Sender)
{
    local bool bHex, bTru;
    local int Index;

    if (Tab == None || Sender != Tab.CB_NetcodeMode)
        return;
    Index = Tab.CB_NetcodeMode.GetIndex();
    if (Index < 0 || Index > TRU_INDEX)
        return;
    bHex = Index == HEX_INDEX;
    bTru = Index == TRU_INDEX;
    if (Index < HEX_INDEX)
        Tab.InternalOnChange(Sender);
    if (bHex != default.bPreferHex || bTru != default.bPreferTru)
    {
        default.bPreferHex = bHex;
        default.bPreferTru = bTru;
        StaticSaveConfig();
        ServerChoose(byte(Max(0, Index - 3)));
        PlayerOwner.ClientMessage("Netcode change applies on your next spawn.");
    }
}

defaultproperties
{
    bOnlyRelevantToOwner=True
    bAlwaysRelevant=False
    RemoteRole=ROLE_SimulatedProxy
}
