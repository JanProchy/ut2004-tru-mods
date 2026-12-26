// Our page on TAM's F7 > NetCodeSettings tab, in place of TAM's list and text. The engine's controls cannot show
// this layout, so it is painted by hand. Invisible buttons lie over the rows: mouse and keyboard work as usual.
class NetPage extends GUIPanel;

const ROWS = 6;
const BENCH_URL = "https://therealunreal.net/netcode/";

var automated GUIImage i_Paint;
var GUIButton b_Enable, b_Copy, b_Bench, b_Row[ROWS];
var Menu_TabNetcode Tab;
var moCheckBox TamSwitch;                 // TAM's switch, taken off its Extra tab: ours works it
var GUIScrollTextBox OldText;
var float CopiedAt, LinkCopiedAt;
var string Warning, Note, LineText, RateText;    // what the page says now, also for the tests

// While painting
var float LH, FS, Lead;                // line height, font scale, space above the letters in a line
var color Bright, Plain, Dim, Accent, Warm, SelBack, SelEdge, BoxBack, BoxEdge, WarnBack, WarnEdge, HoverBack;

function InitComponent(GUIController MyController, GUIComponent MyOwner)
{
    local int i;

    Super.InitComponent(MyController, MyOwner);
    b_Enable = MakeButton("NoBackground");
    b_Enable.OnClick = EnableClick;
    for (i = 0; i < ROWS; ++i)
    {
        b_Row[i] = MakeButton("NoBackground");
        b_Row[i].Tag = i;
        b_Row[i].OnClick = RowClick;
    }
    b_Copy = MakeButton("SquareButton");
    b_Copy.Caption = "Copy report";
    b_Copy.FontScale = FNS_Small;
    b_Copy.OnClick = CopyClick;
    b_Bench = MakeButton("SquareButton");
    b_Bench.Caption = "Copy NetBench link";
    b_Bench.FontScale = FNS_Small;
    b_Bench.OnClick = BenchClick;
}

// Placed in pixels while painting.
function GUIButton MakeButton(string Style)
{
    local GUIButton B;

    B = new(None) class'GUIButton';
    B.StyleName = Style;
    B.bNeverScale = true;
    B.bStandardized = false;
    B.bMouseOverSound = false;
    AppendComponent(B, true);
    B.bBoundToParent = false;
    B.bScaleToParent = false;
    return B;
}

// TAM's list stays alive but unseen: it saves TAM's modes. Its "Enable Netcode" switch leaves the Extra tab.
function TakeOver(Menu_Menu3SPN Menu, Menu_TabNetcode NewTab)
{
    Tab = NewTab;
    OldText = Tab.TextBox;
    Tab.RemoveComponent(Tab.CB_NetcodeMode);
    Tab.RemoveComponent(Tab.TextBox);
    TamSwitch = Menu.DamageTab.Netcodeenable;
    if (TamSwitch != None)
        Menu.DamageTab.RemoveComponent(TamSwitch);
    RemapComponents();
}

// The removed controls are nobody's children any more, so they are ours to free.
event Free()
{
    if (Tab != None && Tab.CB_NetcodeMode != None)
        Tab.CB_NetcodeMode.Free();
    if (OldText != None)
        OldText.Free();
    if (TamSwitch != None)
        TamSwitch.Free();
    Tab = None;
    OldText = None;
    TamSwitch = None;
    Super.Free();
}

// Not kept: a menu must not hold an actor over a map change.
function NetChoice Choice()
{
    local NetChoice N;

    if (PlayerOwner() != None)
        foreach PlayerOwner().DynamicActors(class'NetChoice', N)
            if (N.PlayerOwner == PlayerOwner())
                return N;
    return None;
}

function bool RowClick(GUIComponent Sender)
{
    if (Choice() != None)
        Choice().Pick(Sender.Tag);
    return true;
}

function bool EnableClick(GUIComponent Sender)
{
    if (Choice() != None)
        Choice().ToggleEnabled();
    return true;
}

