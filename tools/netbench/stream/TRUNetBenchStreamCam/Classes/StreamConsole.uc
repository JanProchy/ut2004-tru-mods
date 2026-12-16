// NetBench stream: console of the spectator client that streams the bench. Client-only package, never on
// the server. Stream.ini: [Engine.Engine] Console=TRUNetBenchStreamCam.StreamConsole
//
// It keeps the stream picture right without outside help:
//  - adds StreamCam, the side camera, on the first tick;
//  - not connected (the bench server restarts for every run, or was down): closes whatever menu UT opened
//    (connection lost, connection failed, main menu) and opens StreamServer again every RetrySecs;
//  - connected: closes menus (the TAM login menu), views the shooter (Bench) in first person, or the target with the
//    target camera;
//  - camera (keys sent by the supervisor from the ut-admin setting): F9 director (StreamCam's side camera), F10 the
//    shooter in first person, F11 the target in first person;
//  - writes a heartbeat line every HeartbeatSecs to its own file (FileLog, opened and closed each time, so it is on
//    disk at once; the UT log is flushed in 4 KB blocks), which the supervisor reads; it restarts the client when the
//    heartbeat stops.
// StreamCam draws a "waiting" card while the client is not connected.
class StreamConsole extends ExtendedConsole
    config(StreamCam);

var config string StreamServer;   // ip:port of the bench instance the stream follows (StreamCam.ini)
var config float RetrySecs, HeartbeatSecs;

var bool bCamAdded;
var float Clock, NextOpen, LastOpen, NextBeat, NextView, ConnectedSince;
var int Opens, ViewSwitches;
var bool bWasConnected;
var string CamMode;   // director | shooter | target
var string CamState;  // what StreamCam drew last: director, shoulder, or why neither (set by StreamCam)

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

// the camera keys; everything else goes to the stock console
function bool KeyEvent(EInputKey Key, EInputAction Action, float Delta)
{
    if (Action == IST_Press && (Key == IK_F9 || Key == IK_F10 || Key == IK_F11))
    {
        if (Key == IK_F9) CamMode = "director";
        else if (Key == IK_F10) CamMode = "shooter";
        else CamMode = "target";
        NextView = 0;
        return true;
    }
    return Super.KeyEvent(Key, Action, Delta);
}

// view the shooter (Bench), or the target with the target camera: next player until the view target is it, then
// first person. The director camera films from the shooter's view as a spectator, so the server keeps both relevant.
function KeepView()
{
    local Pawn S;

    if (CamMode == "target")
    {
        S = FindPawn("BenchTarget");
        if (S == None)
            S = FindPawn("Target");
    }
    else
        S = FindPawn("Bench");
    if (Clock < NextView)
        return;
    // a pawn far from the spectator is not replicated to it at all: switch on until it is the view target
    if (S == None || PC().ViewTarget != S)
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
        // no game HUD on the stream (timer, score, health, "Now viewing", warmup notices): the overlay says what runs
        if (PC().myHUD != None && !PC().myHUD.bHideHUD)
            PC().myHUD.bHideHUD = true;
    }
    else
    {
        if (bWasConnected)
        {
            bWasConnected = false;
            Log("StreamConsole: disconnected");
            NextOpen = Clock + 3;   // give a restarting bench server a moment
        }
        // UT's "connection failed/lost" pages and the main menu would cover the waiting card; give a connect attempt
        // (and the command line's first one) 20 s before closing its pages
        if (Clock - LastOpen > 20)
            CloseMenus();
        if (Clock >= NextOpen && StreamServer != "")
        {
            CloseMenus();
            Opens++;
            LastOpen = Clock;
            NextOpen = Clock + RetrySecs;
            Log("StreamConsole: open "$StreamServer$" attempt "$Opens);
            PC().ConsoleCommand("open "$StreamServer$"?SpectatorOnly=1");
        }
    }

    if (Clock >= NextBeat)
    {
        NextBeat = Clock + HeartbeatSecs;
        Beat("beat connected="$int(Connected())$" view="$ViewName()$" cam="$CamMode$" menu="$int(MenuOpen())
            $" opens="$Opens$" switches="$ViewSwitches$" shot="$CamState);
    }
}

defaultproperties
{
    bRequiresTick=True
    CamMode="director"
    RetrySecs=30
    HeartbeatSecs=5
}
