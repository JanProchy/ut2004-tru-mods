// iTAM's own map list (config section [TRUiTAM_vN.iTAM_MapList]), like TAM and AM each have one.
// ut-agent keeps the lists identical; a shared one would let the map list manager of one game type
// write over the other's.
class iTAM_MapList extends MapListTeamArenaMaster;

defaultproperties
{
}
