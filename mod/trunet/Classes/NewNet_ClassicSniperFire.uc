class NewNet_ClassicSniperFire extends UTComp_ClassicSniperFire;

var float PingDT;
// EXACT-STAMP: server, the clock when NewNet_ServerStartFire measured PingDT, added once in DoTrace
var float StampTakenAt;
var bool bStampPending;
var bool bStampHeld; // the refire timer held this shot back (only bExactStamp=False asks)
var bool bUseEnhancedNetCode;

// What the client sent with the shot, see NewNet_ClassicSniperRifle.NewNet_ServerStartFire
var bool bUseReplicatedInfo; // fire from the eye position the client sent (savedVec)
var bool bUseReplicatedRot;  // fire along the aim the client sent (savedRot)
var rotator savedRot;
var vector savedVec;
var bool bBelievesHit;       // the client's own trace along that aim hit a player or vehicle
var bool bBelievesHead;      // the client's own trace hit the head
var Actor BelievedHitActor;
var bool bFirstGo;           // the next trace is the one the client's belief is about
var float AverDT;
var float TelFix;
var float TRUHeadTolerance;
var float TRUHeadToleranceAir;
var float TRUBodyTolerance;
var float TRUBodyToleranceAir;

// Every shot ends the client's fire, so holding the button starts a new one per shot,
// each sending its own aim and stamp. Otherwise held fire would be aimed by the server.
function PlayFiring()
{
    super.PlayFiring();

    if(Level.NetMode == NM_Client && Instigator != None && Instigator.IsLocallyControlled()
        && Level.GetLocalPlayerController() != None
        && class'TruSettings'.static.UseNewNet())
        Weapon.ClientStopFire(ThisModeNum);
}

function DoFireEffect()
{
    local Vector StartTrace;
    local Rotator R, Aim;

    if(!bUseEnhancedNetCode)
    {
        super.DoFireEffect();
        return;
    }

    Instigator.MakeNoise(1.0);

    if(bUseReplicatedRot)
    {
        if(bUseReplicatedInfo)
            StartTrace = savedVec;
        else
            StartTrace = Instigator.Location + Instigator.EyePosition();
        R = SavedRot;
        if(Instigator.PointOfView())
        {
            Aim = AdjustAim(StartTrace, AimError);
            R = rotator(vector(Aim) + VRand()*FRand()*Spread);
        }
    }
    else
    {
        // the to-hit trace always starts right in front of the eye
        StartTrace = Instigator.Location + Instigator.EyePosition();
        Aim = AdjustAim(StartTrace, AimError);
        R = rotator(vector(Aim) + VRand()*FRand()*Spread);
        // the client's belief was about its own ray, not this one
        bFirstGo = false;
    }
    bUseReplicatedInfo = false;
    bUseReplicatedRot = false;

    DoTrace(StartTrace, R);
}

// Lag-compensated trace at PingDT-Delta, with the hit mapped from a collision copy
// onto the real pawn
function Actor RewoundTrace(float Delta, out vector HitLocation, out vector HitNormal, out vector PawnHitLocation, vector End, vector Start)
{
    local Actor Other;

    TimeTravel(PingDT - Delta);
    if(PingDT - Delta <= 0.0)
        Other = Weapon.Trace(HitLocation, HitNormal, End, Start, true);
    else
        Other = DoTimeTravelTrace(HitLocation, HitNormal, End, Start);

    if(Other != None && Other.IsA('PawnCollisionCopy'))
    {
        PawnHitLocation = HitLocation + PawnCollisionCopy(Other).CopiedPawn.Location - Other.Location;
        Other = PawnCollisionCopy(Other).CopiedPawn;
    }
    else
        PawnHitLocation = HitLocation;
    return Other;
}

