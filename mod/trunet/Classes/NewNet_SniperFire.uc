//-----------------------------------------------------------
//   First weapon implimentation for the lag compensated firing.
//-----------------------------------------------------------
class NewNet_SniperFire extends UTComp_SniperFire;

var bool bUseReplicatedInfo; // fire from the eye position the client sent (savedVec)
var bool bUseReplicatedRot;  // fire along the aim the client sent (savedRot)
var rotator savedRot;
var vector savedVec;

var float PingDT;
// EXACT-STAMP: server, the clock when NewNet_ServerStartFire measured PingDT, added once in DoTrace
var float StampTakenAt;
var bool bStampPending;
var bool bStampHeld; // the refire timer held this shot back (only bExactStamp=False asks)
var bool bSkipNextEffect;
var bool bUseEnhancedNetCode;
var bool bBelievesHit;
var Actor BelievedHitActor;
var bool bSawCore;        // the client's own trace ended on a shock core
var bool bSawBlock;       // or on another projectile
var vector BelievedHitLocation;
var float averdt;
var bool bFirstGo;

// Shot telemetry: one TRUNET line in the server log per enhanced-netcode LG shot
var bool bBelievesHead;   // client saw a headshot
var float ShotClErr;      // squared distance between client and server eye position (-1 = not checked)
var bool bShotRep;        // the client's eye position and aim were used
var Actor TelFirst;       // what the trace hit at the computed rewind time, before the +-search
var float TelFix;         // rewind offset (s) at which the +-search changed the result, 0 = none
var bool TelHead;         // the server applied headshot damage
var bool TelDone;
var float TelHeadFix;     // rewind offset (s) at which the head search found the headshot, 0 = none
var float TelHeadDist;    // distance of the ray from the server's head estimate (uu), -1 = not checked
var float TelHeadDZ;      // head centre minus beam height at the first tolerance check (uu), > 0 = beam below the head
var float TRUHeadTolerance;   // grounded head tolerance (multiples of HeadRadius)
var float TRUHeadToleranceAir; // airborne/dodge head tolerance (PHYS_Falling)
var float TRUBodyTolerance;   // grounded body near-miss tolerance (uu)
var float TRUBodyToleranceAir; // airborne/dodge body near-miss tolerance (uu)
var float TelMissDist;        // closest distance (uu) of the beam to the claimed target in the search window, -1 = not checked
var bool TelBodyTol;          // the hit was accepted by the body tolerance
var bool bFreshReport;        // this shot has its own report from the client (NewNet_ServerStartFire), not a held/refire shot
var bool TelHeadGate;         // the stock head check said headshot, but the client reported a body hit, so it counts as body
var bool TelZoneCut;          // TruHistory.WalkClaimZone refused a hit the time search or the tolerance found
var array<Pawn> ArcSpared;    // pawns the side arcs of this shot do not damage (any more), see TRUArcDamages

// a server refire without its own client report goes through the stop guard first; a reported
// shot records when it fired, which the guard counts from
event ModeDoFire()
{
    if (Weapon != None && Weapon.Role == ROLE_Authority && NewNet_SniperRifle(Weapon) != None)
    {
        if (bFreshReport)
            NewNet_SniperRifle(Weapon).TRULastFreshShot = Level.TimeSeconds;
        else if (NewNet_SniperRifle(Weapon).TRUStopUnreported())
            return;
    }
    Super.ModeDoFire();
}

function PlayFiring()
{
   super.PlayFiring();

   if(Level.NetMode != NM_Client || !class'TruSettings'.static.UseNewNet())
       return;
   if(!bSkipNextEffect)
       CheckFireEffect();
   else
   {
      bSkipNextEffect=false;
      Weapon.ClientStopFire(0);
   }
}

