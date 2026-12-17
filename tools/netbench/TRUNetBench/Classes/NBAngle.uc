//-----------------------------------------------------------
// TRUNetBench: how smoothly the opponent moves in this player's view (aim=duel, duel-wall). NBSmooth measures
// one pawn in world coordinates. Here the direction from the own pawn to the opponent is compared, frame by frame,
// with where the last two frames say it should be, so a correction of either pawn counts by what it does on screen.
// The own turning (aim) is not part of it. A jump of 0.35 degrees and more (about a head's radius at 1600 uu) is a
// snap; a relative jump over 300 uu is a teleport by the bench and is not counted.
//-----------------------------------------------------------
class NBAngle extends Object;

const SNAP = 0.35;
const TELEPORT = 300.0;

var vector R1, R2;
var float Dt1;
var int Hist;
var int Frames, Snaps, Teleports;
var float Secs, SnapSum, MaxRes;
var int Bins[7];            // residual degrees: <0.05, -0.1, -0.2, -0.35, -0.7, -1.5, 1.5+

function Reset()
{
    Hist = 0;
}

function Update(vector R, float Dt)
{
    local vector Pred;
    local float Res;

    if (Dt <= 0)
        return;
    if (Hist >= 2 && Dt1 > 0)
    {
        Pred = R1 + (R1 - R2) * (Dt / Dt1);
        if (VSize(R - Pred) > TELEPORT)
        {
            Teleports++;
            Hist = 0;
        }
        else
        {
            Res = VSize(Normal(R) - Normal(Pred)) * 57.29578;
            Frames++;
            Secs += Dt;
            if (Res < 0.05) Bins[0]++;
            else if (Res < 0.1) Bins[1]++;
            else if (Res < 0.2) Bins[2]++;
            else if (Res < SNAP) Bins[3]++;
            else if (Res < 0.7) Bins[4]++;
            else if (Res < 1.5) Bins[5]++;
            else Bins[6]++;
            if (Res >= SNAP)
            {
                Snaps++;
                SnapSum += Res;
            }
            MaxRes = FMax(MaxRes, Res);
        }
    }
    R2 = R1;
    R1 = R;
    Dt1 = Dt;
    if (Hist < 2)
        Hist++;
}

function string Summary()
{
    return "frames="$Frames$" secs="$int(Secs)$" snaps="$Snaps$" snapsum="$SnapSum$" max="$MaxRes$" tele="$Teleports
        $" bins="$Bins[0]$","$Bins[1]$","$Bins[2]$","$Bins[3]$","$Bins[4]$","$Bins[5]$","$Bins[6];
}