function DoTrace(Vector Start, Rotator Dir)
{
    local Vector X,Y,Z, End, HitLocation, HitNormal, ArcEnd;
    local Actor Other, AltOther;
    local SniperWallHitEffect S;
    local Pawn HeadShotPawn;
    local vector PawnHitLocation, AltHitLocation, AltHitNormal, AltPawnHitLocation;
    local float f;
    local PlayerController MismatchPC;

    if(!bUseEnhancedNetCode)
    {
        super.DoTrace(Start,Dir);
        return;
    }

    // EXACT-STAMP: the shot fires a tick or more after the RPC measured PingDT; adding the
    // server time since makes the rewind land on S + DT, what the client saw
    if(bStampPending)
    {
        PingDT += NewNet_ClassicSniperRifle(Weapon).M.ShotWait(StampTakenAt, bStampHeld);
        bStampPending = false;
    }

    // Hit Mismatch Sound: the shot is compared with the client's own trace
    if(bFirstGo)
    {
        MismatchPC = PlayerController(Instigator.Controller);
        if(MismatchPC != None)
            class'TruHistory'.static.BeginHitCheck(MismatchPC);
    }

    Weapon.GetViewAxes(X, Y, Z);
    if ( Weapon.WeaponCentered() )
        ArcEnd = (Instigator.Location +
			Weapon.EffectOffset.X * X +
			1.5 * Weapon.EffectOffset.Z * Z);
	else
        ArcEnd = (Instigator.Location +
			Instigator.CalcDrawOffset(Weapon) +
			Weapon.EffectOffset.X * X +
			Weapon.Hand * Weapon.EffectOffset.Y * Y +
			Weapon.EffectOffset.Z * Z);

    X = class'TruHistory'.static.AimVector(Dir); // nearest, not down: see PlayerController.AlignToView
    End = Start + TraceRange * X;

    TelFix = 0.0;
    Other = RewoundTrace(0.0, HitLocation, HitNormal, PawnHitLocation, End, Start);

    // When the server disagrees with what the client's own trace found, look a little
    // either side of the rewind time for the client's answer (same window as the
    // lightning gun and shock rifle)
    if(bFirstGo)
    {
        if(bBelievesHit && Other != BelievedHitActor)
        {
            f = 0.01;
            while(abs(f) < (0.04 + 2.0*AverDT))
            {
                AltOther = RewoundTrace(f, AltHitLocation, AltHitNormal, AltPawnHitLocation, End, Start);
                if(AltOther == BelievedHitActor && TRUClaimOK(AltPawnHitLocation))
                {
                    Other = AltOther;
                    HitLocation = AltHitLocation;
                    HitNormal = AltHitNormal;
                    PawnHitLocation = AltPawnHitLocation;
                    TelFix = f;
                    break;
                }
                if(f > 0.00)
                    f = -1.0*f;
                else
                    f = -1.0*f+0.01;
            }
            if(Other != BelievedHitActor && TRUNearMiss(Start, End, HitLocation, PawnHitLocation))
                Other = BelievedHitActor;
        }
        else if(!bBelievesHit && Other != None && (Other.IsA('xPawn') || Other.IsA('Vehicle')))
        {
            f = 0.01;
            while(abs(f) < (0.04 + 2.0*AverDT))
            {
                AltOther = RewoundTrace(f, AltHitLocation, AltHitNormal, AltPawnHitLocation, End, Start);
                if(AltOther == None || !(AltOther.IsA('xPawn') || AltOther.IsA('Vehicle')))
                {
                    Other = AltOther;
                    HitLocation = AltHitLocation;
                    HitNormal = AltHitNormal;
                    PawnHitLocation = AltPawnHitLocation;
                    TelFix = f;
                    break;
                }
                if(f > 0.00)
                    f = -1.0*f;
                else
                    f = -1.0*f+0.01;
            }
        }
    }
    bFirstGo = false;

    if ( (Level.NetMode != NM_Standalone) || (PlayerController(Instigator.Controller) == None) )
		Weapon.Spawn(class'TracerProjectile',Instigator.Controller,,Start,Dir);
    if ( Other != None && (Other != Instigator) )
    {
        if ( !Other.bWorldGeometry )
        {
            if (Vehicle(Other) != None)
                HeadShotPawn = Vehicle(Other).CheckForHeadShot(PawnHitLocation, X, 1.0);

            if (HeadShotPawn != None)
                HeadShotPawn.TakeDamage(DamageMax * HeadShotDamageMult, Instigator, PawnHitLocation, Momentum*X, DamageTypeHeadShot);
            // PawnHitLocation, not HitLocation: the head test is against the real pawn,
            // and HitLocation is on the rewound copy, which can be a body-width away
			else if ( (Pawn(Other) != None) && TRUIsHeadShot(Pawn(Other), PawnHitLocation, X, Start, End))
                Other.TakeDamage(DamageMax * HeadShotDamageMult, Instigator, PawnHitLocation, Momentum*X, DamageTypeHeadShot);
            else
                Other.TakeDamage(DamageMax, Instigator, PawnHitLocation, Momentum*X, DamageType);
        }
        else
				HitLocation = HitLocation + 2.0 * HitNormal;
    }
    else
    {
        HitLocation = End;
        HitNormal = Normal(Start - End);
    }

    UnTimeTravel();

    if(MismatchPC != None)
        class'TruHistory'.static.CheckHit(MismatchPC, bBelievesHit, BelievedHitActor, Other);

    if ( (HitNormal != Vect(0,0,0)) && (HitScanBlockingVolume(Other) == None) )
    {
		S = Weapon.Spawn(class'SniperWallHitEffect',,, HitLocation, rotator(-1 * HitNormal));
		if ( S != None )
			S.FireStart = Start;
	}
}

