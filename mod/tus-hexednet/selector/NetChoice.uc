// One per player. Native TAM modes share family 0, HexedNET is 1 and TRUnet is 2.
// The choice is kept here, in User.ini, because TAM resets a saved mode above 3.
// A choice the server does not offer stays saved: Resolve() picks what to play with meanwhile.
class NetChoice extends ReplicationInfo config(User);

const HEX_INDEX = 4;   // TAM's own modes are 0 to 3
const TRU_INDEX = 5;
const COUNT = 6;

var config bool bPreferHex;       // client: the saved choice
var config bool bPreferTru;
var config string Preferred;      // client: the name of the choice, to tell what is missing when this package no longer knows it
// client: how long another player's network correction is spread out on this screen, in seconds (0 = off)
var config float ProxySmoothTime;
var byte Family;
var byte Offered;                 // server to owner: bit i = the netcode with index i can be chosen here (MutTUSChoice.Netcodes)
var byte Played;                  // server: the family of the last pawn
var bool bChosen;                 // server: the client has sent its choice
var bool bPlayed;                 // server: has spawned on this map and is not recorded yet
var string PlayerID;              // server: the player's id hash
var byte PlayedMode;              // server: the TAM mode of the last living pawn
var float NextNote;  // server
var bool bSent;                   // client: the saved choice was sent
var PlayerController PlayerOwner;
var Menu_TabNetcode Tab;
var bool bToldFallback;           // client: said once per map that the saved choice is missing
var byte SentFamily;
var float NextModeFix;
var bool bTestLog, bWasSpectator;
var float NextSample;
var Pawn LastPawn;
var int SessionID;