function bool CopyClick(GUIComponent Sender)
{
    PlayerOwner().CopyToClipboard(Report());
    b_Copy.Caption = "Copied";
    CopiedAt = PlayerOwner().Level.TimeSeconds;
    return true;
}

// Our measurements of all netcodes. Only copied: on Linux the engine's LaunchURL quits the game first.
function bool BenchClick(GUIComponent Sender)
{
    PlayerOwner().CopyToClipboard(BENCH_URL);
    b_Bench.Caption = "Copied";
    LinkCopiedAt = PlayerOwner().Level.TimeSeconds;
    return true;
}

// Everything that helps to find out why a shot did not count.
function string Report()
{
    local NetChoice N;
    local PlayerController PC;
    local string S, NL, List;
    local float JU, JD, LU, LD;
    local int i;

    PC = PlayerOwner();
    N = Choice();
    NL = Chr(13) $ Chr(10);
    S = "TUS TAM netcode report" $ NL $ class'TRUnet.TruMenuPage'.static.SessionText(PC, NL) $ NL $ NL;
    if (N != None)
    {
        for (i = 0; i < ROWS; ++i)
            if (N.IsOffered(i))
                List = List $ ", " $ N.Title(i);
        S = S $ "Enable Netcode:" @ N.IsEnabled() $ NL
            $ "Playing with:" @ ActiveTitle(N) $ NL
            $ "Your choice:" @ N.WantedTitle() $ ", gives" @ N.Title(N.Resolve()) $ NL
            $ "Saved TUS mode:" @ N.Title(N.SavedMode()) $ NL
            $ "On this server:" @ Mid(List, 2) $ NL
            $ "Ping:" @ (4 * PC.PlayerReplicationInfo.Ping) @ "ms on the scoreboard" $ NL;
        if (N.Connection(JU, JD, LU, LD))
            S = S $ "Round trip:" @ RoundTrips(N) $ NL
                $ "Jitter:" @ One(JU) @ "ms up," @ One(JD) @ "ms down" $ NL
                $ "Packet loss:" @ One(LU) @ "% up," @ One(LD) @ "% down, last" @ Min(N.Pongs, ArrayCount(N.RoundTrip)) @ "answers" $ NL
                $ "Server tick rate:" @ One(1 / FMax(0.001, N.ServerTick)) @ "now," @ Rate(N.ServerRate, N.ServerLow) $ NL;
        S = S $ "Your FPS in play:" @ Rate(N.TickRate(), N.TickLow) $ NL
            $ "Net updates sent:" @ Sent(N) $ "," @ UpdateSetting(PC) $ NL;
        if (PC.Pawn != None && PC.Pawn.Weapon != None)
            S = S $ "Weapon in hand:" @ PC.Pawn.Weapon.Class $ NL;
        S = S $ "Smoothing of other players:" @ class'NetChoice'.default.ProxySmoothTime $ NL;
    }
    return S $ NL $ class'TRUnet.TruMenuPage'.static.ReportText(PC, NL) $ NL;
}

static function string Rate(float Average, float Low)
{
    if (Low == 0)
        return "not measured yet";
    return One(Average) @ "average," @ One(Low) @ "in the worst second";
}

static function string Sent(NetChoice N)
{
    if (N.TickLow == 0)
        return "not measured yet";
    return One(N.MoveRate()) @ "per second";
}

// More can go out than the setting says: see README, "FPS and net updates".
static function string UpdateSetting(PlayerController PC)
{
    if (RePlayer(PC) == None || RePlayer(PC).TimeBetweenUpdates <= 0)
        return "setting unknown";
    return "set to" @ int(class'RePlayer'.default.DesiredNetUpdateRate + 0.5) $ ", the server allows"
        @ int(1 / RePlayer(PC).TimeBetweenUpdates + 0.5);
}