function DoClientTrace(Vector Start, Rotator Dir)
{
    local Vector X,Y,Z, End, HitLocation, HitNormal, RefNormal;
    local Actor Other, mainArcHitTarget;
    local int ReflectNum, arcsRemaining;
    local bool bDoReflect;
    local class<Actor> tmpHitEmitClass;
    local float tmpTraceRange;
    local vector arcEnd, mainArcHit;
	local vector EffectOffset;

	if ( class'PlayerController'.Default.bSmallWeapons )
		EffectOffset = Weapon.SmallEffectOffset;
	else
		EffectOffset = Weapon.EffectOffset;

    Weapon.GetViewAxes(X, Y, Z);
    if ( Weapon.WeaponCentered() || SniperRifle(Weapon).zoomed )
        arcEnd = (Instigator.Location +
			EffectOffset.Z * Z);
	else if ( Weapon.Hand == 0 )
	{
		if ( class'PlayerController'.Default.bSmallWeapons )
			arcEnd = (Instigator.Location +
				EffectOffset.X * X);
		else
			arcEnd = (Instigator.Location +
				EffectOffset.X * X
				- 0.5 * EffectOffset.Z * Z);
	}
	else
        arcEnd = (Instigator.Location +
			Instigator.CalcDrawOffset(Weapon) +
			EffectOffset.X * X +
			Weapon.Hand * EffectOffset.Y * Y +
			EffectOffset.Z * Z);

    arcsRemaining = NumArcs;

    tmpHitEmitClass = class'NewNet_Client_LightningBolt';
    tmpTraceRange = TraceRange;

    ReflectNum = 0;
    while (true)
    {
        bDoReflect = false;
        X = class'TruHistory'.static.AimVector(Dir); // nearest, not down: see PlayerController.AlignToView
        End = Start + tmpTraceRange * X;
        Other = Weapon.Trace(HitLocation, HitNormal, End, Start, true);

        if ( Other != None && (Other != Instigator || ReflectNum > 0) )
        {
            if (bReflective && Other.IsA('xPawn') && xPawn(Other).CheckReflect(HitLocation, RefNormal, DamageMin*0.25))
            {
                bDoReflect = true;
            }
            else if ( Other != mainArcHitTarget )
            {
                if ( !Other.bWorldGeometry )
                {
                }
                else
					HitLocation = HitLocation + 2.0 * HitNormal;
            }
        }
        else
        {
            HitLocation = End;
            HitNormal = Normal(Start - End);
        }
        if ( Weapon == None )
			return;
        NewNet_SniperRifle(Weapon).SpawnLGEffect(tmpHitEmitClass, arcEnd, HitNormal, HitLocation);

		if ( HitScanBlockingVolume(Other) != None )
			return;

        if( arcsRemaining == NumArcs )
        {
            mainArcHit = HitLocation + (HitNormal * 2.0);
            if ( Other != None && !Other.bWorldGeometry )
                mainArcHitTarget = Other;
        }
        if (bDoReflect && ++ReflectNum < 4)
        {
            Start = HitLocation;
            Dir = Rotator( X - 2.0*RefNormal*(X dot RefNormal) );
        }
        else if ( arcsRemaining > 0 )
        {
            arcsRemaining--;

            // done parent arc, now move trace point to arc trace hit location and try child arcs from there
            Start = mainArcHit;
            Dir = Rotator(VRand());
            tmpHitEmitClass = SecHitEmitterClass;
            tmpTraceRange = SecTraceDist;
            arcEnd = mainArcHit;
        }
        else
        {
            break;
        }
    }
}

function CheckFireEffect()
{
   if(Level.NetMode == NM_Client && Instigator.IsLocallyControlled())
   {
       DoFireEffect();
   }
}

function DoInstantFireEffect()
{
   if(Level.NetMode == NM_Client && Instigator.IsLocallyControlled())
   {
       DoFireEffect();
       bSkipNextEffect=true;
   }
}