function bool TRUIsHeadShot(Pawn P, vector Loc, vector Ray, vector Start, vector End)
{
    local PawnCollisionCopy PCC, Copy;
    local coords C;
    local vector HeadLoc, HeadAt, Diff;
    local float F, MaxD, Along, Vertical, MaxDrop;
    local bool bFound;

    if (P.IsHeadShot(Loc, Ray, 1.0))
        return true;
    if (!bBelievesHead)
        return false;
    if (P.Physics == PHYS_Falling)
        MaxD = P.HeadRadius * P.HeadScale * TRUHeadToleranceAir;
    else
        MaxD = P.HeadRadius * P.HeadScale * TRUHeadTolerance;
    MaxDrop = MaxD;
    if (P.Physics == PHYS_Walking && NewNet_ClassicSniperRifle(Weapon).M != None
        && NewNet_ClassicSniperRifle(Weapon).M.GroundHeadDrop > 0)
        MaxDrop = P.HeadRadius * P.HeadScale * NewNet_ClassicSniperRifle(Weapon).M.GroundHeadDrop;
    // Vertical > 0: the beam passes below the head centre
    if (TRUHeadDist(P, Loc, Ray, Vertical) < MaxD && Vertical < MaxDrop)
        return true;
    if (PingDT <= 0.0 || NewNet_ClassicSniperRifle(Weapon).M == None)
        return false;

    for (PCC = NewNet_ClassicSniperRifle(Weapon).M.PCC; PCC != None; PCC = PCC.Next)
        if (PCC.CopiedPawn == P)
        {
            Copy = PCC;
            break;
        }
    if (Copy == None)
        return false;

    C = P.GetBoneCoords(P.HeadBone);
    HeadLoc = C.Origin + P.HeadHeight * P.HeadScale * C.XAxis;

    F = 0.01;
    while (Abs(F) < (0.04 + 2.0 * AverDT) && !bFound)
    {
        TimeTravel(PingDT - TelFix - F);
        HeadAt = HeadLoc + Copy.PendingLocation - P.Location;
        Diff = HeadAt - Start;
        Along = Diff dot Ray;
        if (Along > 0)
            Diff -= Along * Ray;
        if (VSize(Diff) < MaxD && Diff.Z < MaxDrop)
            bFound = true;
        if (F > 0.0)
            F = -F;
        else
            F = -F + 0.01;
    }
    TimeTravel(PingDT - TelFix);
    return bFound;
}

// Vertical = head centre minus the nearest beam point, in Z
function float TRUHeadDist(Pawn P, vector Loc, vector Ray, out float Vertical)
{
    local coords C;
    local vector HeadLoc, Ray2, Diff;
    local float Along, DotMM;

    C = P.GetBoneCoords(P.HeadBone);
    HeadLoc = C.Origin + P.HeadHeight * P.HeadScale * C.XAxis;
    Ray2 = Ray * (2.0 * P.CollisionHeight + 2.0 * P.CollisionRadius);
    Diff = HeadLoc - Loc;
    Along = Ray2 dot Diff;
    if (Along > 0)
    {
        DotMM = Ray2 dot Ray2;
        if (Along < DotMM)
            Diff = Diff - (Along / DotMM) * Ray2;
        else
            Diff -= Ray2;
    }
    Vertical = Diff.Z;
    return VSize(Diff);
}