replication
{
    reliable if (Role == ROLE_Authority)
        PlayerOwner, Offered;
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
    if (NewFamily > 2 || (NewFamily > 0 && (Offered & (1 << (NewFamily + 3))) == 0))
    {
        if (!bChosen || Family != 0)   // not for every repeat of it
            Log("Netcode family" @ NewFamily @ "is not offered", 'TUSChoice');
        NewFamily = 0;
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

// Called at each spawn and every second of a life: TAM's modes change at once, and the first one can arrive after the
// first spawn. Not later than that: a mode picked while dead was not played.
function NotePlayed()
{
    if (PlayerOwner == None)
        return;
    bPlayed = true;
    // Asked here, not when the player leaves: without the connection the engine gives everybody the same wrong id.
    if (PlayerID == "")
        PlayerID = PlayerOwner.GetPlayerIDHash();
    if (RePRI(PlayerOwner.PlayerReplicationInfo) != None)
        PlayedMode = Min(RePRI(PlayerOwner.PlayerReplicationInfo).NetcodeMode, 3);
}

// The netcode of the last pawn, "" for somebody who only watched or has no id.
function string PlayedTitle()
{
    if (!bPlayed || PlayerOwner == None || PlayerID == "")
        return "";
    if (Played > 0)
        return Title(Played + 3);
    return Title(PlayedMode);
}

simulated event PostNetBeginPlay()
{
    Super.PostNetBeginPlay();
    if (Level.NetMode == NM_Client)
        SetTimer(0.1, true);
}

static function string Title(int Index)
{
    switch (Index)
    {
        case 0: return "Legacy";
        case 1: return "Softmax";
        case 2: return "Clamp";
        case 3: return "Clamp Ultra";
        case HEX_INDEX: return "HexedNET";
        case TRU_INDEX: return "TRUnet";
    }
    return "";
}

static function int IndexOf(string Name)
{
    local int i;

    for (i = 0; i < COUNT; ++i)
        if (Title(i) ~= Name)
            return i;
    return -1;
}

simulated function bool IsOffered(int Index)
{
    return Index >= 0 && (Offered & (1 << Index)) != 0;
}

// TAM's own saved mode. TAM resets one above 3 itself.
static function int SavedMode()
{
    return Clamp(class'RePlayer'.default.NetcodeMode, 0, 3);
}

// The saved choice, or -1 for one this package does not know. Another version of this package may have written
// only the two switches: they win over a name that says something else.
static function int Wanted()
{
    if (default.bPreferTru)
        return TRU_INDEX;
    if (default.bPreferHex)
        return HEX_INDEX;
    if (default.Preferred != "" && IndexOf(default.Preferred) < 0)
        return -1;
    return SavedMode();
}

static function string WantedTitle()
{
    if (Wanted() < 0)
        return default.Preferred;
    return Title(Wanted());
}

// What the player gets: the choice, else the saved TAM mode, else Legacy, else whatever there is.
simulated function int Resolve()
{
    local int i;

    if (IsOffered(Wanted()))
        return Wanted();
    if (IsOffered(SavedMode()))
        return SavedMode();
    for (i = 0; i < COUNT; ++i)
        if (IsOffered(i))
            return i;
    return 0;
}

// TAM's "Enable Netcode" switch works on TAM's own weapons only.
simulated function byte WantedFamily()
{
    return Max(0, Resolve() - 3);
}

// Sends what the settings ask for. TAM's modes work at once, another family from the next spawn on.
simulated function Apply()
{
    local RePRI PRI;

    if (!bSent || SentFamily != WantedFamily())
    {
        bSent = true;
        SentFamily = WantedFamily();
        ServerChoose(SentFamily);
    }
    // TAM sends its saved mode. When that is not offered, play another one without saving it.
    PRI = RePRI(PlayerOwner.PlayerReplicationInfo);
    if (PRI != None && Resolve() < HEX_INDEX && PRI.NetcodeMode != Resolve() && Level.TimeSeconds >= NextModeFix)
    {
        NextModeFix = Level.TimeSeconds + 2;
        PRI.SetNetcodeMode(Resolve());
    }
    if (!bToldFallback && !IsOffered(Wanted()))
        PlayerOwner.ClientMessage(WantedTitle() @ "is not available on this server. You play with" @ Title(Resolve()) $ ".");
    bToldFallback = true;
}

// TAM's list saves and sends TAM's modes itself. Ours follow them, only those the server offers.
simulated function SelectionChanged(GUIComponent Sender)
{
    local int Index;
    local byte OldFamily;

    if (Tab == None || Sender != Tab.CB_NetcodeMode)
        return;
    Index = Tab.CB_NetcodeMode.GetIndex();
    if (Index < 0)
        return;
    if (Index >= HEX_INDEX)
        Index = IndexOf(Tab.CB_NetcodeMode.GetText());
    OldFamily = WantedFamily();
    default.bPreferHex = Index == HEX_INDEX;
    default.bPreferTru = Index == TRU_INDEX;
    default.Preferred = Title(Index);
    StaticSaveConfig();
    if (Index < HEX_INDEX)
        Tab.InternalOnChange(Sender);
    NextModeFix = 0;
    Apply();
    if (WantedFamily() != OldFamily)
        PlayerOwner.ClientMessage("Netcode change applies on your next spawn.");
}

// TAM builds its menu again each time it opens, so watch for it.
simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Menu_Menu3SPN Menu;
    local moComboBox Box;
    local int i, Shown;

    if (Role == ROLE_Authority)
    {
        if (bTestLog && PlayerOwner != None && PlayerOwner.PlayerReplicationInfo != None
            && (LastPawn != PlayerOwner.Pawn || bWasSpectator != PlayerOwner.PlayerReplicationInfo.bOnlySpectator
                || Level.TimeSeconds >= NextSample))
            LogState("state");
        return;
    }
    PC = Level.GetLocalPlayerController();
    if (PC == None || PlayerOwner != PC || PC.Player == None || Offered == 0)
        return;
    if (!bSent)
        SetOwner(PC);
    Apply();
    GUI = GUIController(PC.Player.GUIController);
    if (GUI == None)
        return;
    Menu = Menu_Menu3SPN(GUI.ActivePage);
    if (Menu == None)
    {
        Tab = None;
        return;
    }
    if (Tab != None && Tab == Menu.MenuTabNetcode)
        return;
    Tab = Menu_TabNetcode(Menu.MenuTabNetcode);
    if (Tab == None || Tab.CB_NetcodeMode == None)
        return;
    Box = Tab.CB_NetcodeMode;
    if (Box.ItemCount() != HEX_INDEX)   // a TAM with another list: leave it alone
        return;
    Shown = Resolve();
    for (i = HEX_INDEX; i < COUNT; ++i)
        if (IsOffered(i))
        {
            Box.AddItem(Title(i));
            if (i == Resolve())
                Shown = Box.ItemCount() - 1;
        }
    if (Box.ItemCount() == HEX_INDEX)
        return;
    Box.OnChange = SelectionChanged;
    Box.SilentSetIndex(Shown);
    Tab.TextBox.SetContent("HexedNET:" $ Tab.TextBox.Separator
        $ "HexedNET lag compensation, the netcode of the MiA server." $ Tab.TextBox.Separator
        $ "TRUnet: The Real Unreal lag compensation (" $ class'TruHistory'.static.VersionText() $ ")." $ Tab.TextBox.Separator
        $ "Switching netcode families takes effect on your next spawn." $ Tab.TextBox.Separator
        $ Tab.TextBox.Separator
        $ Tab.JoinArray(Tab.InfoText, Tab.TextBox.Separator, true), Tab.TextBox.Separator);
}

function Tick(float DeltaTime)
{
    if (bPlayed && Level.TimeSeconds >= NextNote && PlayerOwner != None && PlayerOwner.Pawn != None
        && PlayerOwner.Pawn.Health > 0)
    {
        NextNote = Level.TimeSeconds + 1;
        NotePlayed();
    }
}

defaultproperties
{
    bOnlyRelevantToOwner=True
    bAlwaysRelevant=False
    RemoteRole=ROLE_SimulatedProxy
}
