// Told to a player whose death only cost a life: Switch = lives left.
class iTAM_Message extends LocalMessage;

static function string GetString(
    optional int Switch,
    optional PlayerReplicationInfo RelatedPRI_1,
    optional PlayerReplicationInfo RelatedPRI_2,
    optional Object OptionalObject
    )
{
    if(Switch == 1)
        return "LAST LIFE";
    return Switch @ "LIVES LEFT";
}

static function color GetColor(
    optional int Switch,
    optional PlayerReplicationInfo RelatedPRI_1,
    optional PlayerReplicationInfo RelatedPRI_2
    )
{
    if(Switch == 1)
        return class'Canvas'.static.MakeColor(255, 210, 0, 255);
    return Default.DrawColor;
}

defaultproperties
{
     bIsSpecial=True
     bIsUnique=True
     bIsConsoleMessage=False
     bFadeMessage=True
     Lifetime=2
     DrawColor=(R=255,G=255,B=255,A=255)
     StackMode=SM_Down
     PosY=0.600000
     FontSize=1
}
