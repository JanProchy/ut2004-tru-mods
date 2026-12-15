// Diagnostic only: logs each player's server-side TUS netcode mode (RePRI.NetCodeMode) every 2 seconds.
class NBTusProbe extends Mutator;

function PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(2.0, true);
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
}

defaultproperties
{
    FriendlyName="NB TUS probe"
    Description="Logs server-side TUS netcode modes."
}
