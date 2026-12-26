class NewNet_SniperRifle extends UTComp_SniperRifle
    HideDropDown
	CacheExempt;

var private TruHistory StatsListener;

struct ReplicatedRotator
{
    var int Yaw;
    var int Pitch;
};

struct ReplicatedVector
{
    var float X;
    var float Y;
    var float Z;
};

var TimeStamp_Pawn T;
var TruHistory M;
var float lastDT;

// A NewNet shot the server's refire timer is holding back, see ServerStartFire
var bool bNewNetDelayed;
var byte DelayedMode;
// Retry the stop after release in case the server missed the first request.
var int TRUStopResends;       // client: resends left
var float TRUStopResendAt;    // client: when the next resend is due
var float TRULastReport;      // server: Level.TimeSeconds of the last client shot report
// Server diagnostics for the start and stop sequence.
var float TRUDiagStopT;       // last original stop from the client (the engine's ServerStopFire, not a resend)
var int TRUDiagStops;         // original stops since the last client shot report
var string TRUDiagStopState;  // fire mode state when the last original stop arrived
var float TRUDiagResendT;     // last resent stop (TRUServerStopFire)
var int TRUDiagResends;       // resent stops since the last client shot report
var string TRUDiagResendState1; // fire mode state when the first resent stop since the report arrived
var string TRUDiagResendState; // fire mode state when the last resent stop arrived
var bool bTRUInResend;        // inside TRUServerStopFire
var bool bTRUWaitLogged;      // the waiting engine-delayed start was logged
// Wait for ClientWeaponSet before starting primary fire. In WS_None the engine
// can miss the stop event. Check button release on the client and the age of
// the last reported shot on the server.
var float TRUFireUpSince;     // client: when primary fire was first seen running with the fire button up (0 = not)
var bool bTRUNewNetFire;      // server: the running primary fire was started by a NewNet report, not a classic ServerStartFire
var float TRULastFreshShot;   // server: Level.TimeSeconds of the last shot fired from a client report (may wait after the report)

replication
{
    reliable if(Role < Role_Authority)
        NewNet_ServerStartFire, TRUServerStopFire;
    unreliable if(bDemoRecording)
        SpawnLGEffect;
}

function DisableNet()
{
    NewNet_SniperFire(FireMode[0]).bUseEnhancedNetCode = false;
    NewNet_SniperFire(FireMode[0]).PingDT = 0.00;
    ClearClientAim();
}

// Forgets the aim and position a client sent for a shot that hasn't fired
function ClearClientAim()
{
    bNewNetDelayed = false;
    NewNet_SniperFire(FireMode[0]).bStampPending = false; // EXACT-STAMP
    NewNet_SniperFire(FireMode[0]).bUseReplicatedInfo = false;
    NewNet_SniperFire(FireMode[0]).bUseReplicatedRot = false;
    NewNet_SniperFire(FireMode[0]).TRUEndShot();
}

// A weapon that changes hands must not fire its new owner's first shot from what
// the last owner's client sent
simulated function BringUp(optional Weapon PrevWeapon)
{
    if(Role == ROLE_Authority)
    {
        if (FireMode[0].bIsFiring || FireMode[0].bServerDelayStartFire || FireMode[0].bServerDelayStopFire)
            TRUDiag("bringup", " prev="$TRUClassName(PrevWeapon));
        bTRUWaitLogged = false;
        ClearClientAim();
    }
    // BringUp clears the fire flags without telling the server. A client that was firing (for
    // example while the engine repairs a WS_None weapon) sends the stop, so the server's loop does not run on.
    else if (FireMode[0] != None && FireMode[0].bIsFiring)
        TRUServerStopFire(0);
    Super.BringUp(PrevWeapon);
}