function string RoundTrips(NetChoice N)
{
    local float Low, High, Sum;
    local int i, Num;

    Num = Min(N.Pongs, ArrayCount(N.RoundTrip));
    Low = N.RoundTrip[0];
    High = Low;
    for (i = 0; i < Num; ++i)
    {
        Low = FMin(Low, N.RoundTrip[i]);
        High = FMax(High, N.RoundTrip[i]);
        Sum += N.RoundTrip[i];
    }
    return One(1000 * Low) $ " /" @ One(1000 * Sum / Num) $ " /" @ One(1000 * High) @ "ms (min / average / max)";
}

static function string One(float V)
{
    local int T;

    T = int(10 * V + 0.5);
    return (T / 10) $ "." $ int(T % 10);
}

function string ActiveTitle(NetChoice N)
{
    if (N.Active() < 0)
        return "no netcode";
    return N.Title(N.Active());
}

static function string Line(int Index)
{
    switch (Index)
    {
        case 0: return "Server rewind, the same buffer for everybody";
        case 1: return "Server rewind by your delay plus a buffer";
        case 2: return "Server rewind by your delay, no buffer";
        case 3: return "Works the same as Clamp";
        case 4: return "Server rewind by your average ping";
        case 5: return "Server rewind to your shot, small tolerance";
    }
    return "";
}

static function string About(int Index)
{
    switch (Index)
    {
        case 0: return "The original 3SPN netcode. Everybody gets the same buffer, about two server frames. Each shot is checked once.";
        case 1: return "By horst and invzz. Adds a buffer to your measured delay: 20 ms for most players, more at very high ping. Each shot is checked once.";
        case 2: return "Uses your measured delay without extra time. Each shot is checked once.";
        case 3: return "Meant to use a smaller buffer than Clamp. In this version both add none, so they behave the same.";
        case 4: return "The netcode of the MiA server. The rewind follows your average ping, and the server looks for the moment that matches the hit your client reports.";
        case 5: return "The server rewinds to the moment of your shot and decides. If your game reported a hit and it finds none, it also tries up to about 70 ms earlier and later, and counts a shot that misses the body by a hair.";
    }
    return "";
}

// ---------------------------------------------------------------- painting

function Fill(Canvas C, float X, float Y, float W, float H, color Col)
{
    C.Style = 5;   // STY_Alpha
    C.DrawColor = Col;
    C.SetPos(X, Y);
    C.DrawTile(Texture'Engine.WhiteSquareTexture', W, H, 0, 0, 1, 1);
}

function Frame(Canvas C, float X, float Y, float W, float H, color Col)
{
    Fill(C, X, Y, W, 1, Col);
    Fill(C, X, Y + H - 1, W, 1, Col);
    Fill(C, X, Y, 1, H, Col);
    Fill(C, X + W - 1, Y, 1, H, Col);
}

function float Wide(Canvas C, string S)
{
    local float XL, YL;

    C.TextSize(S, XL, YL);
    return XL;
}

// Returns where the text ends.
function float Say(Canvas C, float X, float Y, string S, color Col)
{
    C.Style = 5;
    C.DrawColor = Col;
    C.SetPos(X, Y + Lead);
    C.DrawTextClipped(S);
    return X + Wide(C, S);
}

function SayRight(Canvas C, float X, float Y, string S, color Col)
{
    Say(C, X - Wide(C, S), Y, S, Col);
}

// Wrapped text. Returns the number of lines. Only counts them with bCount.
function int Wrap(Canvas C, float X, float Y, float W, string S, color Col, optional bool bCount)
{
    local string Row, Word;
    local int i, N;

    while (S != "")
    {
        i = InStr(S, " ");
        if (i < 0)
        {
            Word = S;
            S = "";
        }
        else
        {
            Word = Left(S, i);
            S = Mid(S, i + 1);
        }
        if (Row != "" && Wide(C, Row @ Word) > W)
        {
            if (!bCount)
                Say(C, X, Y + N * LH, Row, Col);
            ++N;
            Row = Word;
        }
        else if (Row == "")
            Row = Word;
        else
            Row = Row @ Word;
    }
    if (Row != "")
    {
        if (!bCount)
            Say(C, X, Y + N * LH, Row, Col);
        ++N;
    }
    return N;
}

