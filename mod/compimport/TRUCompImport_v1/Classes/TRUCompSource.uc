// Brightskin, forced model and colored name settings of another UTComp, read from that UTComp's
// own ini on the player's PC (TRUUTComp copies them on its first run, see BS_xPlayer.TRUImportOtherUTComp).
// Only the variable names and layout are shared: each reader subclass is called UTComp_Settings and
// points Config() at another file, so a "ClientSettings" object reads [ClientSettings UTComp_Settings]
// from there. Nothing here is ever saved.
// Defaults = TRUUTComp defaults, so a key a source does not have (UTCompOmni has no OnHUD) copies as ours.
class TRUCompSource extends Object
    Config(TRUCompImport);

struct ColoredNamePair
{
    var color SavedColor[20];
    var string SavedName;
};

var config bool bFirstRun;

var config bool bEnemyBasedSkins;
var config byte ClientSkinModeRedTeammate;
var config byte ClientSkinModeBlueEnemy;
var config byte PreferredSkinColorRedTeammate;
var config byte PreferredSkinColorBlueEnemy;
var config color BlueEnemyUTCompSkinColor;
var config color RedTeammateUTCompSkinColor;
var config color SpawnProtectedUTCompSkinColor;
var config color SpawnProtectedUTCompSkinColorTeam;
var config bool bBlueEnemyModelsForced;
var config bool bRedTeammateModelsForced;
var config string BlueEnemyModelName;
var config string RedTeammateModelName;
var config bool bEnableDarkSkinning;
var config bool bEnemyBasedModels;

var config bool bEnableColoredNamesOnEnemies;
var config bool bEnableColoredNamesOnHUD;
var config bool ballowcoloredmessages;
var config bool bEnableColoredNamesInTalk;
var config int CurrentSelectedColoredName;
var config color ColorName[20];
var config array<ColoredNamePair> ColoredName;

defaultproperties
{
    bFirstRun=True
    bEnemyBasedSkins=False
    ClientSkinModeRedTeammate=2
    ClientSkinModeBlueEnemy=2
    PreferredSkinColorRedTeammate=5
    PreferredSkinColorBlueEnemy=6
    BlueEnemyUTCompSkinColor=(R=0,G=0,B=128,A=255)
    RedTeammateUTCompSkinColor=(R=128,G=0,B=0,A=255)
    SpawnProtectedUTCompSkinColor=(R=128,G=128,B=0,A=255)
    SpawnProtectedUTCompSkinColorTeam=(R=0,G=128,B=128,A=255)
    BlueEnemyModelName="Arclite"
    RedTeammateModelName="Arclite"
    bEnableDarkSkinning=True
    bEnemyBasedModels=False
    bEnableColoredNamesOnHUD=True
    ballowcoloredmessages=True
    bEnableColoredNamesInTalk=True
    CurrentSelectedColoredName=255
    ColorName(0)=(R=255,G=255,B=255,A=255)
    ColorName(1)=(R=255,G=255,B=255,A=255)
    ColorName(2)=(R=255,G=255,B=255,A=255)
    ColorName(3)=(R=255,G=255,B=255,A=255)
    ColorName(4)=(R=255,G=255,B=255,A=255)
    ColorName(5)=(R=255,G=255,B=255,A=255)
    ColorName(6)=(R=255,G=255,B=255,A=255)
    ColorName(7)=(R=255,G=255,B=255,A=255)
    ColorName(8)=(R=255,G=255,B=255,A=255)
    ColorName(9)=(R=255,G=255,B=255,A=255)
    ColorName(10)=(R=255,G=255,B=255,A=255)
    ColorName(11)=(R=255,G=255,B=255,A=255)
    ColorName(12)=(R=255,G=255,B=255,A=255)
    ColorName(13)=(R=255,G=255,B=255,A=255)
    ColorName(14)=(R=255,G=255,B=255,A=255)
    ColorName(15)=(R=255,G=255,B=255,A=255)
    ColorName(16)=(R=255,G=255,B=255,A=255)
    ColorName(17)=(R=255,G=255,B=255,A=255)
    ColorName(18)=(R=255,G=255,B=255,A=255)
    ColorName(19)=(R=255,G=255,B=255,A=255)
}