function DoFireEffect()
{
    local Vector StartTrace;
    local Rotator R, Aim;

    if(!bUseEnhancedNetCode && Level.NetMode != NM_Client)
    {
        super.DoFireEffect();
        return;
    }

    Instigator.MakeNoise(1.0);

    bShotRep = bUseReplicatedInfo;
    if(bUseReplicatedRot)
    {
        if(bUseReplicatedInfo)
            StartTrace=savedVec;
        else
            StartTrace = Instigator.Location + Instigator.EyePosition();
        R=SavedRot;
        if(Instigator.PointOfView())
        {
            Aim = AdjustAim(StartTrace, AimError);
            R = rotator(vector(Aim) + VRand()*FRand()*Spread);
        }
        bUseReplicatedInfo=false;
        bUseReplicatedRot=false;

	}
    else
    {
        // the to-hit trace always starts right in front of the eye
        StartTrace = Instigator.Location + Instigator.EyePosition();
        Aim = AdjustAim(StartTrace, AimError);
	    R = rotator(vector(Aim) + VRand()*FRand()*Spread);
    }
    if(Level.NetMode == NM_Client)
        DoClientTrace(StartTrace, R);
    else
        DoTrace(StartTrace, R);
}

function DoTrace(Vector Start, Rotator Dir)
{
    local Vector X,Y,Z, End, HitLocation, HitNormal, RefNormal;
    local Actor Other, mainArcHitTarget;
    local int Damage, ReflectNum, arcsRemaining;
    local bool bDoReflect;
    local xEmitter hitEmitter;
    local class<Actor> tmpHitEmitClass;
    local float tmpTraceRange;
    local vector arcEnd, mainArcHit;
    local Pawn HeadShotPawn;
	local vector EffectOffset;
	local vector PawnHitLocation;

	local actor AltOther;
	local vector AltHitlocation,altHitNormal,altpawnhitlocation;
	local float f;
    local bool bPerfectShot;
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
        PingDT += NewNet_SniperRifle(Weapon).M.ShotWait(StampTakenAt, bStampHeld);
        bStampPending = false;
    }

    // Hit Mismatch Sound: the main arc's first segment is compared with the client's own trace
    if(bFirstGo)
    {
        MismatchPC = PlayerController(Instigator.Controller);
        if(MismatchPC != None)
            class'TruHistory'.static.BeginHitCheck(MismatchPC);
    }

    if ( class'PlayerController'.Default.bSmallWeapons )
		EffectOffset = Weapon.SmallEffectOffset;
	else
		EffectOffset = Weapon.EffectOffset;

    Weapon.GetViewAxes(X, Y, Z);
    if (Level.NetMode == NM_DedicatedServer) {
        arcEnd = (
            Instigator.Location +
            Instigator.BaseEyeHeight * vect(0,0,1) +
            EffectOffset.Z * Z +
            EffectOffset.Y * Y +
            EffectOffset.X * X
        );
    } else {
        if ( Weapon.WeaponCentered() || SniperRifle(Weapon).zoomed )
            arcEnd = (Instigator.Location +
                EffectOffset.Z * Z);
        else if ( Weapon.Hand == 0 )
        {
            if ( class'PlayerController'.Default.bSmallWeapons )
                arcEnd = (Instigator.Location +
                    EffectOffset.X * X);
            else
                arcEnd = (Instigator.Location +
                    EffectOffset.X * X
                    - 0.5 * EffectOffset.Z * Z);
        }
        else
            arcEnd = (Instigator.Location +
                Instigator.CalcDrawOffset(Weapon) +
                EffectOffset.X * X +
                Weapon.Hand * EffectOffset.Y * Y +
                EffectOffset.Z * Z);
    }

    arcsRemaining = NumArcs;

    tmpHitEmitClass = class'NewNet_NewLightningBolt';//HitEmitterClass;
    tmpTraceRange = TraceRange;

    ReflectNum = 0;
    TelFirst = None;
    TelFix = 0;
    TelHead = false;
    TelDone = false;
    TelHeadFix = 0;
    TelHeadDist = -1;
    TelHeadDZ = 0;
    TelMissDist = -1;
    TelBodyTol = false;
    TelHeadGate = false;
    TelZoneCut = false;
    ArcSpared.Length = 0;

    TimeTravel(pingDT);

    while (true)
    {
        bDoReflect = false;
        X = class'TruHistory'.static.AimVector(Dir); // nearest, not down: see PlayerController.AlignToView
        End = Start + tmpTraceRange * X;

        if(PingDT <=0.0)
            Other = Weapon.Trace(HitLocation,HitNormal,End,Start,true);
        else
            Other = DoTimeTravelTrace(HitLocation, HitNormal, End, Start);

        if(Other!=None && Other.IsA('PawnCollisionCopy'))
        {
            //Maintain the same ray, but move to the real pawn
            //ToDo: handle crouching differences
            PawnHitLocation = HitLocation + PawnCollisionCopy(Other).CopiedPawn.Location - Other.Location;

            Other=PawnCollisionCopy(Other).CopiedPawn;

        }
        else
        {
            PawnHitLocation = HitLocation;
        }

        if(bFirstGo)
            TelFirst = Other;
        if(bFirstGo && bBelievesHit && !(Other == BelievedHitActor))
        {
            if(ArcsRemaining == NumArcs)
            {
                f = 0.01;
                while(abs(f) < (0.04 + 2.0*AverDT))
                {

                    TimeTravel(PingDT-f);
                    if((PingDT-f) <=0.0)
                          AltOther = Weapon.Trace(AltHitLocation,AltHitNormal,End,Start,true);
                    else
                          AltOther = DoTimeTravelTrace(AltHitLocation, AltHitNormal, End, Start);

                    if(AltOther!=None && AltOther.IsA('PawnCollisionCopy'))
                    {
                         AltPawnHitLocation = AltHitLocation + PawnCollisionCopy(AltOther).CopiedPawn.Location - AltOther.Location;
                         AltOther=PawnCollisionCopy(AltOther).CopiedPawn;
                    }
                    else
                    {
                        AltPawnHitLocation=AltHitLocation;
                    }

                    if(altOther == BelievedHitACtor && TRUClaimOK(AltPawnHitLocation))
                    {
                       Other=altOther;
                       PawnHitLocation=AltPawnHitLocation;
                       HitLocation=AltHitLocation;
                       TelFix=f;
                       f=10.0;
                    }
                    if(f > 0.00)
                        f = -1.0*f;
                    else
                        f = -1.0*f+0.01;
                }
                // no moment in the window puts the target under the beam. The client often
                // drew the target where the server never had it (its own extrapolation of a jump or dodge), so count
                // the hit when the beam passed within TRUBodyTolerance of the target in the window.
                if (Other != BelievedHitActor && TRUNearMiss(Start, End, HitLocation, PawnHitLocation))
                    Other = BelievedHitActor;
            }
        }
        else if(bFirstGo && !bBelievesHit && Other!=None &&(Other.IsA('xpawn') || Other.IsA('Vehicle')))
        {
            if(ArcsRemaining == NumArcs)
            {
                f = 0.01;
                while(abs(f) < (0.04 + 2.0*AverDT))
                {
                    AltOther=None;
                    TimeTravel(PingDT-f);
                    if((PingDT-f) <=0.0)
                          AltOther = Weapon.Trace(AltHitLocation,AltHitNormal,End,Start,true);
                    else
                          AltOther = DoTimeTravelTrace(AltHitLocation, AltHitNormal, End, Start);

                    if(AltOther!=None && AltOther.IsA('PawnCollisionCopy'))
                    {
                         AltPawnHitLocation = AltHitLocation + PawnCollisionCopy(AltOther).CopiedPawn.Location - AltOther.Location;
                         AltOther=PawnCollisionCopy(AltOther).CopiedPawn;
                    }
                    else
                    {
                         AltPAwnHitLocation=AltHitLocation;
                    }

                    if(altOther == None || !(altOther.IsA('xpawn') || altOther.IsA('Vehicle')))
                    {
                       // the shooter saw a miss, so the arcs must not hit this player either: the search
                       // stops where the bolt just passes them, and that is where arcs hit most often
                       ArcSpared[0] = Pawn(Other);
                       Other=altOther;
                       PawnHitLocation=AltPawnHitLocation;
                       HitLocation=AltHitLocation;
                       TelFix=f;
                       f=10.0;
                    }
                    if(f > 0.00)
                        f = -1.0*f;
                    else
                        f = -1.0*f+0.01;
                }
            }
        }
        bFirstGo=false;

        if ( Other != None && (Other != Instigator || ReflectNum > 0) )
        {
            if (bReflective && Other.IsA('xPawn') && xPawn(Other).CheckReflect(PawnHitLocation, RefNormal, DamageMin*0.25))
            {
                bDoReflect = true;
            }
            else if ( Other != mainArcHitTarget && (arcsRemaining == NumArcs || TRUArcDamages(Pawn(Other))) )
            {
                if ( !Other.bWorldGeometry )
                {
                    Damage = (DamageMin + Rand(DamageMax - DamageMin)) * DamageAtten;

                    if (Vehicle(Other) != None)
                        HeadShotPawn = Vehicle(Other).CheckForHeadShot(PawnHitLocation, X, 1.0);

                    if (HeadShotPawn != None)
                        HeadShotPawn.TakeDamage(Damage * HeadShotDamageMult, Instigator, PawnHitLocation, Momentum*X, DamageTypeHeadShot);
					else if ( (Pawn(Other) != None) && (arcsRemaining == NumArcs)
						&& TRUIsHeadShot(Pawn(Other), PawnHitLocation, X, Start, End) )
                        {
                            TelHead = true;
                            bPerfectShot = Pawn(Other).IsHeadShot(PawnHitLocation, X, PerfectShotScale);
                            Other.TakeDamage(Damage * HeadShotDamageMult, Instigator, PawnHitLocation, Momentum*X, DamageTypeHeadShot);

                            //if they died and it was perfect shot,receive award
                            if(Pawn(Other).Health <= 0 && bPerfectShot && PlayerController(Instigator.Controller) != None)
                                class'TruHistory'.static.Award(Instigator.Controller, 'Bullseye', 1.0, 2.0);
                        }
                    else
                    {
						if ( arcsRemaining < NumArcs )
							Damage *= SecDamageMult;
                        Other.TakeDamage(Damage, Instigator, PawnHitLocation, Momentum*X, DamageType);
					}
                }
                else
					HitLocation = HitLocation + 2.0 * HitNormal;
            }
        }
        else
        {
            HitLocation = End;
            HitNormal = Normal(Start - End);
        }

        // Hit Mismatch Sound: a shield reflect is left out, the client's trace doesn't test it
        if(MismatchPC != None)
        {
            if(!bDoReflect)
                class'TruHistory'.static.CheckHit(MismatchPC, bBelievesHit, BelievedHitActor, Other);
            MismatchPC = None;
        }

        if ( Weapon == None )
        {
            TRUEndShot();
			return;
        }
        hitEmitter = xEmitter(Weapon.Spawn(tmpHitEmitClass,,, arcEnd, Rotator(HitNormal)));
        if ( hitEmitter != None )
			hitEmitter.mSpawnVecA = HitLocation;
        if ( !TelDone && arcsRemaining == NumArcs )
        {
            TelDone = true;
            TelLog(Other, Start, HitLocation);
        }
		if ( HitScanBlockingVolume(Other) != None )
		{
        	UnTimeTravel();
            TRUEndShot();
            return;
        }

        if( arcsRemaining == NumArcs )
        {
            mainArcHit = HitLocation + (HitNormal * 2.0);
            if ( Other != None && !Other.bWorldGeometry )
                mainArcHitTarget = Other;
        }

        if (bDoReflect && ++ReflectNum < 4)
        {
            Start = HitLocation;
            Dir = Rotator( X - 2.0*RefNormal*(X dot RefNormal) );
        }
        else if ( arcsRemaining > 0 )
        {
            arcsRemaining--;

            // done parent arc, now move trace point to arc trace hit location and try child arcs from there
            Start = mainArcHit;
            Dir = Rotator(VRand());
            tmpHitEmitClass = class'NewNet_ChildLightningBolt';//SecHitEmitterClass;
            tmpTraceRange = SecTraceDist;
            arcEnd = mainArcHit;
        }
        else
        {
            break;
        }
    }
    UnTimeTravel();
    TRUEndShot();
}