// The engine starts a held-back shot through here (AWeapon::TickAuthoritative) once
// the refire timer allows. A NewNet shot keeps what its client sent, and DoTrace adds the
// time it waited to its rewind (EXACT-STAMP). This override only serves the stop guard and its log.
function ServerStartFire(byte Mode)
{
    local bool bNN;

    bNN = bNewNetDelayed;
    Super.ServerStartFire(Mode);
    // Log an engine-delayed start that does not go through on its first try, logged once
    if (Mode == 0 && FireMode[0].bServerDelayStartFire)
    {
        if (!bTRUWaitLogged)
            TRUDiag("sstart-wait", " nn="$int(bNN));
        bTRUWaitLogged = true;
    }
    else if (Mode == 0)
        bTRUWaitLogged = false;
    // a classic start (the client has NewNet off) has no reports, so the stop guard leaves it alone
    if (Mode == 0 && !bNN)
        bTRUNewNetFire = false;

    if(bNewNetDelayed && Mode == DelayedMode && !FireMode[Mode].bServerDelayStartFire)
    {
        bNewNetDelayed = false; // DoTrace adds the wait to the rewind (EXACT-STAMP)
    }
}

simulated function SpawnLGEffect(class<Actor> tmpHitEmitClass, vector ArcEnd, vector HitNormal, vector HitLocation)
{
    local xEmitter HitEmitter;
    hitEmitter = xEmitter(Spawn(tmpHitEmitClass,,, arcEnd, Rotator(HitNormal)));
    if ( hitEmitter != None )
	  	hitEmitter.mSpawnVecA = HitLocation;
    if(Level.NetMode!=NM_Client)
        Warn("Server should never spawn the client lightningbolt");
}

simulated function ClientStartFire(int mode)
{
    if(Level.NetMode!=NM_Client)
    {
        Super.ClientStartFire(mode);
        return;
    }

    if (mode == 1)
    {
        FireMode[mode].bIsFiring = true;
        if( Instigator.Controller.IsA( 'PlayerController' ) )
            PlayerController(Instigator.Controller).ToggleZoom();
    }
    else
    {
        // no primary fire before ClientWeaponSet has set the weapon up (see TRUFireUpSince)
        if (mode == 0 && (ClientState == WS_None || Instigator == None))
            return;
        if(class'TruSettings'.static.UseNewNet())
            NewNet_ClientStartFire(mode);
        else
            super(Weapon).ClientStartFire(mode);
    }
}

simulated function NewNet_ClientStartFire(int mode)
{
    local ReplicatedRotator R;
    local ReplicatedVector V;
    local vector Start;
    local byte stamp;
    local bool b;
    local actor A;
    local vector HN,HL;
    local PlayerController bsp;
    local bool bH;

    if ( Pawn(Owner).Controller.IsInState('GameEnded') || Pawn(Owner).Controller.IsInState('RoundEnded') )
        return;
    if (Role < ROLE_Authority)
    {
        if (ReadyToFire(mode) && StartFire(Mode) )
        {
            // Aligned to the angle the camera is drawn at (see PlayerController.AlignToView)
            R.Pitch = class'TruHistory'.static.AlignAngle(Pawn(Owner).Controller.Rotation.Pitch);
            R.Yaw = class'TruHistory'.static.AlignAngle(Pawn(Owner).Controller.Rotation.Yaw);
            STart=Pawn(Owner).Location + Pawn(Owner).EyePosition();

            V.X = Start.X;
            V.Y = Start.Y;
            V.Z = Start.Z;

            if(T==None)
                foreach DynamicActors(class'TimeStamp_Pawn', T)
                     break;
            Stamp = T.TimeStamp;

            NewNet_SniperFire(FireMode[mode]).DoInstantFireEffect();
            // In 3p the shot follows the crosshair aim (Adjust3pAim), not the raw view
            // rotation; tracing the latter misses the enemy the beam hit (offset by cam-Y), so
            // b stays false and the server reverse-fixes a legitimate hit online.
            // Only as far as the shot reaches (TraceRange), so an enemy past it isn't a believed hit
            bsp = PlayerController(Pawn(Owner).Controller);
            if(bsp != None && bsp.bBehindView)
                A = Trace(HN,HL,Start+Vector(class'TruHistory'.static.Adjust3pAim(bsp, Start))*NewNet_SniperFire(FireMode[mode]).TraceRange,Start,true);
            else
                A = Trace(HN,HL,Start+Vector(class'TruHistory'.static.AlignToView(Pawn(Owner).Controller.Rotation))*NewNet_SniperFire(FireMode[mode]).TraceRange,Start,true);
            if(A!=None && (A.IsA('xPawn') || A.IsA('Vehicle')))
            {
                b=true;
            }
            // also tell the server whether this client saw a headshot (HN is the hit location here). Without a hit
            // the same flag says that a projectile stopped the shot: a shock core may exist on this client only.
            // Flak shells, bio goop on a surface, translocator beacons and Redeemer missiles stop it too (bProjTarget).
            if(b)
                bH=TRUClientHeadShot(Pawn(A), HN, Normal(HN - Start));
            else
            {
                bH=Projectile(A) != None;
                // The server cannot find most of those by reference (bNetTemporary): name the shooter instead,
                // whom a shot never hits, to say that it was not a core.
                if(bH && ShockProjectile(A) == None)
                    A=Instigator;
            }

            NewNet_ServerStartFire(Mode, stamp, T.dt, R, V,b,A,bH);
        }
    }
    else
    {
        StartFire(Mode);
    }
}

