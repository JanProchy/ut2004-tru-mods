// Server actor: spawns a TRUWelcomeLink for every newly connected human player.
// Run it with  ServerActors=<package>.TRUWelcome  and list the package in ServerPackages,
// clients download it (~1 MB) and show the welcome splash with the tune.
class TRUWelcome extends Info
    config;

// Server option ([<package>.TRUWelcome] in the server ini): show the splash on every join,
// ignoring the players' RepeatMinutes (used on the test instance).
var config bool bAlwaysShow;

var array<PlayerController> Greeted;

function PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(0.5, true);
}

function Timer()
{
    local Controller C;
    local PlayerController PC;
    local int i;
    local bool bFound;
    local TRUWelcomeLink Link;

    for (i = Greeted.Length - 1; i >= 0; i--)
        if (Greeted[i] == None)
            Greeted.Remove(i, 1);

    for (C = Level.ControllerList; C != None; C = C.NextController)
    {
        PC = PlayerController(C);
        // remote players only: bots and the WebAdmin spectator have no NetConnection
        if (PC == None || NetConnection(PC.Player) == None)
            continue;
        bFound = false;
        for (i = 0; i < Greeted.Length; i++)
            if (Greeted[i] == PC)
            {
                bFound = true;
                break;
            }
        if (bFound)
            continue;
        Greeted[Greeted.Length] = PC;
        Link = Spawn(class'TRUWelcomeLink', PC);
        if (Link != None)
            Link.bAlwaysShow = bAlwaysShow;
    }
}

defaultproperties
{
    RemoteRole=ROLE_None
}