// Whether a side arc damages what it hit. One shot's arcs damage each player once: a bolt that ends beside a player
// has all its arcs start there, and three of them would do 105, more than the bolt itself. Stock lets them add up.
function bool TRUArcDamages(Pawn P)
{
    local int i;

    if (P == None)
        return true;
    for (i = 0; i < ArcSpared.Length; i++)
        if (ArcSpared[i] == P)
            return false;
    ArcSpared[ArcSpared.Length] = P;
    return true;
}

// the client's claim belongs to this one shot. A refire the server makes on its own
// (held or stuck fire) has no report, so it must not be judged, or logged, with the previous shot's claim.
// Called on every exit of an enhanced-netcode DoTrace, and when the weapon drops a report (ClearClientAim).
function TRUEndShot()
{
    bBelievesHit = false;
    bBelievesHead = false;
    BelievedHitActor = None;
    bSawCore = false;
    bSawBlock = false;
    bFreshReport = false;
}

// A fresh body report on this pawn can veto a server headshot. Only a client
// headshot can request extra tolerance. The time search shifts the estimated
// head with the collision copy because the history contains no bone transforms.
function bool TRUIsHeadShot(Pawn P, vector Loc, vector Ray, vector Start, vector End)
{
    local PawnCollisionCopy PCC, Copy;
    local coords C;
    local vector HeadLoc, HeadAt, Diff;
    local float F, D, MaxD, Along, Vertical, MaxZ, MaxDrop;
    local bool bFound;

    if (P.IsHeadShot(Loc, Ray, 1.0))
    {
        // the shooter's client reported this very shot as a body hit on this pawn. The server's
        // head estimate uses the pawn's current animation pose, which at high ping (a jump or dodge) can put the head
        // where the client never drew it. A client can only lower its own damage with this, so the claim is trusted.
        if (bFreshReport && bBelievesHit && !bBelievesHead && P == BelievedHitActor)
        {
            TelHeadGate = true;
            return false;
        }
        return true;
    }
    if (!bBelievesHead)
        return false;
    // IsHeadShot just put the pawn into the server's pose estimate (cached for this tick)
    if (P.Physics == PHYS_Falling)
        MaxD = P.HeadRadius * P.HeadScale * TRUHeadToleranceAir;
    else
        MaxD = P.HeadRadius * P.HeadScale * TRUHeadTolerance;
    MaxZ = MaxD;
    MaxDrop = MaxD;
    if (P.Physics == PHYS_Walking && NewNet_SniperRifle(Weapon).M != None)
    {
        if (NewNet_SniperRifle(Weapon).M.bLimitGroundHeadHeight)
            MaxZ = P.HeadRadius * P.HeadScale;
        if (NewNet_SniperRifle(Weapon).M.GroundHeadDrop > 0)
            MaxDrop = P.HeadRadius * P.HeadScale * NewNet_SniperRifle(Weapon).M.GroundHeadDrop;
    }
    // Vertical > 0: the beam passes below the head centre
    TelHeadDist = TRUHeadDist(P, Loc, Ray, Vertical);
    TelHeadDZ = Vertical;
    if (TelHeadDist < MaxD && Abs(Vertical) < MaxZ && Vertical < MaxDrop)
        return true;
    if (PingDT <= 0.0 || NewNet_SniperRifle(Weapon).M == None)
        return false;

    for (PCC = NewNet_SniperRifle(Weapon).M.PCC; PCC != None; PCC = PCC.Next)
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
        D = VSize(Diff);
        if (D < TelHeadDist)
            TelHeadDist = D;
        if (D < MaxD && Abs(Diff.Z) < MaxZ && Diff.Z < MaxDrop)
        {
            bFound = true;
            TelHeadFix = F;
        }
        if (F > 0.0)
            F = -F;
        else
            F = -F + 0.01;
    }
    // back to the rewind the rest of this shot uses
    TimeTravel(PingDT - TelFix);
    return bFound;
}

