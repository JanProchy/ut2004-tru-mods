// Client-side welcome splash: emblem and THE REAL UNREAL wordmark for 6 s right after joining, plus the tune (15 s).
// Shown again only after RepeatMinutes, so map changes do not repeat it.
// Player settings in TRUWelcome.ini:  bShowWelcome, bPlayTune, RepeatMinutes.
class TRUWelcomeInteraction extends Interaction
    config(TRUWelcome);

#exec TEXTURE IMPORT NAME=Emblem FILE=Textures\Emblem.dds GROUP=Welcome MIPS=Off ALPHA=1 DXT=5 LODSET=LODSET_Interface
#exec TEXTURE IMPORT NAME=Title FILE=Textures\Title.dds GROUP=Welcome MIPS=Off ALPHA=1 DXT=5 LODSET=LODSET_Interface
#exec AUDIO IMPORT FILE=Sounds\Welcome.wav NAME=Welcome GROUP=Welcome

var config bool bShowWelcome;
var config bool bPlayTune;
var config int RepeatMinutes;
var config int LastShown;      // client clock in minutes, see ClockMinutes

var Texture EmblemTex, TitleTex, WhiteTex;
var Sound WelcomeSound;
var float Duration;
var float StartTime;
var bool bStarted, bDone;
var bool bAlwaysShow;    // set by TRUWelcomeLink from the server option

// Rough minute counter from the local clock (31-day months); only differences of minutes or hours matter.
static function int ClockMinutes(LevelInfo L)
{
    return ((((L.Year - 2000) * 12 + L.Month) * 31 + L.Day) * 24 + L.Hour) * 60 + L.Minute;
}

event Initialized()
{
    if (ViewportOwner == None || ViewportOwner.Actor == None || !bShowWelcome)
        bDone = true;
}

// Called once right before the splash starts (bAlwaysShow is only known after Initialized).
function bool ShouldShow(LevelInfo L)
{
    local int Now, Ago;

    Now = ClockMinutes(L);
    Ago = Now - LastShown;
    if (!bAlwaysShow && LastShown != 0 && Ago >= 0 && Ago < RepeatMinutes)
        return false;
    LastShown = Now;
    SaveConfig();
    return true;
}

function Tick(float DeltaTime)
{
    if (bDone)
    {
        bRequiresTick = false;
        bVisible = false;
        Master.RemoveInteraction(self);
    }
}

event NotifyLevelChange()
{
    bDone = true;
}

function DrawCentered(Canvas C, Texture T, float W, float H, float CY, int UL, int VL)
{
    C.SetPos((C.ClipX - W) / 2, CY - H / 2);
    C.DrawTile(T, W, H, 0, 0, UL, VL);
}

