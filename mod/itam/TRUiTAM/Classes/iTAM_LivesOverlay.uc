// Lives counter in the bottom right corner, above the ammo box: one pip per life, team coloured
// for the lives left, grey for the lost ones. Shows the viewed player (yourself, or the player you
// spectate). Client only.
class iTAM_LivesOverlay extends HudOverlay;

var iTAM_Lives Cached;

simulated function iTAM_Lives FindLives(PlayerReplicationInfo PRI)
{
    local iTAM_Lives L;

    if(Cached != None && !Cached.bDeleteMe && Cached.PRI == PRI)
        return Cached;

    Cached = None;
    foreach DynamicActors(class'iTAM_Lives', L)
        if(L.PRI == PRI)
        {
            Cached = L;
            break;
        }
    return Cached;
}

simulated function Render(Canvas C)
{
    local HUD H;
    local PlayerReplicationInfo PRI;
    local iTAM_Lives L;
    local int i, N;
    local float Scale, S, Gap, Pad, X, Y, Right, Bottom, W, TW, TH;
    local string Label;
    local color Team, Lost;

    H = HUD(Owner);
    if(H == None || H.PlayerOwner == None)
        return;

    PRI = H.PawnOwnerPRI;
    if(PRI == None)
        PRI = H.PlayerOwner.PlayerReplicationInfo;
    if(PRI == None || PRI.bOnlySpectator || PRI.Team == None)
        return;

    L = FindLives(PRI);
    if(L == None || L.MaxLives == 0)
        return;

    N = Max(L.MaxLives, L.Lives);
    Scale = C.ClipY / 768.0;
    S = 18.0 * Scale;
    Gap = 6.0 * Scale;
    Pad = 8.0 * Scale;
    Right = C.ClipX - 16.0 * Scale;
    Bottom = C.ClipY - 72.0 * Scale;

    if(PRI.Team.TeamIndex == 0)
        Team = class'Canvas'.static.MakeColor(255, 64, 64, 255);
    else
        Team = class'Canvas'.static.MakeColor(80, 140, 255, 255);
    Lost = class'Canvas'.static.MakeColor(70, 70, 70, 200);

    if(L.Lives == 0)
        Label = "OUT";
    else if(L.Lives == 1 && N > 1)
        Label = "LAST LIFE";
    else
        Label = "LIVES" @ L.Lives;

    C.Font = H.GetFontSizeIndex(C, -2);
    C.TextSize(Label, TW, TH);

    if(N <= 10)
        W = N * S + (N - 1) * Gap;
    else
        W = 0;
    W = FMax(W, TW);

    // backdrop
    C.Style = ERenderStyle.STY_Alpha;
    C.DrawColor = class'Canvas'.static.MakeColor(0, 0, 0, 130);
    C.SetPos(Right - W - Pad, Bottom - S - TH - Gap - Pad);
    C.DrawTile(Texture'Engine.WhiteSquareTexture', W + 2 * Pad, S + TH + Gap + 2 * Pad, 0, 0, 8, 8);

    // label, right aligned above the pips
    if(L.Lives == 0)
        C.DrawColor = Lost;
    else if(L.Lives == 1 && N > 1)
        C.DrawColor = class'Canvas'.static.MakeColor(255, 210, 0, 255);
    else
        C.DrawColor = class'Canvas'.static.MakeColor(255, 255, 255, 255);
    C.SetPos(Right - TW, Bottom - S - Gap - TH);
    C.DrawTextClipped(Label);

    if(N > 10)
        return;

    // pips, the lives left on the left, the lost ones on the right
    Y = Bottom - S;
    for(i = 0; i < N; i++)
    {
        X = Right - W + i * (S + Gap);
        if(i < L.Lives)
            C.DrawColor = Team;
        else
            C.DrawColor = Lost;
        C.SetPos(X, Y);
        C.DrawTile(Texture'Engine.WhiteSquareTexture', S, S, 0, 0, 8, 8);
    }
}

defaultproperties
{
}
