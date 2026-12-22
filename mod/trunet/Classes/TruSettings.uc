// What a client chose, for the classes of this package. A host with its own settings
// menu (UTComp) writes its values into the instance. Without one the defaults apply.
class TruSettings extends Object;

var TruSettings instance;

var bool bEnableEnhancedNetCode;
var bool bTeamColorRockets, bTeamColorBio, bTeamColorFlak, bTeamColorShock, bTeamColorUseTeam;
// The player's own choices from UTComp V35, off until a host sets them: show the own Shock Combo at once (COMBO-BLAST),
// and send what the Link beam hit here so the host can tell the player when the server disagrees.
var bool bInstantComboBlast, bHitMismatchSound;
var Color TeamColorRed, TeamColorBlue;
// The white materials the team colours tint. A host with team colours supplies them;
// an effect without one keeps its stock look.
var Material ShockBeamSkin, ShockCoreSkin, ShockRingSkin, ShockFlareSkin, ShockFlashSkin, ShockDarkSkin;
var Material ShockVortexSkin, ShockSparkleSkin, GoopSkin, GoopSparksSkin, FlakChunkSkin, FlakShellSkin;

static function TruSettings Get()
{
    if (default.instance == None)
        default.instance = new(None) class'TruSettings';
    return default.instance;
}

static function bool UseNewNet()
{
    return Get().bEnableEnhancedNetCode;
}

defaultproperties
{
    bEnableEnhancedNetCode=True
    TeamColorRed=(R=255,G=0,B=0,A=255)
    TeamColorBlue=(R=0,G=0,B=255,A=255)
}