function Place(GUIButton B, float X, float Y, float W, float H)
{
    if (B.WinLeft != X || B.WinTop != Y || B.WinWidth != W || B.WinHeight != H)
        B.SetPosition(X, Y, W, H);
}

function bool Paint(Canvas C)
{
    local NetChoice N;
    local float X, Y, W, H, XL, YL, OldX, OldY, OldSX, OldSY, OldCX, OldCY;

    N = Choice();
    if (N == None || PlayerOwner().PlayerReplicationInfo == None)
        return true;
    if (CopiedAt != 0 && Abs(PlayerOwner().Level.TimeSeconds - CopiedAt) > 2)
    {
        CopiedAt = 0;
        b_Copy.Caption = "Copy report";
    }
    if (LinkCopiedAt != 0 && Abs(PlayerOwner().Level.TimeSeconds - LinkCopiedAt) > 2)
    {
        LinkCopiedAt = 0;
        b_Bench.Caption = "Copy NetBench link";
    }
    OldX = C.OrgX; OldY = C.OrgY; OldCX = C.ClipX; OldCY = C.ClipY; OldSX = C.FontScaleX; OldSY = C.FontScaleY;
    C.SetOrigin(0, 0);
    C.SetClip(C.SizeX, C.SizeY);
    C.Font = Controller.GetMenuFont("UT2SmallFont").GetFont(C.SizeX);
    C.FontScaleX = 1;
    C.FontScaleY = 1;
    X = i_Paint.Bounds[0];
    Y = i_Paint.Bounds[1] + 0.009 * C.SizeY;   // with two rows of tabs the frame covers the top edge
    W = i_Paint.Bounds[2] - X;
    H = i_Paint.Bounds[3] - Y;
    // A small screen: shrink the text until everything fits
    FS = 1;
    C.TextSize("Wg", XL, YL);
    if (YL * 28.75 > H)
        FS = H / (YL * 28.75);
    C.TextSize("The netcode of the MiA server. The rewind follows your average ping", XL, YL);
    if (XL * FS > W * 0.62)
        FS = W * 0.62 / XL;
    C.FontScaleX = FS;
    C.FontScaleY = FS;
    // Room left over goes between the lines
    LH = YL * FS * FClamp(H / (YL * FS * 29.75), 1.0, 1.4);
    Lead = 0.5 * (LH - YL * FS);
    PaintPage(C, N, X, Y, W, H);
    C.FontScaleX = OldSX;
    C.FontScaleY = OldSY;
    C.SetOrigin(OldX, OldY);
    C.SetClip(OldCX, OldCY);
    return true;
}

