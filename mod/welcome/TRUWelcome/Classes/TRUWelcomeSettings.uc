// Real Unreal: switches for the TRUWelcome splash. The same class (name, config file, fields)
// exists in the fork (TRUTAM, F7 switches); both read and write [Player TRUWelcomeSettings] in
// TRUWelcome.ini, a section without a package name, so neither version bump resets it.
class TRUWelcomeSettings extends Object
    config(TRUWelcome)
    PerObjectConfig;

var config bool bShowWelcome;
var config bool bPlayTune;
var config int RepeatMinutes;
var config int LastShown;

defaultproperties
{
    bShowWelcome=True
    bPlayTune=True
    RepeatMinutes=60
}
