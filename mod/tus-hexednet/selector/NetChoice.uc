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
var byte Played;                  // server to owner: the family of the current pawn
var bool bChosen;                 // server: the client has sent its choice
var bool bPlayed;                 // server: has spawned on this map and is not recorded yet
var string PlayerID;              // server: the player's id hash
var byte PlayedMode;              // server: the TAM mode of the last living pawn
var float NextNote, ProbeCredit;  // server
var bool bSent;                   // client: the saved choice was sent
var PlayerController PlayerOwner;
var Menu_TabNetcode Tab;
var NetPage Page;
var bool bToldFallback;           // client: said once per map that the saved choice is missing
var byte SentFamily;
var float NextModeFix;

// The connection test, running while the page is open. One way delays cannot be told apart (the two clocks are
// not in step), but how much each direction varies and loses can.
const PROBES = 60;
const PROBE_GAP = 0.1;
const PROBE_RATE = 20.0;             // the server answers no more a second, and this many at once after a stall
const PROBE_BURST = 20.0;
var float OwnClock;                  // own seconds: Level.TimeSeconds gets too coarse on a map that is up for days
var float TickTime;               // smoothed length of a tick here
var int ProbeSeq, ProbeCount;     // sent (client), received (server)
var float NextProbe;
var float RoundTrip[PROBES], WayUp[PROBES], WayDown[PROBES];
var int SeqAt[PROBES], CountAt[PROBES];
var int Pongs;
var float ServerTick;

// How evenly the game runs, over the whole map: ticks per second (on a client: frames) in full seconds of play.
var float MeterTime, MeterSum;       // the second being measured, all of them
var int MeterTicks, MeterMoves;
var float TickSum, MoveSum;
var float TickLow;                   // the worst second, 0 = nothing measured yet
var bool bMeterWarm;                 // the first second after a spawn or the menu does not count
var float LastMoveAt;
var float ServerRate, ServerLow;     // client: the same from the server, while the page is open
var bool bTestLog, bWasSpectator;
var float NextSample;
var Pawn LastPawn;
var int SessionID;

replication
{
    reliable if (Role == ROLE_Authority)
        PlayerOwner, Offered, Played;
    reliable if (Role < ROLE_Authority)
        ServerChoose;
    unreliable if (Role < ROLE_Authority)
        ServerProbe;
    unreliable if (Role == ROLE_Authority)
        ClientProbe;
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

static function bool IsEnabled()
{
    return class'RePlayer'.default.bEnableEnhancedNetCode;
}

// "Enable Netcode" switches off TAM's own weapons only, so without it everybody gets those.
simulated function byte WantedFamily()
{
    if (!IsEnabled())
        return 0;
    return Max(0, Resolve() - 3);
}

// The netcode of the current pawn, -1 for none.
simulated function int Active()
{
    local RePRI PRI;

    if (PlayerOwner == None || PlayerOwner.Pawn == None)
    {
        if (!IsEnabled())
            return -1;
        return Resolve();
    }
    if (Played > 0)
        return Played + 3;
    if (!IsEnabled())
        return -1;
    PRI = RePRI(PlayerOwner.PlayerReplicationInfo);
    if (PRI == None)
        return SavedMode();
    return Min(PRI.NetcodeMode, 3);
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

// A click on the page.
simulated function Pick(int Index)
{
    if (!IsOffered(Index))
        return;
    default.bPreferHex = Index == HEX_INDEX;
    default.bPreferTru = Index == TRU_INDEX;
    default.Preferred = Title(Index);
    StaticSaveConfig();
    // TAM saves and sends its own mode when its list changes
    if (Index < HEX_INDEX && Tab != None)
        Tab.CB_NetcodeMode.SetIndex(Index);
    NextModeFix = 0;
    Apply();
}

// Through TAM's own switch: it saves the setting and takes it off the weapons in hand.
simulated function ToggleEnabled()
{
    local Menu_Menu3SPN Menu;

    if (Page == None)
        return;
    Menu = Menu_Menu3SPN(Page.PageOwner);
    if (Menu == None || Menu.DamageTab == None)
        return;
    Menu.DamageTab.Netcodeenable.Checked(!IsEnabled());
    Apply();
}

// TAM builds its menu again each time it opens, so watch for it.
simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Menu_Menu3SPN Menu;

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
        Page = None;
        return;
    }
    if (Tab != None && Tab == Menu.MenuTabNetcode && Page != None)
        return;
    Tab = Menu_TabNetcode(Menu.MenuTabNetcode);
    Page = None;
    if (Tab == None || Tab.CB_NetcodeMode == None || Menu.DamageTab == None)
        return;
    if (Tab.CB_NetcodeMode.ItemCount() != HEX_INDEX)   // a TAM with another list: leave its page alone
        return;
    Page = NetPage(Tab.AddComponent(string(class'NetPage')));
    if (Page != None)
        Page.TakeOver(Menu, Tab);
}

simulated function Meter(float DeltaTime, bool bPlaying, bool bMoved)
{
    if (!bPlaying)
        bMeterWarm = false;
    else
    {
        MeterTime += DeltaTime;
        ++MeterTicks;
        MeterMoves += int(bMoved);
        if (MeterTime < 1)
            return;
        if (bMeterWarm)
        {
            MeterSum += MeterTime;
            TickSum += MeterTicks;
            MoveSum += MeterMoves;
            if (TickLow == 0 || MeterTicks / MeterTime < TickLow)
                TickLow = MeterTicks / MeterTime;
        }
        bMeterWarm = true;
    }
    MeterTime = 0;
    MeterTicks = 0;
    MeterMoves = 0;
}

