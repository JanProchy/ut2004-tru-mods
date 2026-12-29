// Fires the server side of the Lightning Gun (NewNet_SniperFire.DoTrace) at a body that runs past, thousands of times,
// and counts how much damage one shot does to one player. Run by test/lg-arcs.sh, needs no client.
//
// The bolt is aimed at the floor beside the body where the server rewinds it to, so "just hit" and "just missed" are
// set to a fraction of a unit. What the client claims is set as NewNet_SniperRifle.NewNet_ServerStartFire would.
class LGArcProbe extends Mutator;

const PING = 0.08;           // rewind of every shot, s
const SPEED = 440.0;         // the running body, uu/s
const RUN_HALF = 200.0;      // it runs from -200 to +200 uu, then starts again
const RANGE = 400.0;         // shooter to body
const SHOTS_PER_TICK = 10;
const SHOTS = 4000;          // per case
const CASES = 7;

var TruHistory History;
var LGArcVictim Target, Bystander;
var xPawn Shooter;
var NewNet_SniperFire Fire;
var vector Mid, X, Y;        // middle of the run on the floor, direction of the shots, direction of the run
var float FloorZ, Run, Settle;
var int CaseNo, Shot, Searched, Sum[4], Odd, BySum[4], ByOdd;
var bool bReady, bDone;

event PostBeginPlay()
{
    Super.PostBeginPlay();
    SetTimer(3, false);
}

function Timer()
{
    local LGArcShooter C;
    local NewNet_SniperRifle W;

    if (!FindPlace())
    {
        Log("LGARC error: no flat place on this map");
        bDone = true;
        return;
    }
    foreach DynamicActors(class'TruHistory', History)
        break;
    if (History == None)
        History = Spawn(class'TruHistory');
    Shooter = Spawn(class'xPawn',,, Mid - RANGE * X + vect(0,0,46), rotator(X));
    Target = Spawn(class'LGArcVictim',,, Mid + vect(0,0,46), rotator(Y));
    Bystander = Spawn(class'LGArcVictim',,, Mid + 300 * X + vect(0,0,46), rotator(Y));
    C = Spawn(class'LGArcShooter');
    if (Shooter == None || Target == None || Bystander == None || C == None)
    {
        Log("LGARC error: spawn failed" @ Shooter @ Target @ Bystander @ C);
        bDone = true;
        return;
    }
    C.Possess(Shooter);
    Shooter.SetPhysics(PHYS_None);
    Target.SetPhysics(PHYS_None);
    Bystander.SetPhysics(PHYS_None);
    W = Spawn(class'NewNet_SniperRifle', Shooter);
    W.GiveTo(Shooter);
    Shooter.Weapon = W;
    Fire = NewNet_SniperFire(W.GetFireMode(0));
    History.SpawnCollisionCopy(Target);
    History.SpawnCollisionCopy(Bystander);
    Log("LGARC start core" @ History.VersionText() @ "arcs" @ Fire.NumArcs @ "damage" @ Fire.DamageMin @ Fire.DamageMax
        @ "arc damage x" $ Fire.SecDamageMult @ "arc range" @ Fire.SecTraceDist);
    StartCase();
    bReady = true;
}

