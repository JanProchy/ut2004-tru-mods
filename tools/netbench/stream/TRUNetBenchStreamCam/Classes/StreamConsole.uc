// NetBench stream: console of the spectator client that streams the bench. Client-only package, never on
// the server. Stream.ini: [Engine.Engine] Console=TRUNetBenchStreamCam.StreamConsole
//
// It keeps the stream picture right without outside help:
//  - adds StreamCam, the side camera, on the first tick;
//  - not connected (the bench server restarts for every run, or was down): closes whatever menu UT opened
//    (connection lost, connection failed, main menu) and opens StreamServer again every RetrySecs;
//  - connected: closes menus (the TAM login menu), views the shooter (Bench) in first person;
//  - writes a heartbeat line every HeartbeatSecs to its own file (FileLog, opened and closed each time, so it is on
//    disk at once; the UT log is flushed in 4 KB blocks), which the supervisor reads; it restarts the client when the
//    heartbeat stops.
// StreamCam draws a "waiting" card while the client is not connected.
class StreamConsole extends ExtendedConsole
    config(StreamCam);

var config string StreamServer;   // ip:port of the bench instance the stream follows (StreamCam.ini)
var config float RetrySecs, HeartbeatSecs;

var bool bCamAdded;
var float Clock, NextOpen, NextBeat, NextView, ConnectedSince;
var int Opens, ViewSwitches;
var bool bWasConnected;

function PlayerController PC()
{
    if (ViewportOwner == None)
        return None;
    return ViewportOwner.Actor;
}

function bool Connected()
{
    return PC() != None && PC().Level.NetMode == NM_Client;
}

function bool MenuOpen()
{
    return ViewportOwner != None && ViewportOwner.GUIController != None && ViewportOwner.GUIController.bActive;
}

function CloseMenus()
{
    if (MenuOpen())
        ViewportOwner.GUIController.CloseAll(false, true);
}

function Pawn FindPawn(string PlayerName)
{
    local Pawn P;

    if (PC() == None)
        return None;
    foreach PC().DynamicActors(class'Pawn', P)
        if (P.Health > 0 && P.PlayerReplicationInfo != None && P.PlayerReplicationInfo.PlayerName == PlayerName)
            return P;
    return None;
}

function string ViewName()
{
    local Pawn P;

    if (PC() == None || PC().ViewTarget == None)
        return "none";
    P = Pawn(PC().ViewTarget);
    if (P != None && P.PlayerReplicationInfo != None)
        return P.PlayerReplicationInfo.PlayerName;
    return string(PC().ViewTarget.Class.Name);
}

// view the shooter: next player until the view target is Bench, then first person
function KeepView()
{
    local Pawn S;

    S = FindPawn("Bench");
    if (S == None || Clock < NextView)
        return;
    if (PC().ViewTarget != S)
    {
        NextView = Clock + 1.0;
        ViewSwitches++;
        PC().ServerViewNextPlayer();
    }
    else if (PC().bBehindView)
    {
        NextView = Clock + 1.0;
        PC().ConsoleCommand("BehindView 0");
    }
}

// one line in StreamBeat.log, rewritten every time
function Beat(string Line)
{
    local FileLog F;

    F = PC().Spawn(class'FileLog');
    if (F == None)
        return;
    F.OpenLog("StreamBeat", "log", true);
    F.Logf(Line);
    F.CloseLog();
    F.Destroy();
}

event Tick(float DeltaTime)
{
    Super.Tick(DeltaTime);
    // Level.TimeSeconds restarts with every map; a clock of our own does not
    Clock += DeltaTime;
    if (!bCamAdded && ViewportOwner != None && ViewportOwner.InteractionMaster != None)
    {
        bCamAdded = true;
        ViewportOwner.InteractionMaster.AddInteraction("TRUNetBenchStreamCam.StreamCam", ViewportOwner);
        Log("StreamConsole: side camera added, server "$StreamServer);
        NextOpen = Clock + RetrySecs;   // the command line connects first
    }
    if (PC() == None)
        return;

    if (Connected())
    {
        if (!bWasConnected)
        {
            bWasConnected = true;
            ConnectedSince = Clock;
            Log("StreamConsole: connected to "$PC().Level.GetAddressURL());
        }
        // the TAM login menu opens a few seconds after joining; any menu on a connected stream client is closed
        CloseMenus();
        KeepView();
    }
    else
    {
        if (bWasConnected)
        {
            bWasConnected = false;
            Log("StreamConsole: disconnected");
            NextOpen = Clock + 3;   // give a restarting bench server a moment
        }
        if (Clock >= NextOpen && StreamServer != "")
        {
            CloseMenus();
            Opens++;
            NextOpen = Clock + RetrySecs;
            Log("StreamConsole: open "$StreamServer$" attempt "$Opens);
            PC().ConsoleCommand("open "$StreamServer$"?SpectatorOnly=1");
        }
    }

    if (Clock >= NextBeat)
    {
        NextBeat = Clock + HeartbeatSecs;
        Beat("beat connected="$int(Connected())$" view="$ViewName()$" menu="$int(MenuOpen())
            $" opens="$Opens$" switches="$ViewSwitches);
    }
}

defaultproperties
{
    bRequiresTick=True
    RetrySecs=30
    HeartbeatSecs=5
}
