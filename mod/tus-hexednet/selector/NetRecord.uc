// Which netcode a player last played with, for counting. One section per player in TAM's own settings file on the
// server: [<player id hash> NetRecord]. TAM's section of the same player starts with the same hash and stays
// untouched: its NetcodeMode is sent back to the client as a TAM mode, so ours must not go there.
class NetRecord extends Object
    config(TAMv45PlayerSettings)
    PerObjectConfig;

var config string Netcode;      // a NetChoice.Title
var config string LastPlayed;   // yyyy-mm-dd, server time

static function Write(string PlayerID, string NewNetcode, string Day)
{
    local NetRecord R;

    R = NetRecord(FindObject("Package." $ PlayerID, class'NetRecord'));
    if (R == None)
        R = new(None, PlayerID) class'NetRecord';
    if (R == None || (R.Netcode == NewNetcode && R.LastPlayed == Day))
        return;
    R.Netcode = NewNetcode;
    R.LastPlayed = Day;
    R.SaveConfig();
}
