// Client-side welcome splash: emblem with a small letter-spaced THE REAL UNREAL for 6 s right after joining (eased fades), plus the tune (15 s).
// Shown again only after RepeatMinutes, so map changes do not repeat it.
// Player settings in TRUWelcome.ini, [Player TRUWelcomeSettings]: bShowWelcome, bPlayTune, RepeatMinutes
// (version-free section, also switched from the F7 menu of the fork).
class TRUWelcomeInteraction extends Interaction;

#exec TEXTURE IMPORT NAME=Emblem FILE=Textures\Emblem.tga GROUP=Welcome MIPS=Off ALPHA=1 LODSET=LODSET_Interface
#exec AUDIO IMPORT FILE=Sounds\Welcome.wav NAME=Welcome GROUP=Welcome

var TRUWelcomeSettings Settings;

var Texture EmblemTex, WhiteTex;
var Sound WelcomeSound;
var float Duration;
var float Elapsed;        // splash time, advanced in Tick with a clamped step (see Tick)
var float FadeIn, FadeOut;
var bool bStarted, bDone;
var bool bAlwaysShow;    // set by TRUWelcomeLink from the server option

// Rough minute counter from the local clock (31-day months); only differences of minutes or hours matter.
static function int ClockMinutes(LevelInfo L)
{
    return ((((L.Year - 2000) * 12 + L.Month) * 31 + L.Day) * 24 + L.Hour) * 60 + L.Minute;
}

event Initialized()
{
    Settings = new(None, "Player") class'TRUWelcomeSettings';
    if (ViewportOwner == None || ViewportOwner.Actor == None || !Settings.bShowWelcome)
        bDone = true;
}

// 0..1 with eased ends, so fades start and stop softly instead of a visible linear kink
static function float Smooth(float X)
{
    X = FClamp(X, 0.0, 1.0);
    return X * X * (3.0 - 2.0 * X);
}

// Called once right before the splash starts (bAlwaysShow is only known after Initialized).
function bool ShouldShow(LevelInfo L)
{
    local int Now, Ago;

    Now = ClockMinutes(L);
    Ago = Now - Settings.LastShown;
    if (!bAlwaysShow && Settings.LastShown != 0 && Ago >= 0 && Ago < Settings.RepeatMinutes)
        return false;
    Settings.LastShown = Now;
    Settings.SaveConfig();
    return true;
}

