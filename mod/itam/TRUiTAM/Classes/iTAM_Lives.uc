// Lives left in the round for one player, sent to every client (scoreboard-style information).
// On a client the first one to arrive puts the lives counter (iTAM_LivesOverlay) on the HUD.
class iTAM_Lives extends ReplicationInfo;

var PlayerReplicationInfo PRI;
var byte Lives;
var byte MaxLives;

replication
{
    reliable if(bNetDirty && Role == ROLE_Authority)
        PRI, Lives, MaxLives;
}

function SetLives(int N)
{
    Lives = Clamp(N, 0, 255);
    NetUpdateTime = Level.TimeSeconds - 1;
}

simulated function Tick(float DeltaTime)
{
    local PlayerController PC;
    local int i;

    if(Role == ROLE_Authority)
    {
        if(PRI == None || PRI.bDeleteMe)
            Destroy();
        if(Level.NetMode == NM_DedicatedServer)
            return;
    }

    PC = Level.GetLocalPlayerController();
    if(PC == None || PC.myHUD == None)
        return;

    for(i = 0; i < PC.myHUD.Overlays.Length; i++)
        if(iTAM_LivesOverlay(PC.myHUD.Overlays[i]) != None)
            break;
    if(i == PC.myHUD.Overlays.Length)
        PC.myHUD.AddHudOverlay(Spawn(class'iTAM_LivesOverlay', PC));

    if(Role < ROLE_Authority)
        Disable('Tick');
}

defaultproperties
{
     Lives=0
     MaxLives=5
     NetUpdateFrequency=4.000000
}