// Pawn.IsHeadShot is not simulated, so it never runs on a client for other players' pawns. Same math here,
// using the bones of the animation the client is showing.
simulated function bool TRUClientHeadShot(Pawn P, vector Loc, vector Ray)
{
    local coords C;
    local vector HeadLoc, Ray2, Diff;
    local float Along, DotMM;

    if (P == None || P.HeadBone == '')
        return false;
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
    return VSize(Diff) < P.HeadRadius * P.HeadScale;
}

simulated function bool AltReadyToFire(int Mode)
{
    local int alt;
    local float f;

    //There is a very slight descynchronization error on the server
    // with weapons due to differing deltatimes which accrues to a pretty big
    // error if people just hold down the button...
    // This will never cause the weapon to actually fire slower
    f = 0.015;

    if(!ReadyToFire(Mode))
        return false;

    if ( Mode == 0 )
        alt = 1;
    else
        alt = 0;

    if ( ((FireMode[alt] != FireMode[Mode]) && FireMode[alt].bModeExclusive && FireMode[alt].bIsFiring)
		|| !FireMode[Mode].AllowFire()
		|| (FireMode[Mode].NextFireTime > Level.TimeSeconds + FireMode[Mode].PreFireTime - f) )
    {
        return false;
    }

	return true;
}

