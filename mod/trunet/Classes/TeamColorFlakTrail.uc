class TeamColorFlakTrail extends FlakTrail;

var int TeamNum;
var bool bColorSet;

simulated function bool CanUseColors()
{
   local TruServerInfo RepInfo;

    RepInfo = class'TruServerInfo'.static.Find(Level.GetLocalPlayerController());
    if(RepInfo != None)
        return RepInfo.bAllowColorWeapons;

    return false;
}

function SetColors()
{
    local Color color;
    local TruSettings Settings;

    if(bColorSet)
        return;

    if(Level.NetMode != NM_DedicatedServer)
    {
        Settings = class'TruSettings'.static.Get();
        if(Settings.bTeamColorFlak)
        {
            if(CanUseColors())
            {
                if(TeamNum == 0 || TeamNum == 1)
                {
                    color = class'TeamColorManager'.static.GetColor(TeamNum, Level.GetLocalPlayerController());
                    LightHue = class'TeamColorManager'.static.GetHue(color);

                    mColorRange[0].R=color.R;
                    mColorRange[0].G=color.G;
                    mColorRange[0].B=color.B;

                    mColorRange[1].R=color.R;
                    mColorRange[1].G=color.G;
                    mColorRange[1].B=color.B;
                    bColorSet=true;
                }
            }
        }
    }
}

simulated function Tick(float DT)
{
    local TruSettings Settings;

    super.Tick(DT);
    SetColors();

    // Stop once coloured, or once colouring can never start (setting off or disallowed).
    if(bColorSet)
        Disable('Tick');
    else
    {
        Settings = class'TeamColorManager'.static.LocalSettings(Level);
        if(!class'TeamColorManager'.static.ColorsStillPossible(Level, Settings != None && Settings.bTeamColorFlak))
            Disable('Tick');
    }
}

defaultproperties
{
    TeamNum=255
}