function PostRender(Canvas C)
{
    local PlayerController PC;
    local float T, A, S, Size, CY, TitleY, Laser, Flash, XL, YL;
    local string Msg;

    if (bDone)
        return;
    PC = ViewportOwner.Actor;
    if (PC == None)
        return;
    // wait until the map is really on screen: during loading and precaching (LevelAction != LEVACT_None = 0)
    // the loading screen covers everything and the 6 seconds would be wasted
    if (!bStarted && PC.Level.LevelAction != 0)
        return;
    if (!bStarted)
    {
        if (!ShouldShow(PC.Level))
        {
            bDone = true;
            return;
        }
        bStarted = true;
        StartTime = PC.Level.TimeSeconds;
        // played on the PlayerController, not the view target, so a pawn dying mid-tune does not cut it off;
        // not attenuated, so it sounds the same wherever the player is
        if (bPlayTune && WelcomeSound != None)
            PC.PlaySound(WelcomeSound,, 1.0, false, 100000.0, 1.0, false);
    }
    T = PC.Level.TimeSeconds - StartTime;
    if (T >= Duration)
    {
        bDone = true;
        return;
    }

    // fade in 0.5 s, hold, fade out the last 0.8 s
    A = 1.0;
    if (T < 0.5)
        A = T / 0.5;
    else if (T > Duration - 0.8)
        A = (Duration - T) / 0.8;
    S = C.ClipY / 1080.0;
    CY = C.ClipY * 0.40;

    C.Style = 5; // STY_Alpha (Actor enums are not visible in an Interaction)

    // darkened veil over the map
    C.SetDrawColor(8, 5, 4, byte(170 * A));
    C.SetPos(0, 0);
    C.DrawTile(WhiteTex, C.ClipX, C.ClipY, 0, 0, 1, 1);

    // laser across the screen (0.5 - 1.4 s), brightest at 0.9 s
    if (T > 0.5 && T < 1.4)
    {
        Laser = 1.0 - Abs(T - 0.9) / 0.5;
        C.SetDrawColor(255, 90, 60, byte(70 * Laser));
        C.SetPos(0, CY - 7 * S);
        C.DrawTile(WhiteTex, C.ClipX, 14 * S, 0, 0, 1, 1);
        C.SetDrawColor(255, 200, 180, byte(230 * Laser));
        C.SetPos(0, CY - 1.5 * S);
        C.DrawTile(WhiteTex, C.ClipX, FMax(2, 3 * S), 0, 0, 1, 1);
    }

    // emblem, slowly breathing
    Size = 330 * S * (1.0 + 0.015 * Sin(T * 2.4));
    C.SetDrawColor(255, 255, 255, byte(255 * A));
    DrawCentered(C, EmblemTex, Size, Size, CY, 512, 512);

    // THE REAL UNREAL (the texture is 1024x256, the lettering fills about 2/3 of its height)
    TitleY = CY + 165 * S + 85 * S;
    DrawCentered(C, TitleTex, 720 * S, 180 * S, TitleY, 1024, 256);

    // welcome line in the engine font
    if (PC.myHUD != None)
        C.Font = PC.myHUD.GetFontSizeIndex(C, -2);
    else
        C.Font = C.SmallFont;
    Msg = "WELCOME";
    if (PC.PlayerReplicationInfo != None)
        Msg = Msg $ ", " $ PC.PlayerReplicationInfo.PlayerName;
    if (PC.GameReplicationInfo != None)
        Msg = Msg $ "   -   " $ PC.GameReplicationInfo.GameName;
    Msg = Msg $ "   -   " $ PC.Level.Title;
    C.StrLen(Msg, XL, YL);
    C.SetDrawColor(216, 198, 161, byte(255 * A));
    C.SetPos((C.ClipX - XL) / 2, TitleY + 85 * S);
    C.DrawText(Msg, false);

    if (PC.myHUD != None)
        C.Font = PC.myHUD.GetFontSizeIndex(C, -4);
    Msg = "F7  3SPN settings     F5  UTComp";
    C.StrLen(Msg, XL, YL);
    C.SetDrawColor(140, 120, 92, byte(255 * A));
    C.SetPos((C.ClipX - XL) / 2, C.ClipY * 0.94);
    C.DrawText(Msg, false);

    // short white flash when the laser fires
    if (T > 0.85 && T < 1.15)
    {
        Flash = 1.0 - Abs(T - 0.92) / 0.23;
        C.SetDrawColor(255, 235, 220, byte(FMax(0, 60 * Flash)));
        C.SetPos(0, 0);
        C.DrawTile(WhiteTex, C.ClipX, C.ClipY, 0, 0, 1, 1);
    }

    C.Style = 1; // STY_Normal
    C.SetDrawColor(255, 255, 255, 255);
}

defaultproperties
{
    bShowWelcome=True
    bPlayTune=True
    RepeatMinutes=60
    Duration=6.0
    bVisible=True
    bActive=False
    bRequiresTick=True
    EmblemTex=Texture'TRUWelcome.Welcome.Emblem'
    TitleTex=Texture'TRUWelcome.Welcome.Title'
    WhiteTex=Texture'Engine.WhiteSquareTexture'
    WelcomeSound=Sound'TRUWelcome.Welcome.Welcome'
}
