//-----------------------------------------------------------
// TRUNetBench: how smoothly a pawn moves on this client. Every frame the position is compared with
// where the last two frames say it should be (constant velocity): a real move changes velocity by at
// most a few uu per frame, a network correction moves the pawn by tens of uu in one frame. Residuals
// of 10 uu and more are counted as snaps, per maneuver of the moving player; more than 300 uu is a
// teleport by the bench (the server put the player back on its spot) and is not counted.
//-----------------------------------------------------------
class NBSmooth extends Object;

const NMAN = 8;     // maneuvers, see NBMoveInteraction
const SNAP = 10.0;
const TELEPORT = 300.0;

var vector L1, L2;
var float Dt1;
var int Hist;
var int Frames, Snaps, Teleports;
var float Secs, SnapSum, MaxRes;
var int Bins[7];            // residual uu: <1, 1-2, 2-5, 5-10, 10-20, 20-50, 50+
var int ManFrames[8], ManSnaps[8];
var float ManSnapSum[8];

function Reset()
{
    Hist = 0;
}

function Update(vector L, float Dt, int Man)
{
    local vector Pred;
    local float Res;

    if (Dt <= 0)
        return;
    Man = Clamp(Man, 0, NMAN - 1);
    if (Hist >= 2 && Dt1 > 0)
    {
        Pred = L1 + (L1 - L2) * (Dt / Dt1);
        Res = VSize(L - Pred);
        if (Res > TELEPORT)
        {
            Teleports++;
            Hist = 0;
        }
        else
        {
            Frames++;
            Secs += Dt;
            ManFrames[Man]++;
            if (Res < 1) Bins[0]++;
            else if (Res < 2) Bins[1]++;
            else if (Res < 5) Bins[2]++;
            else if (Res < 10) Bins[3]++;
            else if (Res < 20) Bins[4]++;
            else if (Res < 50) Bins[5]++;
            else Bins[6]++;
            if (Res >= SNAP)
            {
                Snaps++;
                SnapSum += Res;
                ManSnaps[Man]++;
                ManSnapSum[Man] += Res;
            }
            MaxRes = FMax(MaxRes, Res);
        }
    }
    L2 = L1;
    L1 = L;
    Dt1 = Dt;
    if (Hist < 2)
        Hist++;
}

function string Summary()
{
    local string S;
    local int i;

    S = "frames="$Frames$" secs="$int(Secs)$" snaps="$Snaps$" snapsum="$int(SnapSum)$" max="$int(MaxRes)$" tele="$Teleports
        $" bins="$Bins[0]$","$Bins[1]$","$Bins[2]$","$Bins[3]$","$Bins[4]$","$Bins[5]$","$Bins[6]$" man=";
    for (i = 0; i < NMAN; i++)
    {
        if (i > 0)
            S = S $ ",";
        S = S $ ManSnaps[i] $ "/" $ ManFrames[i] $ "/" $ int(ManSnapSum[i]);
    }
    return S;
}
