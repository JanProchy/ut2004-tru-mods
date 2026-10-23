// ServerActor: lets the server browser list this server under another game type (default the
// Deathmatch tab, which every client has) by adding TRUBrowserMut to the mutator chain.
// Server only: Info has RemoteRole=ROLE_None, so the package is not in ServerPackages and clients download nothing.
class TRUBrowser extends Info
    config;

var config string ReportAs;             // game type reported to master servers and server queries
var config array<string> ForGames;      // game classes (name without package) that get relabelled

event PostBeginPlay()
{
    local TRUBrowserMut M;

    if (Level.Game == None || Level.Game.BaseMutator == None || ReportAs == "")
        return;
    M = Spawn(class'TRUBrowserMut');
    if (M == None)
        return;
    M.ReportAs = ReportAs;
    M.ForGames = ForGames;
    Level.Game.BaseMutator.AddMutator(M);
    Log("TRUBrowser: reporting"@Level.Game.Class.Name@"as"@ReportAs@"(for"@ForGames.Length@"game types)");
}

defaultproperties
{
    ReportAs="xDeathMatch"
    ForGames(0)="TeamArenaMaster"
    ForGames(1)="ArenaMaster"
}
