class TeamColorShockComboVortex extends ShockComboVortex;

var int TeamNum;
var bool bColorSet;

var ColorModifier Alpha;
var bool bAlphaSet;
var TruSettings Settings;

simulated function bool CanUseColors()
{
   local TruServerInfo RepInfo;

    RepInfo = class'TruServerInfo'.static.Find(Level.GetLocalPlayerController());
    if(RepInfo != None)
        return RepInfo.bAllowColorWeapons;

    return false;
}

simulated function PostNetBeginPlay()
{
    super.PostNetBeginPlay();

    if(Level.NetMode == NM_DedicatedServer)
        return;

    SetColors();
}
simulated function SetColors()
{
    local Color color;

    if(Level.NetMode == NM_DedicatedServer || bDeleteMe || bColorSet)
        return;
    if(Settings == None)
        Settings = class'TruSettings'.static.Get();
    if(Settings == None)
        return;
    if(!Settings.bTeamColorShock || !CanUseColors() || (TeamNum != 0 && TeamNum != 1))
        return;

    if(Alpha == None)
    {
        // No material from the host: stock look.
        if(Settings.ShockVortexSkin == None)
            return;
        Alpha = ColorModifier(Level.ObjectPool.AllocateObject(class'ColorModifier'));
        if(Alpha == None)
            return;
        Alpha.Material = Settings.ShockVortexSkin;
        Alpha.AlphaBlend = true;
        Alpha.RenderTwoSided = true;
        Alpha.Color.A = 255;
        Skins[0] = Alpha;
        bAlphaSet = true;
    }

    if(TeamNum == 255)
        return;

    if(bColorSet)
        return;

    if(Level.NetMode != NM_DedicatedServer)
    {
        if(Settings.bTeamColorShock && !bColorSet)
        {
            if(CanUseColors())
            {
                if(TeamNum == 0 || TeamNum == 1)
                {
                    LightBrightness=210;
                    color = class'TeamColorManager'.static.GetColor(TeamNum, Level.GetLocalPlayerController());
                    LightHue = class'TeamColorManager'.static.GetHue(color);

                    Alpha.Color.R = color.R;
                    Alpha.Color.G = color.G;
                    Alpha.Color.B = color.B;
                    bColorSet=true;
                }
            }

            bColorSet=true;
        }
    }
}

simulated function Tick(float DT)
{
    super.Tick(DT);
    SetColors();
}

simulated function Destroyed()
{
	if ( bAlphaSet )
	{
		Skins[0] = None;
		Level.ObjectPool.FreeObject(Alpha);
		Alpha = None;
		bAlphaSet = false;
	}

	super.Destroyed();
}

defaultproperties
{
    TeamNum=255
    bColorSet=false
}