function bool TRUNearMiss(vector Start, vector End, out vector HitLoc, out vector PawnHitLoc)
{
    local PawnCollisionCopy PCC, Copy;
    local float F, D, BestD, BestF, Limit, Tol;
    local vector P, BestP, BestCopyLoc;

    if (Pawn(BelievedHitActor) == None || NewNet_ClassicSniperRifle(Weapon).M == None)
        return false;
    for (PCC = NewNet_ClassicSniperRifle(Weapon).M.PCC; PCC != None; PCC = PCC.Next)
        if (PCC.CopiedPawn == BelievedHitActor)
        {
            Copy = PCC;
            break;
        }
    if (Copy == None)
        return false;
    BestD = 100000.0;
    Limit = 0.04 + 2.0 * AverDT;
    for (F = -Limit; F <= Limit + 0.0001; F += 0.01)
    {
        TimeTravel(PingDT - F);
        D = TRUCylinderDist(Copy.PendingLocation, Copy.CollisionRadius, Copy.CollisionHeight, Start, End, P);
        if (D < BestD)
        {
            BestD = D;
            BestF = F;
            BestP = P;
            BestCopyLoc = Copy.PendingLocation;
        }
    }
    TimeTravel(PingDT - TelFix);
    if (Pawn(BelievedHitActor).Physics == PHYS_Falling)
        Tol = TRUBodyToleranceAir;
    else
        Tol = TRUBodyTolerance;
    if (BestD > Tol || !Weapon.FastTrace(BestP, Start) || !TRUClaimOK(BestP + BelievedHitActor.Location - BestCopyLoc))
        return false;
    TelFix = BestF;
    HitLoc = BestP;
    PawnHitLoc = BestP + BelievedHitActor.Location - BestCopyLoc;
    return true;
}

// TruHistory.WalkClaimZone for a hit the search or the tolerance found on the claimed target
function bool TRUClaimOK(vector PawnHitLoc)
{
    return NewNet_ClassicSniperRifle(Weapon).M == None
        || NewNet_ClassicSniperRifle(Weapon).M.ClaimHitAllowed(BelievedHitActor, PawnHitLoc);
}

function float TRUCylinderDist(vector C, float R, float H, vector Start, vector End, out vector P)
{
    local vector D, W, Off;
    local float T, DH, DZ;

    D = End - Start;
    W = (C - Start) * vect(1,1,0);
    T = (W dot (D * vect(1,1,0))) / FMax((D * vect(1,1,0)) dot (D * vect(1,1,0)), 0.0001);
    T = FClamp(T, 0.0, 1.0);
    P = Start + T * D;
    Off = (P - C) * vect(1,1,0);
    DH = FMax(VSize(Off) - R, 0.0);
    DZ = FMax(Abs(P.Z - C.Z) - H, 0.0);
    return Sqrt(DH * DH + DZ * DZ);
}

// Lag-compensated trace, see TruHistory.TimeTravelTrace
function Actor DoTimeTravelTrace(Out vector Hitlocation, out vector HitNormal, vector End, vector Start)
{
    return NewNet_ClassicSniperRifle(Weapon).M.TimeTravelTrace(Weapon, Instigator, HitLocation, HitNormal, End, Start);
}

function TimeTravel(float delta)
{
    if(NewNet_ClassicSniperRifle(Weapon).M == none)
        foreach Weapon.DynamicActors(class'TruHistory',NewNet_ClassicSniperRifle(Weapon).M)
            break;

    NewNet_ClassicSniperRifle(Weapon).M.TimeTravelCopies(Delta, Instigator);
}

function UnTimeTravel()
{
    NewNet_ClassicSniperRifle(Weapon).M.UnTimeTravelCopies();
}

DefaultProperties
{
    TRUHeadTolerance=1.45
    TRUHeadToleranceAir=1.90
    TRUBodyTolerance=2.0
    TRUBodyToleranceAir=4.0
}
