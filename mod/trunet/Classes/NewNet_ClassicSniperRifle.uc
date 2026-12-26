class NewNet_ClassicSniperRifle extends UTComp_ClassicSniperRifle
    HideDropDown
	CacheExempt;

var private TruHistory StatsListener;

var TimeStamp_Pawn T;
var float LastDT;
var TruHistory M;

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

replication
{
    reliable if( Role<ROLE_Authority )
        NewNet_ServerStartFire;
}

function DisableNet()
{
    NewNet_ClassicSniperFire(FireMode[0]).bUseEnhancedNetCode = false;
    NewNet_ClassicSniperFire(FireMode[0]).PingDT = 0.00;
    ClearClientAim();
}

// Forgets the aim and position a client sent for a shot that hasn't fired
function ClearClientAim()
{
    NewNet_ClassicSniperFire(FireMode[0]).bStampPending = false; // EXACT-STAMP
    NewNet_ClassicSniperFire(FireMode[0]).bUseReplicatedInfo = false;
    NewNet_ClassicSniperFire(FireMode[0]).bUseReplicatedRot = false;
    NewNet_ClassicSniperFire(FireMode[0]).bFirstGo = false;
}

// A weapon that changes hands must not fire its new owner's first shot from what
// the last owner's client sent
simulated function BringUp(optional Weapon PrevWeapon)
{
    if(Role == ROLE_Authority)
        ClearClientAim();
    Super.BringUp(PrevWeapon);
}

simulated event WeaponTick(float dt)
{
    Super.WeaponTick(dt);
    LastDT = dt;
}

simulated function bool StartFire(int Mode)
{
    if (!Super.StartFire(Mode))
        return false;
    FireMode[Mode].NextFireTime = class'TruHistory'.static.ShotDue(FireMode[Mode].NextFireTime, Level.TimeSeconds, LastDT);
    return true;
}

simulated function ClientStartFire(int mode)
{
    if (mode == 1)
    {
        FireMode[mode].bIsFiring = true;
        if( Instigator.Controller.IsA( 'PlayerController' ) )
            PlayerController(Instigator.Controller).ToggleZoom();
    }
    else
    {
        SuperClientStartFire(mode);
    }
}

simulated event SuperClientStartFire(int Mode)
{
    if(Level.NetMode!=NM_Client || !class'TruSettings'.static.UseNewNet())
        super(Weapon).ClientStartFire(mode);
    else
        NewNet_ClientStartFire(mode);
}

simulated event NewNet_ClientStartFire(int Mode)
{
    local ReplicatedRotator R;
    local ReplicatedVector V;
    local vector Start, HN, HL, AimDir;
    local bool b, bHead;
    local Actor A;
    local PlayerController bsp;

    if ( Pawn(Owner).Controller.IsInState('GameEnded') || Pawn(Owner).Controller.IsInState('RoundEnded') )
        return;
    if (Role < ROLE_Authority)
    {
        if (StartFire(Mode))
        {
            // Aligned to the angle the camera is drawn at (see PlayerController.AlignToView)
            R.Pitch = class'TruHistory'.static.AlignAngle(Pawn(Owner).Controller.Rotation.Pitch);
            R.Yaw = class'TruHistory'.static.AlignAngle(Pawn(Owner).Controller.Rotation.Yaw);
            Start = Pawn(Owner).Location + Pawn(Owner).EyePosition();
            V.X = Start.X;
            V.Y = Start.Y;
            V.Z = Start.Z;

            if(T==None)
                foreach DynamicActors(class'TimeStamp_pawn', T)
                     break;

            // What this client's own shot hits, so the server can check its answer. In
            // 3p the shot follows the crosshair aim (Adjust3pAim), not the view rotation.
            // Only as far as the shot reaches (TraceRange), so an enemy past it isn't a believed hit
            bsp = PlayerController(Pawn(Owner).Controller);
            if(bsp != None && bsp.bBehindView)
                AimDir = Vector(class'TruHistory'.static.Adjust3pAim(bsp, Start));
            else
                AimDir = Vector(class'TruHistory'.static.AlignToView(Pawn(Owner).Controller.Rotation));
            A = Trace(HL,HN,Start+AimDir*NewNet_ClassicSniperFire(FireMode[Mode]).TraceRange,Start,true);
            b = A != None && (A.IsA('xPawn') || A.IsA('Vehicle'));
            if(b && TRUClientHeadShot(Pawn(A), HL, Normal(HL - Start)))
                bHead = true;

            NewNet_ServerStartFire(Mode, T.TimeStamp, T.dt, R, V, b, A, bHead);
        }
    }
    else
    {
        StartFire(Mode);
    }
}

// Pawn.IsHeadShot is not simulated, so it never runs on a client for other players' pawns.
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

function NewNet_ServerStartFire(byte Mode, byte ClientTimeStamp, float dt, ReplicatedRotator R, ReplicatedVector V, bool bBelievesHit, optional Actor A, optional bool bBelievesHead)
{
    local NewNet_ClassicSniperFire F;

    F = NewNet_ClassicSniperFire(FireMode[Mode]);
    if(F == None)
    {
        ServerStartFire(Mode);
        return;
    }

    if ( (Instigator != None) && (Instigator.Weapon != self) )
	{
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
    F.PingDT = M.ClientTimeStamp - M.GetStamp(ClientTimeStamp)-DT;
    F.StampTakenAt = M.ClientTimeStamp;
    F.bStampPending = true;
    F.bStampHeld = false;
    F.bUseEnhancedNetCode = true;
    F.AverDT = M.AverDT;
    F.bBelievesHit = bBelievesHit;
    F.bBelievesHead = bBelievesHead;
    F.BelievedHitActor = A;
    F.bFirstGo = true;

    // Saved before the refire test, so a shot the server holds back keeps them too.
    // The aim is always the client's; its eye position only when it is believable.
    F.SavedVec.X = V.X;
    F.SavedVec.Y = V.Y;
    F.SavedVec.Z = V.Z;
    F.SavedRot.Yaw = R.Yaw;
    F.SavedRot.Pitch = R.Pitch;
    F.SavedRot.Roll = 0;
    F.bUseReplicatedInfo = M.IsReasonableFireStart(Pawn(Owner), F.SavedVec, F.PingDT);
    F.bUseReplicatedRot = true;

    if ( (F.NextFireTime <= Level.TimeSeconds + F.PreFireTime) && StartFire(Mode) )
    {
        F.ServerStartFireTime = Level.TimeSeconds;
        F.bServerDelayStartFire = false;
    }
    else if ( F.AllowFire() )
    {
        // A held-back shot keeps what its client sent; the engine restarts it
        // (AWeapon::TickAuthoritative) and DoTrace adds the wait to its rewind (EXACT-STAMP)
        F.bServerDelayStartFire = true;
        F.bStampHeld = true;
    }
    else
    {
        ClearClientAim();
        ClientForceAmmoUpdate(Mode, AmmoAmount(Mode));
    }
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

DefaultProperties
{
     PickupClass=Class'NewNet_ClassicSniperRiflePickup'
     FireModeClass(0)=class'NewNet_ClassicSniperFire'
}