function PaintPage(Canvas C, NetChoice N, float X, float Y, float W, float H)
{
    local float X2, RowH, Half, Pad, JU, JD, LU, LD;
    local int Ping, Lines, i;
    local bool bOn, bMissing;
    local string S;

    Pad = 0.5 * LH;
    RowH = 1.35 * LH;
    bOn = N.IsEnabled();
    Ping = 4 * PlayerOwner().PlayerReplicationInfo.Ping;

    // The connection
    X2 = Say(C, X, Y, "Ping ", Dim);
    X2 = Say(C, X2, Y, Ping @ "ms", Bright);
    X2 = Say(C, X2 + 2 * LH, Y, "Jitter ", Dim);
    if (N.Connection(JU, JD, LU, LD))
    {
        LineText = "up" @ int(JU + 0.5) @ " down" @ int(JD + 0.5) @ "ms";
        X2 = Say(C, X2, Y, LineText, Bright);
        X2 = Say(C, X2 + 2 * LH, Y, "Packet loss ", Dim);
        S = "up" @ int(LU + 0.5) @ " down" @ int(LD + 0.5) @ "%";
        LineText = LineText $ "," @ S;
        X2 = Say(C, X2, Y, S, Bright);
    }
    else
    {
        X2 = Say(C, X2, Y, "measuring", Plain);
        LineText = "";
    }
    Y += 1.25 * LH;
    // What the shots depend on besides the line, measured during play
    RateText = "-";
    if (N.TickLow > 0)
        RateText = int(N.TickRate() + 0.5) @ "(low" @ int(N.TickLow + 0.5) $ ")";
    X2 = Say(C, X, Y, "FPS ", Dim);
    X2 = Say(C, X2, Y, RateText, Bright);
    X2 = Say(C, X2 + 2 * LH, Y, "Netspeed ", Dim);
    X2 = Say(C, X2, Y, string(PlayerOwner().Player.CurrentNetSpeed), Bright);
    X2 = Say(C, X2 + 2 * LH, Y, "Net updates ", Dim);
    S = "-";
    if (N.TickLow > 0)
        S = int(N.MoveRate() + 0.5) $ "/s";
    RateText = RateText $ "," @ S;
    X2 = Say(C, X2, Y, S, Bright);
    X2 = Say(C, X2 + 2 * LH, Y, "Server tick ", Dim);
    S = "-";
    if (N.Pongs > 0)
        S = int(1 / FMax(0.001, N.ServerTick) + 0.5) $ "/s";
    RateText = RateText $ "," @ S;
    Say(C, X2, Y, S, Bright);
    Y += 1.25 * LH;
    X2 = Say(C, X, Y, "You play with ", Dim);
    Say(C, X2, Y, ActiveTitle(N), Bright);
    Y += 1.4 * LH;
    Fill(C, X, Y, W, 1, BoxEdge);
    Y += Pad;

    // The switch
    Place(b_Enable, X, Y, 0.25 * W, 1.2 * LH);
    if (b_Enable.IsInBounds())
        Fill(C, X - 3, Y - 3, 0.25 * W, 1.2 * LH + 6, HoverBack);
    Fill(C, X, Y, 1.1 * LH, 1.1 * LH, BoxBack);
    Frame(C, X, Y, 1.1 * LH, 1.1 * LH, SelEdge);
    if (bOn)
        Fill(C, X + 0.28 * LH, Y + 0.28 * LH, 0.55 * LH, 0.55 * LH, Warm);
    Say(C, X + 1.6 * LH, Y + 0.05 * LH, "Enable Netcode", Accent);
    if (bOn)
        S = "On: the server rewinds the other players by your delay. Aim straight at the target.";
    else
        S = "Off: no lag compensation, whatever you pick below. Aim ahead of a moving target, in the direction it runs. At your ping that is about"
            @ One(440.0 * Ping / 1000 / 50) @ "body widths for a running player.";
    Lines = Wrap(C, X + 0.27 * W, Y, 0.73 * W, S, Plain);
    Y += Max(2, Lines) * LH + 0.6 * LH;

    // A choice this server does not have
    bMissing = !N.IsOffered(N.Wanted());
    Warning = "";
    if (bMissing && bOn)
    {
        Warning = "Your choice" @ N.WantedTitle() @ "is not available on this server. You play with" @ N.Title(N.Resolve())
            @ "instead. Your choice stays saved until you pick another one.";
        Lines = Wrap(C, X, Y, W - 2 * LH, Warning, Bright, true);
        Fill(C, X, Y, W, (Lines + 0.7) * LH, WarnBack);
        Frame(C, X, Y, W, (Lines + 0.7) * LH, WarnEdge);
        Wrap(C, X + LH, Y + 0.35 * LH, W - 2 * LH, Warning, Bright);
        Y += (Lines + 1.2) * LH;
    }

    // The list
    for (i = 0; i < ROWS; ++i)
        b_Row[i].bVisible = false;
    if (N.IsOffered(5) || N.IsOffered(4) || N.Wanted() > 3 || N.Wanted() < 0)
    {
        Say(C, X, Y, "Additional netcode modes", Accent);
        Y += 1.2 * LH;
        PaintRow(C, N, 5, X, Y, W, RowH, bOn);
        PaintRow(C, N, 4, X, Y, W, RowH, bOn);
        if (N.Wanted() < 0)
            PaintMissing(C, N.WantedTitle(), X, Y, W, RowH);
        Y += 0.6 * LH;
    }
    Say(C, X, Y, "TUS netcode modes", Accent);
    Y += 1.2 * LH;
    PaintRow(C, N, 1, X, Y, W, RowH, bOn);
    PaintRow(C, N, 0, X, Y, W, RowH, bOn);
    PaintRow(C, N, 2, X, Y, W, RowH, bOn);
    PaintRow(C, N, 3, X, Y, W, RowH, bOn);
    Y += 0.6 * LH;

    // The two boxes
    Half = 0.49 * W;
    Fill(C, X, Y, Half, 8.6 * LH, BoxBack);
    Frame(C, X, Y, Half, 8.6 * LH, BoxEdge);
    Say(C, X + Pad, Y + 0.4 * LH, N.Title(N.Resolve()), Accent);
    Wrap(C, X + Pad, Y + 1.7 * LH, Half - 2 * Pad, About(N.Resolve()), Plain);
    Fill(C, X + W - Half, Y, Half, 8.6 * LH, BoxBack);
    Frame(C, X + W - Half, Y, Half, 8.6 * LH, BoxEdge);
    PaintShots(C, N, X + W - Half + Pad, Y + 0.4 * LH, Half - 2 * Pad);
    Y += 9.1 * LH;

    // What the next spawn brings, and the report
    Note = "";
    if (PlayerOwner().Pawn != None && N.Played != N.WantedFamily())
    {
        if (bOn)
            Note = N.Title(N.Resolve()) @ "starts on your next spawn.";
        else
            Note = "Lag compensation goes off on your next spawn.";
    }
    if (Note != "")
        Say(C, X, Y + 0.25 * LH, Note, Accent);
    else
        Say(C, X, Y + 0.25 * LH, "All measured: therealunreal.net/netcode", Dim);
    Place(b_Copy, X + W - 9 * LH, Y, 9 * LH, 1.5 * LH);
    Place(b_Bench, X + W - 21.5 * LH, Y, 12 * LH, 1.5 * LH);
}