// Flat floor with free air above it: the whole run, and the line to the shooter
function bool FindPlace()
{
    local NavigationPoint N;
    local int i;
    local rotator R;

    for (N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
        for (i = 0; i < 4; i++)
        {
            R.Yaw = i * 16384;
            X = vector(R);
            Y = X cross vect(0,0,1);
            if (Flat(N.Location))
                return true;
        }
    return false;
}

function bool Flat(vector P)
{
    local vector HL, HN, Q;
    local int i, j;

    if (Trace(HL, HN, P - vect(0,0,300), P, false) == None || HN.Z < 0.999)
        return false;
    Mid = HL;
    FloorZ = HL.Z;
    for (i = -4; i <= 4; i++)
        for (j = -4; j <= 4; j++)
        {
            Q = Mid + i * 110 * X + j * 65 * Y;
            if (!FastTrace(Q + vect(0,0,90), Mid + vect(0,0,90)))
                return false;
            if (Trace(HL, HN, Q - vect(0,0,20), Q + vect(0,0,90), false) == None || Abs(HL.Z - FloorZ) > 0.1 || HN.Z < 0.999)
                return false;
        }
    return true;
}

function string CaseName()
{
    switch (CaseNo)
    {
        case 0: return "reversed";            // server hit, client miss: the time search takes the hit back
        case 1: return "reversed-bystander";  // the same with another player right behind
        case 2: return "near-miss";           // server and client agree on a miss, 0-4 uu beside the body
        case 3: return "claim-refused";       // client hit, server miss outside of every tolerance
        case 4: return "direct";              // agreed body hit
        case 5: return "direct-bystander";    // the same with another player beside
        case 6: return "stock-near-miss";     // enhanced netcode off: the stock trace, as case 2
    }
}

function bool Runs()
{
    return CaseNo < 2;
}

function StartCase()
{
    local int i;

    Shot = 0; Searched = 0; Odd = 0; ByOdd = 0;
    for (i = 0; i < 4; i++)
    {
        Sum[i] = 0;
        BySum[i] = 0;
    }
    Run = -RUN_HALF;
    Settle = 0.5;
    Place();
}

function Place()
{
    local vector P;

    P = Mid + vect(0,0,46);
    if (Runs())
        P += Run * Y;
    Target.SetLocation(P);
    if (CaseNo == 1)
        Bystander.SetLocation(P + 55 * X);
    else if (CaseNo == 5)
        Bystander.SetLocation(P - 20 * X + 55 * Y);
    else
        Bystander.SetLocation(Mid + 300 * X + vect(0,0,46));
}

function Tick(float DeltaTime)
{
    local int i;

    if (!bReady || bDone)
        return;
    // the history has to hold nothing but this run (or stand) before the first shot of it
    Settle -= DeltaTime;
    if (Runs())
    {
        Run += SPEED * DeltaTime;
        if (Run > RUN_HALF)
        {
            Run = -RUN_HALF;
            Settle = 0.3;
        }
        Place();
    }
    if (Settle > 0)
        return;
    for (i = 0; i < SHOTS_PER_TICK && Shot < SHOTS; i++)
        Shoot();
    if (Shot < SHOTS)
        return;
    Report();
    if (++CaseNo < CASES)
        StartCase();
    else
    {
        bDone = true;
        Log("LGARC end");
    }
}

function vector Rewound(Pawn P)
{
    local PawnCollisionCopy C;

    History.TimeTravelCopies(PING, Shooter);
    for (C = History.PCC; C != None; C = C.Next)
        if (C.CopiedPawn == P)
            break;
    return C.PendingLocation;
}

function Shoot()
{
    local vector Eye, C, Aim, Dir;
    local float Side, Beside, Miss, Far, Along, Behind;

    Shot++;
    Eye = Shooter.Location + Shooter.EyePosition();
    C = Rewound(Target);
    if (FRand() < 0.5)
        Side = -1;
    else
        Side = 1;
    // Beside: how far the bolt passes beside the body's surface, below 0 = through it
    switch (CaseNo)
    {
        case 0:
        case 1: Beside = -0.2 - 3.8 * FRand(); break; // 10 ms of running are 4.4 uu
        case 2:
        case 6: Beside = 0.2 + 3.8 * FRand(); break;
        case 3: Beside = 2.3 + 1.7 * FRand(); break;  // Fire.TRUBodyTolerance is 2
    }
    if (CaseNo == 4 || CaseNo == 5)
        Aim = C;
    else
    {
        // seen from above, the line that passes the middle of the body at Miss uu; it meets the floor there or a
        // little further on. A shot that has to hit first must not slip under the feet, 2 uu above the floor.
        Behind = 15 * FRand();
        if (Runs())
            Behind += 11;
        Miss = Target.CollisionRadius + Beside;
        Far = VSize((C - Eye) * vect(1,1,0));
        Along = Sqrt(Far * Far - Miss * Miss);
        Dir = Normal((C - Eye) * vect(1,1,0));
        Dir = (Along * Dir + Side * Miss * (Dir cross vect(0,0,1))) / Far;
        Aim = Eye + (Along + Behind) * Dir;
        Aim.Z = FloorZ;
    }

    Fire.bUseEnhancedNetCode = CaseNo != 6;
    Fire.bFirstGo = true;
    Fire.bFreshReport = true;
    Fire.bStampPending = false;
    Fire.PingDT = PING;
    Fire.AverDT = History.AverDT;
    Fire.ShotClErr = 0;
    Fire.bBelievesHit = CaseNo >= 3 && CaseNo <= 5;
    Fire.bBelievesHead = false;
    if (Fire.bBelievesHit)
        Fire.BelievedHitActor = Target;
    else
        Fire.BelievedHitActor = None;
    Fire.TelFix = 0;
    Target.Taken = 0;
    Bystander.Taken = 0;
    Fire.DoTrace(Eye, rotator(Aim - Eye));

    if (Fire.TelFix != 0)
        Searched++;
    if (Target.Taken % 35 != 0 || Target.Taken > 105)
        Odd++;
    else
        Sum[Target.Taken / 35]++;
    if (Bystander.Taken % 35 != 0 || Bystander.Taken > 105)
        ByOdd++;
    else
        BySum[Bystander.Taken / 35]++;
}

function Report()
{
    Log("LGARC case" @ CaseName() @ "tick" @ int(1000 * History.AverDT) @ "ms shots" @ Shot @ "searched" @ Searched @ "target 0/35/70/105/other" @ Sum[0] @ Sum[1]
        @ Sum[2] @ Sum[3] @ Odd @ "bystander 0/35/70/105/other" @ BySum[0] @ BySum[1] @ BySum[2] @ BySum[3] @ ByOdd);
}