function NewNet_ServerStartFire(byte Mode, byte ClientTimeStamp, float DT, ReplicatedRotator R, ReplicatedVector V, bool bBelievesHit, optional actor A, optional bool bBelievesHead)
{
	if ( (Instigator != None) && (Instigator.Weapon != self) )
	{
		if (Mode == 0)
			TRUDiag("mismatch", " me="$TRUClassName(self));
		if ( Instigator.Weapon == None )
			Instigator.ServerChangedWeapon(None,self);
		else
			Instigator.Weapon.SynchronizeWeapon(self);
		return;
	}

	if(M==None)
        foreach DynamicActors(class'TruHistory', M)
	        break;

    // EXACT-STAMP: lag as of now; DoTrace adds the server time until the shot fires
    NewNet_SniperFire(FireMode[Mode]).PingDT = M.ClientTimeStamp - M.GetStamp(ClientTimeStamp)-DT;
    NewNet_SniperFire(FireMode[Mode]).StampTakenAt = M.ClientTimeStamp;
    NewNet_SniperFire(FireMode[Mode]).bStampPending = true;
    NewNet_SniperFire(FireMode[Mode]).bStampHeld = false;
    NewNet_SniperFire(FireMode[Mode]).AverDT = M.AverDT;
    if(bBelievesHit)
    {
        newNet_sniperFire(FireMode[Mode]).bBelievesHit=true;
        newNet_SniperFire(FireMode[Mode]).BelievedHitActor=A;
    }
    else
    {
        newNet_sniperFire(FireMode[Mode]).bBelievesHit=false;
    }
    NewNet_SniperFire(FireMode[Mode]).bBelievesHead = bBelievesHit && bBelievesHead;
    NewNet_SniperFire(FireMode[Mode]).bSawCore = !bBelievesHit && bBelievesHead && A != Instigator; // see NewNet_ClientStartFire
    NewNet_SniperFire(FireMode[Mode]).bSawBlock = !bBelievesHit && bBelievesHead && A == Instigator;
    NewNet_SniperFire(FireMode[Mode]).ShotClErr = -1;
    NewNet_SniperFire(FireMode[Mode]).bUseEnhancedNetCode = true;
    NewNet_SniperFire(FireMode[Mode]).bFirstGo = true;
    NewNet_SniperFire(FireMode[Mode]).bFreshReport = true;
    TRULastReport = Level.TimeSeconds;
    if (Mode == 0)
    {
        bTRUNewNetFire = true;
        TRUDiagStops = 0;
        TRUDiagStopState = "";
        TRUDiagResends = 0;
        TRUDiagResendState1 = "";
        TRUDiagResendState = "";
    }

    // Saved before the refire test, so a shot the server holds back keeps them too.
    // The aim is always the client's; its eye position only when it is believable.
    bNewNetDelayed = false;
    NewNet_SniperFire(FireMode[Mode]).SavedVec.X = V.X;
    NewNet_SniperFire(FireMode[Mode]).SavedVec.Y = V.Y;
    NewNet_SniperFire(FireMode[Mode]).SavedVec.Z = V.Z;
    NewNet_SniperFire(FireMode[Mode]).SavedRot.Yaw = R.Yaw;
    NewNet_SniperFire(FireMode[Mode]).SavedRot.Pitch = R.Pitch;
    NewNet_SniperFire(FireMode[Mode]).bUseReplicatedInfo=M.IsReasonableFireStart(Pawn(Owner), NewNet_SniperFire(FireMode[Mode]).SavedVec, NewNet_SniperFire(FireMode[Mode]).PingDT);
    NewNet_SniperFire(FireMode[Mode]).bUseReplicatedRot=true;
    NewNet_SniperFire(FireMode[Mode]).ShotClErr = ShotEyeErr(NewNet_SniperFire(FireMode[Mode]).SavedVec);

    if ( (FireMode[Mode].NextFireTime <= Level.TimeSeconds + FireMode[Mode].PreFireTime)
		&& StartFire(Mode) )
    {
        FireMode[Mode].ServerStartFireTime = Level.TimeSeconds;
        FireMode[Mode].bServerDelayStartFire = false;

    }
    else if ( FireMode[Mode].AllowFire() )
    {
        // A held-back shot keeps what its client sent; the engine restarts it
        // (AWeapon::TickAuthoritative) and DoTrace adds the wait to its rewind (EXACT-STAMP)
        FireMode[Mode].bServerDelayStartFire = true;
        NewNet_SniperFire(FireMode[Mode]).bStampHeld = true;
        if (Mode == 0)
            bTRUWaitLogged = false;
        bNewNetDelayed = true;
        DelayedMode = Mode;
	}
	else
	{
		if (Mode == 0)
			TRUDiag("reject");
		ClearClientAim();
		ClientForceAmmoUpdate(Mode, AmmoAmount(Mode));
	}
}

// Shot telemetry: squared distance between the eye position the client sent and the server's
function float ShotEyeErr(vector V)
{
    local vector D;

    if(Pawn(Owner) == None)
        return -1;
    D = V - (Pawn(Owner).Location + Pawn(Owner).EyePosition());
    return D dot D;
}