// distance of the shot line from the centre of the head in the pawn's current skeleton (Pawn.IsHeadShot math);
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

// closest distance of the beam Start-End to the claimed target's rewound cylinder over the search window
function bool TRUNearMiss(vector Start, vector End, out vector HitLoc, out vector PawnHitLoc)
{
    local PawnCollisionCopy PCC, Copy;
    local float F, D, BestD, BestF, Limit, Tol;
    local vector P, BestP, BestCopyLoc;

    if (Pawn(BelievedHitActor) == None || NewNet_SniperRifle(Weapon).M == None)
        return false;
    for (PCC = NewNet_SniperRifle(Weapon).M.PCC; PCC != None; PCC = PCC.Next)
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
        // PendingLocation: where the rewind puts the copy; the copy itself only moves when a trace hits it
        D = TRUCylinderDist(Copy.PendingLocation, Copy.CollisionRadius, Copy.CollisionHeight, Start, End, P);
        if (D < BestD)
        {
            BestD = D;
            BestF = F;
            BestP = P;
            BestCopyLoc = Copy.PendingLocation;
        }
    }
    TelMissDist = BestD;
    TimeTravel(PingDT - TelFix);   // back to the rewind the rest of this shot uses
    if (Pawn(BelievedHitActor).Physics == PHYS_Falling)
        Tol = TRUBodyToleranceAir;
    else
        Tol = TRUBodyTolerance;
    if (BestD > Tol || !Weapon.FastTrace(BestP, Start))
        return false;
    if (!TRUClaimOK(BestP + BelievedHitActor.Location - BestCopyLoc))
        return false;
    TelBodyTol = true;
    TelFix = BestF;
    HitLoc = BestP;
    PawnHitLoc = BestP + BelievedHitActor.Location - BestCopyLoc;
    return true;
}

