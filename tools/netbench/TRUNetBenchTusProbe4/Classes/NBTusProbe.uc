// TUS bench probe, version 4 (TRUNetBenchTusProbe4). Server side only, used in game mode next to TAMv45_Alpha.ReTAM.
// 1. Logs each player's server-side TUS netcode mode (RePRI.NetCodeMode) every 2 seconds (NBTUSMODE, as version 1).
// 2. Round start: TAM counts down several seconds before a round goes live, and a pawn that shoots during the
//    countdown deals no damage. As soon as the shooter (player "Bench") has a pawn, the probe shortens the countdown
//    to its last second and runs one step of TAM's timer right away, so the round goes live in the same tick, before the
//    shooter's first shot. (Version 2 waited for TAM's next one-second timer tick: the TUS Legacy rocket knock row
//    fired one rocket in that second, every time.) NBTUSROUND lines log the countdown,
//    the moment the round goes live and the NBMut shot and hit counts at that moment (shots=0 expected).
// 3. Logs the round time left every 2 seconds (NBTUSROUND remain=), so a run that reaches TAM's round time limit
//    (and its overtime health drain) shows up in the log.
// Touches only TAM's round flow, never its netcode.
class NBTusProbe extends Mutator;

var bool bShortened, bErrorLogged;
var int LastCount;

function PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(2.0, true);
}

function Mutator BenchMut()
{
    local Mutator M;
    for (M = Level.Game.BaseMutator; M != None; M = M.NextMutator)
        if (M.IsA('NBMut'))
            return M;
    return None;
}

function string Counts()
{
    local Mutator M;
    M = BenchMut();
    if (M == None)
        return "shots=? hits=?";
    return "shots="$M.GetPropertyText("ServerShots")$" hits="$M.GetPropertyText("Hits");
}

function bool ShooterHasPawn()
{
    local Controller C;
    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (PlayerController(C) != None && C.PlayerReplicationInfo != None && C.PlayerReplicationInfo.PlayerName == "Bench" && C.Pawn != None)
            return true;
    return false;
}

// every change of TAM's spawn countdown is logged: event=countdown when a countdown starts (also a later round's),
// event=shorten when the probe cuts it, event=live when it reaches 0
function Tick(float DeltaTime)
{
    local string Raw;
    local int Count, BeforeStep;
    Raw = Level.Game.GetPropertyText("SpawnCountdown");
    if (Raw == "")
    {
        if (!bErrorLogged)
            Log("NBTUSROUND t="$Level.TimeSeconds$" event=error what=SpawnCountdown-unreadable");
        bErrorLogged = true;
        return;
    }
    Count = int(Raw);
    BeforeStep = Count;   // a countdown can start and finish in the same Tick
    if (Count > LastCount)
    {
        bShortened = false;
        Log("NBTUSROUND t="$Level.TimeSeconds$" event=countdown now="$Count$" "$Counts());
    }
    if (Count > 1 && !bShortened && ShooterHasPawn())
    {
        Level.Game.SetPropertyText("SpawnCountdown", "1");
        bShortened = true;
        Log("NBTUSROUND t="$Level.TimeSeconds$" event=shorten from="$Count$" now="$Level.Game.GetPropertyText("SpawnCountdown")$" "$Counts());
        Level.Game.Timer();   // TAM's countdown step: 1 -> 0 goes live now (lockdown lifted, round live)
        Count = int(Level.Game.GetPropertyText("SpawnCountdown"));
    }
    if ((LastCount > 0 || BeforeStep > 0) && Count == 0)
        Log("NBTUSROUND t="$Level.TimeSeconds$" event=live "$Counts());
    LastCount = Count;
}

function Timer()
{
    local Controller C;
    local string S;
    S = "NBTUSMODE t="$Level.TimeSeconds$" srvdefault="$ConsoleCommand("get TAMv45_Alpha.RePlayer NetcodeMode");
    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (C.PlayerReplicationInfo != None)
            S = S$" ["$C.PlayerReplicationInfo.PlayerName$" "$C.PlayerReplicationInfo.Class.Name$" mode="$C.PlayerReplicationInfo.GetPropertyText("NetCodeMode")$" ping="$C.PlayerReplicationInfo.Ping$"]";
    Log(S);
    Log("NBTUSROUND t="$Level.TimeSeconds$" event=tick countdown="$Level.Game.GetPropertyText("SpawnCountdown")$" remain="$Level.Game.GetPropertyText("RemainingTime")$" "$Counts());
}

defaultproperties
{
    FriendlyName="NB TUS probe 4"
    Description="Logs server-side TUS netcode modes and starts the TUS round before the bench shooter fires."
}