function PaintRow(Canvas C, NetChoice N, int Index, float X, out float Y, float W, float RowH, bool bOn)
{
    local color Name, Text;
    local bool bSel;
    local float D;

    if (!N.IsOffered(Index))
    {
        if (N.Wanted() == Index)
            PaintMissing(C, N.Title(Index), X, Y, W, RowH);
        return;
    }
    bSel = N.Resolve() == Index;
    b_Row[Index].bVisible = true;
    Place(b_Row[Index], X, Y, W, RowH);
    Name = Bright;
    Text = Plain;
    if (!bOn)
    {
        Name = Dim;
        Text = Dim;
    }
    if (bSel && bOn)
    {
        Fill(C, X, Y, W, RowH, SelBack);
        Frame(C, X, Y, W, RowH, SelEdge);
        Text = Bright;
    }
    else if (b_Row[Index].IsInBounds())
        Fill(C, X, Y, W, RowH, HoverBack);
    D = 0.7 * LH;
    Frame(C, X + 0.5 * LH, Y + 0.5 * (RowH - D), D, D, SelEdge);
    if (bSel)
        Fill(C, X + 0.5 * LH + 3, Y + 0.5 * (RowH - D) + 3, D - 6, D - 6, Warm);
    Say(C, X + 1.8 * LH, Y + 0.5 * (RowH - LH), N.Title(Index), Name);
    Say(C, X + 0.27 * W, Y + 0.5 * (RowH - LH), Line(Index), Text);
    Y += RowH;
}

