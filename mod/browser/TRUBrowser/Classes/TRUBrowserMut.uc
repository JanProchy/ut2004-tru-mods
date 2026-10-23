// Runs after GameInfo.GetServerInfo has filled in the real game type (MasterServerUplink calls
// GetServerInfo, then GetServerDetails, which asks every mutator). Deliberately no Super call,
// so the server details do not list this as a mutator. The real game type stays in the server
// details as GameType (server browser details pane, ut-agent status).
class TRUBrowserMut extends Mutator;

var string ReportAs;
var array<string> ForGames;

function GetServerDetails(out GameInfo.ServerResponseLine ServerState)
{
    local int i;

    for (i = 0; i < ForGames.Length; i++)
        if (ServerState.GameType ~= ForGames[i])
        {
            Level.Game.AddServerDetail(ServerState, "GameType", ServerState.GameType);
            ServerState.GameType = ReportAs;
            return;
        }
}

defaultproperties
{
    FriendlyName="TRUBrowser"
    Description="Reports the game type to the server browser as configured in TRUBrowser."
}