function Tick(float DeltaTime)
{
    // Own clock instead of Level.TimeSeconds: the first frames after a map load hitch for hundreds of ms
    // (precaching, texture uploads), which made the fade-in jump from invisible to full in one or two frames.
    // Clamping the step to 1/30 s means every fade is spread over at least a handful of rendered frames.
    if (bStarted && !bDone)
        Elapsed += FMin(DeltaTime, 0.033);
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

// Sets the draw colour with an alpha given in 0..255 and says whether to draw at all.
// A DrawColor alpha of 0 does not draw invisibly: the layer comes out fully opaque (seen in a recording as a
// full black screen with the whole logo for a few frames at the very start and end of the fades). So anything
// whose alpha rounds down to 0 is skipped instead of drawn.
function bool Tint(Canvas C, byte R, byte G, byte B, float Alpha)
{
    if (Alpha < 1.0)
        return false;
    C.SetDrawColor(R, G, B, byte(FMin(Alpha, 255.0)));
    return true;
}

function SetFont(Canvas C, PlayerController PC, int Step)
{
    if (PC.myHUD != None)
        C.Font = PC.myHUD.GetFontSizeIndex(C, Step);
    else
        C.Font = C.SmallFont;
}

// One line centred horizontally with extra space between the letters, on whole pixels.
function DrawSpaced(Canvas C, string Text, float Y, float Gap)
{
    local int i, n;
    local float X, W, XL, YL;

    n = Len(Text);
    for (i = 0; i < n; i++)
    {
        C.StrLen(Mid(Text, i, 1), XL, YL);
        W += XL;
    }
    W += Gap * (n - 1);
    X = (C.ClipX - W) / 2;
    for (i = 0; i < n; i++)
    {
        C.StrLen(Mid(Text, i, 1), XL, YL);
        C.SetPos(int(X), int(Y));
        C.DrawText(Mid(Text, i, 1), false);
        X += XL + Gap;
    }
}

function DrawCentered(Canvas C, Texture T, float W, float H, float CY, int UL, int VL)
{
    C.SetPos((C.ClipX - W) / 2, CY - H / 2);
    C.DrawTile(T, W, H, 0, 0, UL, VL);
}

function PostRender(Canvas C)
{
    local PlayerController PC;
    local float T, A, S, Size, CY, TextY, Laser, XL, YL;
    local string Msg;
    local int i, Mid, Half;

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
        Elapsed = 0;
        // played on the PlayerController, not the view target, so a pawn dying mid-tune does not cut it off;
        // not attenuated, so it sounds the same wherever the player is
        if (Settings.bPlayTune && WelcomeSound != None)
            PC.PlaySound(WelcomeSound,, 1.0, false, 100000.0, 1.0, false);
    }
    T = Elapsed;
    if (T >= Duration)
    {
        bDone = true;
        return;
    }

    // eased fade in and out; one alpha drives every layer so nothing pops on its own
    A = Smooth(T / FadeIn) * Smooth((Duration - T) / FadeOut);
    if (A <= 0.0)
        return;
    S = C.ClipY / 1080.0;
    CY = C.ClipY * 0.40;

    C.Style = 5; // STY_Alpha (Actor enums are not visible in an Interaction)

    // darkened veil over the map
    if (Tint(C, 8, 5, 4, 170 * A))
    {
        C.SetPos(0, 0);
        C.DrawTile(WhiteTex, C.ClipX, C.ClipY, 0, 0, 1, 1);
    }

    // soft glowing line behind the emblem: no pulse of its own, it simply follows the overall fade;
    // drawn as 1 px rows on whole pixels with a smooth falloff, so there is no hard bright core and no shimmer
    Mid = int(CY);
    Half = Max(3, int(8 * S));
    for (i = -Half; i <= Half; i++)
    {
        Laser = 1.0 - Abs(float(i)) / float(Half + 1);
        Laser = Laser * Laser;
        if (Tint(C, 255, 120, 90, 80 * Laser * A))
        {
            C.SetPos(0, Mid + i);
            C.DrawTile(WhiteTex, C.ClipX, 1, 0, 0, 1, 1);
        }
    }

    // the emblem carries the splash, slowly breathing
    Size = 300 * S * (1.0 + 0.015 * Sin(T * 2.4));
    if (Tint(C, 255, 255, 255, 255 * A))
        DrawCentered(C, EmblemTex, Size, Size, CY, 512, 512);

    // name of the server: small, letter-spaced, quiet
    TextY = CY + 150 * S + 34 * S;
    SetFont(C, PC, -3);
    if (Tint(C, 196, 72, 56, 235 * A))
        DrawSpaced(C, "THE REAL UNREAL", TextY, FMax(3, 9 * S));
    C.StrLen("A", XL, YL);
    TextY += YL + 22 * S;

    // personal welcome, then game and map in a dimmer line
    SetFont(C, PC, -2);
    Msg = "Welcome";
    if (PC.PlayerReplicationInfo != None)
        Msg = Msg $ ", " $ PC.PlayerReplicationInfo.PlayerName;
    C.StrLen(Msg, XL, YL);
    if (Tint(C, 232, 220, 196, 255 * A))
    {
        C.SetPos(int((C.ClipX - XL) / 2), int(TextY));
        C.DrawText(Msg, false);
    }
    TextY += YL + 6 * S;

    SetFont(C, PC, -4);
    Msg = PC.Level.Title;
    if (PC.GameReplicationInfo != None)
        Msg = PC.GameReplicationInfo.GameName $ "   /   " $ Msg;
    C.StrLen(Msg, XL, YL);
    if (Tint(C, 150, 136, 112, 255 * A))
    {
        C.SetPos(int((C.ClipX - XL) / 2), int(TextY));
        C.DrawText(Msg, false);
    }

    SetFont(C, PC, -4);
    Msg = "F7  3SPN settings     F5  UTComp";
    C.StrLen(Msg, XL, YL);
    if (Tint(C, 120, 106, 86, 220 * A))
    {
        C.SetPos((C.ClipX - XL) / 2, C.ClipY * 0.94);
        C.DrawText(Msg, false);
    }

    C.Style = 1; // STY_Normal
    C.SetDrawColor(255, 255, 255, 255);
}

defaultproperties
{
    Duration=6.0
    FadeIn=0.8
    FadeOut=1.2
    bVisible=True
    bActive=False
    bRequiresTick=True
    EmblemTex=Texture'TRUWelcome.Welcome.Emblem'
    WhiteTex=Texture'Engine.WhiteSquareTexture'
    WelcomeSound=Sound'TRUWelcome.Welcome.Welcome'
}