function PaintMissing(Canvas C, string Name, float X, out float Y, float W, float RowH)
{
    Frame(C, X, Y, W, RowH, Dim);
    Say(C, X + 1.8 * LH, Y + 0.5 * (RowH - LH), Name, Dim);
    Say(C, X + 0.27 * W, Y + 0.5 * (RowH - LH), "Your choice, not on this server", Dim);
    Y += RowH;
}

function PaintShots(Canvas C, NetChoice N, float X, float Y, float W)
{
    local NewNet_PRI P;
    local int L, S, SeenL, SeenS;   // the Lightning Gun and the Shock beam of the netcode shown
    local float A, B;

    P = class'TRUnet.NewNet_PRI'.static.Find(PlayerOwner().PlayerReplicationInfo);
    // The netcode in use, else the one that has shots. The report has both.
    if (P != None && (N.Active() == 4 || (N.Active() != 5 && P.Shots[0] + P.Shots[1] == 0)))
        L = 2;
    S = L + 1;
    if (P == None || (N.Active() < 4 && P.Shots[L] + P.Shots[S] == 0))
    {
        Say(C, X, Y, "Your hitscan, this match", Accent);
        Wrap(C, X, Y + 1.3 * LH, W, "Only TRUnet and HexedNET report what the server did with your shots.", Plain);
        return;
    }
    Say(C, X, Y, "Your" @ N.Title(5 - L / 2) @ "hitscan, this match", Accent);
    Y += 1.3 * LH;
    A = X + 0.74 * W;
    B = X + W;
    SeenL = P.Hits[L] + P.Fixed[L] + P.Tolerated[L] + P.Unreg[L];
    SeenS = P.Hits[S] + P.Fixed[S] + P.Tolerated[S] + P.Unreg[S];
    SayRight(C, A, Y, "Shock", Dim);
    SayRight(C, B, Y, "Lightning", Dim);
    Y += LH;
    PaintCount(C, X, Y, A, B, "Shots", string(P.Shots[S]), P.Shots[L], Bright);
    PaintCount(C, X, Y, A, B, "Hits you saw", string(SeenS), SeenL, Bright);
    PaintCount(C, X, Y, A, B, "Server counted", string(SeenS - P.Unreg[S]), SeenL - P.Unreg[L], Bright);
    PaintCount(C, X, Y, A, B, "Not counted (unreg)", string(P.Unreg[S]), P.Unreg[L], Warm);
    PaintCount(C, X, Y, A, B, "Stopped by a projectile", "-", P.Cores[L] + P.Blocked[L], Bright);   // beams at cores are not counted
}

function PaintCount(Canvas C, float X, out float Y, float A, float B, string S, string V1, int V0, color Col)
{
    Say(C, X, Y, S, Plain);
    SayRight(C, A, Y, V1, Col);
    SayRight(C, B, Y, string(V0), Col);
    Y += LH;
}

defaultproperties
{
    WinTop=0.0
    WinLeft=0.0
    WinWidth=1.0
    WinHeight=1.0
    bBoundToParent=True
    bScaleToParent=True

    Begin Object Class=GUIImage Name=PaintArea
        WinTop=0.045
        WinLeft=0.035
        WinWidth=0.93
        WinHeight=0.90
        bBoundToParent=True
        bScaleToParent=True
        RenderWeight=0.1
        OnDraw=NetPage.Paint
    End Object
    i_Paint=PaintArea

    Bright=(R=255,G=255,B=255,A=255)
    Plain=(R=195,G=211,B=242,A=255)
    Dim=(R=150,G=172,B=214,A=255)
    Accent=(R=255,G=230,B=0,A=255)
    Warm=(R=255,G=180,B=0,A=255)
    SelBack=(R=28,G=93,B=184,A=230)
    SelEdge=(R=127,G=212,B=255,A=255)
    BoxBack=(R=8,G=22,B=52,A=190)
    BoxEdge=(R=42,G=79,B=143,A=255)
    WarnBack=(R=74,G=50,B=8,A=235)
    WarnEdge=(R=122,G=88,B=24,A=255)
    HoverBack=(R=20,G=64,B=127,A=200)
}