simulated function float TickRate()
{
    if (MeterSum == 0)
        return 0;
    return TickSum / MeterSum;
}

// Moves this client sent per second. How many it may send is RePlayer.TimeBetweenUpdates.
simulated function float MoveRate()
{
    if (MeterSum == 0)
        return 0;
    return MoveSum / MeterSum;
}

simulated function MeterClient(float DeltaTime)
{
    local PlayerController PC;
    local bool bMoved;

    PC = Level.GetLocalPlayerController();
    if (PC == None || PC != PlayerOwner || PC.Player == None)
        return;
    bMoved = PC.ClientUpdateTime != LastMoveAt;   // RePlayer sends at most one packet of moves per frame
    LastMoveAt = PC.ClientUpdateTime;
    Meter(DeltaTime, PC.Pawn != None && Level.Pauser == None && GUIController(PC.Player.GUIController) != None
        && GUIController(PC.Player.GUIController).ActivePage == None, bMoved);
}

simulated function Tick(float DeltaTime)
{
    DeltaTime /= FMax(0.1, Level.TimeDilation);
    OwnClock += DeltaTime;
    TickTime += 0.05 * (DeltaTime - TickTime);
    if (Role == ROLE_Authority)
    {
        Meter(DeltaTime, Level.TimeSeconds > 10, false);
        ProbeCredit = FMin(PROBE_BURST, ProbeCredit + PROBE_RATE * DeltaTime);
        if (bPlayed && Level.TimeSeconds >= NextNote && PlayerOwner != None && PlayerOwner.Pawn != None
            && PlayerOwner.Pawn.Health > 0)
        {
            NextNote = Level.TimeSeconds + 1;
            NotePlayed();
        }
        return;
    }
    MeterClient(DeltaTime);
    if (Page == None)
    {
        ProbeSeq = 0;
        return;
    }
    if (ProbeSeq == 0)
    {
        OwnClock = 0;
        NextProbe = 0;
        Pongs = 0;
    }
    if (OwnClock >= NextProbe)
    {
        // Uneven, or the probes keep step with the server's ticks and the wait for one looks like jitter
        NextProbe = OwnClock + PROBE_GAP * (0.7 + 0.6 * FRand());
        ServerProbe(ProbeSeq++, OwnClock);
    }
}

function ServerProbe(int Seq, float Sent)
{
    if (ProbeCredit < 1)
        return;
    ProbeCredit -= 1;
    // Number 0 starts a test. If it is lost the counts still work: only differences are used.
    if (Seq == 0)
    {
        ProbeCount = 0;
        OwnClock = 0;
    }
    ++ProbeCount;
    ClientProbe(Seq, Sent, OwnClock, ProbeCount, TickTime, TickRate(), TickLow);
}

simulated function ClientProbe(int Seq, float Sent, float ServerClock, int Count, float NewServerTick, float NewServerRate, float NewServerLow)
{
    local int i;

    // Late ones from before the menu closed, or overtaken on the way
    if (Page == None || Seq >= ProbeSeq || (Pongs > 0 && Seq <= SeqAt[(Pongs - 1) % PROBES]))
        return;
    i = Pongs % PROBES;
    RoundTrip[i] = OwnClock - Sent;
    WayUp[i] = ServerClock - Sent;
    WayDown[i] = OwnClock - ServerClock;
    SeqAt[i] = Seq;
    CountAt[i] = Count;
    ServerTick = NewServerTick;
    ServerRate = NewServerRate;
    ServerLow = NewServerLow;
    ++Pongs;
}

// How far the delays of one direction spread, in ms. The wait for the other side's next tick is not the line's
// fault: Step is that tick's length, and an even spread over it has the variance Step^2 / 12.
simulated function float Spread(out float Way[PROBES], float Step)
{
    local int i, N;
    local float Mean, Sum;

    N = Min(Pongs, PROBES);
    for (i = 0; i < N; ++i)
        Mean += Way[i] / N;
    for (i = 0; i < N; ++i)
        Sum += Square(Way[i] - Mean) / N;
    return 1000 * Sqrt(FMax(0, Sum - Square(Step) / 12));
}

// False until there is enough to say something. Jitter in ms, loss in percent of the last six seconds.
simulated function bool Connection(out float JitterUp, out float JitterDown, out float LossUp, out float LossDown)
{
    local int First, Last, Sent;

    if (Pongs < 10)
        return false;
    JitterUp = Spread(WayUp, ServerTick);
    JitterDown = Spread(WayDown, TickTime);
    Last = (Pongs - 1) % PROBES;
    First = Max(0, Pongs - PROBES) % PROBES;
    Sent = SeqAt[Last] - SeqAt[First];
    LossUp = 100.0 * Max(0, Sent - (CountAt[Last] - CountAt[First])) / Sent;
    LossDown = 100.0 * Max(0, CountAt[Last] - CountAt[First] - (Min(Pongs, PROBES) - 1)) / Sent;
    return true;
}

defaultproperties
{
    bOnlyRelevantToOwner=True
    bAlwaysRelevant=False
    RemoteRole=ROLE_SimulatedProxy
}
