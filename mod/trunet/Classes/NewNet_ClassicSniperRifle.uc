class NewNet_ClassicSniperRifle extends UTComp_ClassicSniperRifle
    HideDropDown
	CacheExempt;

var private TruHistory StatsListener;

var TimeStamp_Pawn T;
var TruHistory M;

// A NewNet shot the server's refire timer is holding back, see ServerStartFire
var bool bNewNetDelayed;
var float DelayStamp;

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
    bNewNetDelayed = false;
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
            bsp = PlayerController(Pawn(Owner).Controller);
            if(bsp != None && bsp.bBehindView)
                AimDir = Vector(class'TruHistory'.static.Adjust3pAim(bsp, Start));
            else
                AimDir = Vector(class'TruHistory'.static.AlignToView(Pawn(Owner).Controller.Rotation));
            A = Trace(HL,HN,Start+AimDir*40000.0,Start,true);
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

    F.PingDT = M.ClientTimeStamp - M.GetStamp(ClientTimeStamp)-DT + 0.5*M.AverDT;
    F.bUseEnhancedNetCode = true;
    F.AverDT = M.AverDT;
    F.bBelievesHit = bBelievesHit;
    F.bBelievesHead = bBelievesHead;
    F.BelievedHitActor = A;
    F.bFirstGo = true;

    // Saved before the refire test, so a shot the server holds back keeps them too.
    // The aim is always the client's; its eye position only when it is believable.
    bNewNetDelayed = false;
    F.SavedVec.X = V.X;
    F.SavedVec.Y = V.Y;
    F.SavedVec.Z = V.Z;
    F.SavedRot.Yaw = R.Yaw;
    F.SavedRot.Pitch = R.Pitch;
    F.SavedRot.Roll = 0;
    F.bUseReplicatedInfo = M.IsReasonableFireStart(Pawn(Owner), F.SavedVec);
    F.bUseReplicatedRot = true;

    if ( (F.NextFireTime <= Level.TimeSeconds + F.PreFireTime) && StartFire(Mode) )
    {
        F.ServerStartFireTime = Level.TimeSeconds;
        F.bServerDelayStartFire = false;
    }
    else if ( F.AllowFire() )
    {
        F.bServerDelayStartFire = true;
        bNewNetDelayed = true;
        DelayStamp = M.ClientTimeStamp;
    }
    else
    {
        ClearClientAim();
        ClientForceAmmoUpdate(Mode, AmmoAmount(Mode));
    }
}

// The engine starts a held-back shot through here (AWeapon::TickAuthoritative) once
// the refire timer allows. A NewNet shot keeps what its client sent, and its rewind
// grows by the time it waited, so it still goes back to when the client fired.
function ServerStartFire(byte Mode)
{
    Super.ServerStartFire(Mode);

    if(bNewNetDelayed && Mode == 0 && !FireMode[0].bServerDelayStartFire)
    {
        bNewNetDelayed = false;
        NewNet_ClassicSniperFire(FireMode[0]).PingDT += M.ClientTimeStamp - DelayStamp;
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