// TruHistory.WalkClaimZone for a hit the search or the tolerance found on the claimed target
function bool TRUClaimOK(vector PawnHitLoc)
{
    if (NewNet_SniperRifle(Weapon).M == None || NewNet_SniperRifle(Weapon).M.ClaimHitAllowed(BelievedHitActor, PawnHitLoc))
        return true;
    TelZoneCut = true;
    return false;
}

// distance from a beam to a vertical cylinder (0 = it goes through); P = the beam point nearest to the axis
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

function string TelClass(Actor A)
{
    if (A == None)
        return "N";
    if (bBelievesHit && A == BelievedHitActor)
        return "B";
    if (A.IsA('xPawn') || A.IsA('Vehicle'))
        return "P";
    return "W";
}

// one line per shot. res = HIT (client and server agree on the hit), FIX (agreed after the
// +-rewind search), UNREG (client saw a hit, server did not), GHOST (server hit a pawn the client missed),
// REV (server hit removed because the client missed), CORE (no hit, a shock core stopped the shot on the client's
// screen: next to a player that looks like a lost hit), BLOCK (the same with another projectile), MISS (both missed)
function TelLog(Actor Other, vector Start, vector HitLocation)
{
    local PlayerReplicationInfo PRI;
    local Pawn V;
    local string Res, DiagStr;
    local int VID, VV, VPh, Err;
    local NewNet_PRI Stats;

    if (Instigator == None || Instigator.PlayerReplicationInfo == None)
        return;
    PRI = Instigator.PlayerReplicationInfo;

    if (bBelievesHit)
    {
        if (Other == BelievedHitActor)
        {
            if (TelBodyTol)
                Res = "TOL";
            else if (TelFix != 0)
                Res = "FIX";
            else
                Res = "HIT";
        }
        else
            Res = "UNREG";
    }
    else if (Other != None && (Other.IsA('xPawn') || Other.IsA('Vehicle')))
        Res = "GHOST";
    else if (TelFix != 0)
        Res = "REV";
    else if (bSawCore)
        Res = "CORE";
    else if (bSawBlock)
        Res = "BLOCK";
    else
        Res = "MISS";

    Stats = class'NewNet_PRI'.static.Find(PRI);
    if (Stats != None && (Res != "UNREG" || BelievedHitActor != None)) // None: a body, see NewNet_PRI.RecordBeam
        Stats.Record(0, Res, bBelievesHead && !TelHead && Res != "UNREG", Instigator, Pawn(BelievedHitActor));

    if (bBelievesHit)
        V = Pawn(BelievedHitActor);
    if (V == None)
        V = Pawn(Other);
    VID = -1;
    VV = -1;
    VPh = -1;
    if (V != None)
    {
        VV = VSize(V.Velocity);
        VPh = V.Physics;
        if (V.PlayerReplicationInfo != None)
            VID = V.PlayerReplicationInfo.PlayerID;
    }
    // Log shots without their own client report (held or stuck refires)
    if (!bFreshReport && NewNet_SniperRifle(Weapon) != None)
        DiagStr = NewNet_SniperRifle(Weapon).TRUDiagShot();
    Err = -1;
    if (ShotClErr >= 0)
        Err = Sqrt(ShotClErr);

    Log("TRUNET shot t="$Level.TimeSeconds$" pid="$PRI.PlayerID$" ping="$(4 * PRI.Ping)$" pdt="$int(1000 * PingDT)$" adt="$int(1000 * AverDT)
        $" rep="$int(bShotRep)$" err="$Err$" bel="$int(bBelievesHit)$" belh="$int(bBelievesHead)
        $" first="$TelClass(TelFirst)$" fix="$int(1000 * TelFix)$" res="$Res$" head="$int(TelHead)$" hfix="$int(1000 * TelHeadFix)$" hd="$int(TelHeadDist)$" hdz="$int(TelHeadDZ)$" md="$int(TelMissDist)$" vid="$VID
        $" dist="$int(VSize(HitLocation - Start))$" sv="$int(VSize(Instigator.Velocity))$" sph="$int(Instigator.Physics)
        $" vv="$VV$" vph="$VPh$" new="$int(bFreshReport)$" hgate="$int(TelHeadGate)$" zc="$int(TelZoneCut)$DiagStr$" name="$PRI.PlayerName);
}

// Lag-compensated trace, see TruHistory.TimeTravelTrace
function Actor DoTimeTravelTrace(Out vector Hitlocation, out vector HitNormal, vector End, vector Start)
{
    return NewNet_SniperRifle(Weapon).M.TimeTravelTrace(Weapon, Instigator, HitLocation, HitNormal, End, Start);
}

function TimeTravel(float delta)
{
    if(NewNet_SniperRifle(Weapon).M == none)
        foreach Weapon.DynamicActors(class'TruHistory',NewNet_SniperRifle(Weapon).M)
            break;

    NewNet_SniperRifle(Weapon).M.TimeTravelCopies(Delta, Instigator);
}

function UnTimeTravel()
{
    NewNet_SniperRifle(Weapon).M.UnTimeTravelCopies();
}

DefaultProperties
{
    TRUHeadTolerance=1.45
    TRUHeadToleranceAir=1.90
    TRUBodyTolerance=2.0
    TRUBodyToleranceAir=4.0
}