simulated function Weapontick(float deltatime)
{
   lastDT = deltatime;

   // resend the stop while this client is not firing (see TRUStopResends)
   if (Role < ROLE_Authority && TRUStopResends > 0 && Level.TimeSeconds >= TRUStopResendAt)
   {
       if (FireMode[0].bIsFiring)
           TRUStopResends = 0;
       else
       {
           TRUStopResends--;
           TRUStopResendAt = Level.TimeSeconds + 0.7;
           TRUServerStopFire(0);
       }
   }

   // primary fire still running here with the fire button up for 0.25 s is one the engine did not stop
   if (Role < ROLE_Authority && Instigator != None && PlayerController(Instigator.Controller) != None)
   {
       if (FireMode[0].bIsFiring && PlayerController(Instigator.Controller).bFire == 0)
       {
           if (TRUFireUpSince == 0)
               TRUFireUpSince = Level.TimeSeconds;
           else if (Level.TimeSeconds - TRUFireUpSince > 0.25)
           {
               TRUFireUpSince = 0;
               Log("TRUNET client stopfix cs="$ClientState);
               ClientStopFire(0);
           }
       }
       else
           TRUFireUpSince = 0;
   }
}

// Called on the server for a refire that has no client report of its own (NewNet_SniperFire.ModeDoFire).
// A client holding fire reports every shot, so a NewNet fire loop without a report for 1.5 refire intervals is one
// the client no longer runs: stop it and skip the shot. Counted from the later of the last report and the last
// reported shot, since an engine-delayed start fires a report after it arrived. Bots, listen hosts and classic
// starts are left alone.
function bool TRUStopUnreported()
{
    local float Since;

    if (!bTRUNewNetFire || Instigator == None || PlayerController(Instigator.Controller) == None || Instigator.IsLocallyControlled())
        return false;
    Since = FMax(TRULastReport, TRULastFreshShot);
    if (Level.TimeSeconds - Since < 1.5 * FireMode[0].FireRate)
        return false;
    if (Instigator.PlayerReplicationInfo != None)
        Log("TRUNET stopguard pid="$Instigator.PlayerReplicationInfo.PlayerID$" held="$int(1000 * (Level.TimeSeconds - Since))
            $" lstop="$TRUAgo(TRUDiagStopT)$" nr="$TRUDiagResends$" name="$Instigator.PlayerReplicationInfo.PlayerName);
    bTRUNewNetFire = false;
    StopFire(0);
    ClearClientAim();
    return true;
}

simulated event ClientStopFire(int Mode)
{
    Super.ClientStopFire(Mode);
    if (Role < ROLE_Authority && Mode == 0)
    {
        TRUStopResends = 2;
        TRUStopResendAt = Level.TimeSeconds + 0.3;
    }
}

// Log the client's original stops (not the resends), with the fire state they found
function ServerStopFire(byte Mode)
{
    if (Mode == 0 && !bTRUInResend)
    {
        TRUDiagStopT = Level.TimeSeconds;
        TRUDiagStops++;
        TRUDiagStopState = TRUFireState();
    }
    Super.ServerStopFire(Mode);
}

function string TRUClassName(Object O)
{
    if (O == None)
        return "None";
    return string(O.Class.Name);
}

// Primary fire state: firing / engine-delayed start / engine-delayed stop / ms to the next allowed shot (signed) /
// ms since the last start. On a shot line it is sampled before the refire timer advances, so the fourth value is
// then about zero or negative.
function string TRUFireState()
{
    local WeaponFire F;

    F = FireMode[0];
    return int(F.bIsFiring)$"/"$int(F.bServerDelayStartFire)$"/"$int(F.bServerDelayStopFire)
        $"/"$int(1000 * (F.NextFireTime - Level.TimeSeconds))$"/"$int(1000 * (Level.TimeSeconds - F.ServerStartFireTime));
}

// Appended to the shot line of every shot without its own client report (NewNet_SniperFire.TelLog): ms since the
// last report, the last original stop and the last resent stop (-1 = none); since the report: original stops (ns)
// with the state the last one found (sst), resends (nr) with the state the first and the last one found (rs1, rs2);
// and the state now. nr=0 means no resend arrived since the report (never sent, cancelled, or still on its way).
function string TRUDiagShot()
{
    local string PW;

    PW = "-";
    if (Instigator != None)
        PW = TRUClassName(Instigator.PendingWeapon);
    return " lrep="$TRUAgo(TRULastReport)$" lstop="$TRUAgo(TRUDiagStopT)$" ns="$TRUDiagStops$" sst="$TRUDiagStopState
        $" lres="$TRUAgo(TRUDiagResendT)$" nr="$TRUDiagResends$" rs1="$TRUDiagResendState1$" rs2="$TRUDiagResendState
        $" st="$TRUFireState()$" cs="$ClientState$" pw="$PW;
}

function int TRUAgo(float T)
{
    if (T <= 0)
        return -1;
    return int(1000 * (Level.TimeSeconds - T));
}

// one line for a rare server-side event of the primary fire (weapon switch race, rejected start, delayed start that
// keeps waiting, bring-up while firing), with the fire state before it
function TRUDiag(string Ev, optional string Extra)
{
    if (Instigator == None || Instigator.PlayerReplicationInfo == None)
        return;
    Log("TRUNET firediag ev="$Ev$" t="$Level.TimeSeconds$" pid="$Instigator.PlayerReplicationInfo.PlayerID
        $" st="$TRUFireState()$" cs="$ClientState$" w="$TRUClassName(Instigator.Weapon)$" pw="$TRUClassName(Instigator.PendingWeapon)
        $Extra$" name="$Instigator.PlayerReplicationInfo.PlayerName);
}

// The client's resent stop. Sent only while the client is not primary-firing (WeaponTick cancels the resends the
// moment it is, so a zoom or a rejected click leaves them running), and before any later start (reliable, in order),
// so a fire loop still running here is a stuck one.
function TRUServerStopFire(byte Mode)
{
    local bool bStuck;

    if (Mode != 0)
        return;
    TRUDiagResendT = Level.TimeSeconds;
    TRUDiagResends++;
    TRUDiagResendState = TRUFireState();
    if (TRUDiagResends == 1)
        TRUDiagResendState1 = TRUDiagResendState;
    bStuck = FireMode[0].bIsFiring && !FireMode[0].bServerDelayStartFire && FireMode[0].ServerStartFireTime != Level.TimeSeconds;
    bTRUInResend = true;
    ServerStopFire(0);
    bTRUInResend = false;
    if (bStuck && Instigator != None && Instigator.PlayerReplicationInfo != None)
        Log("TRUNET stopfix pid="$Instigator.PlayerReplicationInfo.PlayerID$" held="$int(1000 * (Level.TimeSeconds - TRULastReport))
            $" name="$Instigator.PlayerReplicationInfo.PlayerName);
}

//// client & server ////
simulated function bool StartFire(int Mode)
{
    local int alt;

    if (!ReadyToFire(Mode))
        return false;

    if (Mode == 0)
        alt = 1;
    else
        alt = 0;

    FireMode[Mode].bIsFiring = true;

    FireMode[Mode].NextFireTime = Level.TimeSeconds-LastDT*0.5 + FireMode[Mode].PreFireTime;

    if (FireMode[alt].bModeExclusive)
    {
        // prevents rapidly alternating fire modes
        FireMode[Mode].NextFireTime = FMax(FireMode[Mode].NextFireTime, FireMode[alt].NextFireTime);
    }
    FireMode[Mode].NextFireTime = class'TruHistory'.static.ShotDue(FireMode[Mode].NextFireTime, Level.TimeSeconds, LastDT);

    if (Instigator.IsLocallyControlled())
    {
        if (FireMode[Mode].PreFireTime > 0.0 || FireMode[Mode].bFireOnRelease)
        {
            FireMode[Mode].PlayPreFire();
        }
        FireMode[Mode].FireCount = 0;
    }

    return true;
}

simulated function bool ConsumeAmmo(int Mode, float Load, optional bool bAmountNeededIsMax)
{
    if (!Super.ConsumeAmmo(Mode, Load, bAmountNeededIsMax))
        return false;
    if (Role == ROLE_Authority && Load > 0 && !bAmountNeededIsMax)
    {
        if (StatsListener == None)
            StatsListener = class'TruHistory'.static.For(Self);
        if (StatsListener != None)
            StatsListener.OnWeaponFired(Self, Mode, int(Load));
    }
    return true;
}

defaultproperties
{
    FireModeClass(0) = class'NewNet_SniperFire'
    PickupClass=Class'NewNet_SniperRiflePickup'
}
