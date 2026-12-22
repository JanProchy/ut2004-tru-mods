//-----------------------------------------------------------
//
//-----------------------------------------------------------
class NewNet_LinkAltFire extends UTComp_LinkAltFire;

var float PingDT;
var bool bUseEnhancedNetCode;

const PROJ_TIMESTEP = 0.0201;
const MAX_PROJECTILE_FUDGE = 0.075;
const SLACK = 0.025;
const LINK_ACCEL = 3000.0; // LinkProjectile.PostNetBeginPlay

var class<Projectile> FakeProjectileClass;
var FakeProjectileManager FPM;

var vector OldInstigatorLocation;
var Vector OldInstigatorEyePosition;
var vector OldXAxis,OldYAxis, OldZAxis;
var rotator OldAim;

function Projectile SpawnProjectile(Vector Start, Rotator Dir)
{
    local LinkProjectile Proj;
    local vector HitLocation, HitNormal, End;
    local actor Other;
    local TruHistory uPRI;
    local float f,g,Step,Flown;

    if(Level.NetMode == NM_Client && class'TruSettings'.static.UseNewNet())
        return SpawnFakeProjectile(Start,Dir);
    if(!bUseEnhancedNetCode)
    {
       return super.SpawnProjectile(Start,Dir);
    }

    if(weapon.owner.IsA('xPawn') && xPawn(Weapon.Owner).Controller!=None)
    {
        uPRI=class'TruHistory'.static.For(xPawn(Weapon.Owner).Controller);
        if(uPRI!=None)
            uPRI.CountShot(xPawn(Weapon.Owner).Controller, false, 9, 2);
    }

    Start += Vector(Dir) * 10.0 * LinkGun(Weapon).Links;
    if(PingDT > 0.0 && Weapon.Owner!=None)
    {
        Start-=1.0*vector(Dir);
        for(f=0.00; f<pingDT + PROJ_TIMESTEP; f+=PROJ_TIMESTEP)
        {
            //Make sure the last trace we do is right where we want
            //the proj to spawn if it makes it to the end
            g = Fmin(pingdt, f);
            //Where will it be after deltaF, Dir byRef for next tick
            if(f >= pingDT)
               Step = pingDT-f+PROJ_TIMESTEP;
            else
               Step = PROJ_TIMESTEP;
            End = Start + Extrapolate(Dir, Flown, Step);
            Flown += Step;
            //Put pawns there
            TimeTravel(pingdt - g);
            //Trace between the start and extrapolated end
            Other = DoTimeTravelTrace(HitLocation, HitNormal, End, Start);
            if(Other!=None)
            {
                break;
            }
            //repeat
            Start=End;
       }
       UnTimeTravel();

       // Something was hit part of the way through the last step
       if(Other != None && End != Start)
           Flown -= Step*(1.0 - FMin(1.0, VSize(HitLocation - Start)/VSize(End - Start)));

       if(Other!=None && Other.IsA('PawnCollisionCopy'))
       {
             HitLocation = HitLocation + PawnCollisionCopy(Other).CopiedPawn.Location - Other.Location;
             Other=PawnCollisionCopy(Other).CopiedPawn;
       }

       if(Other == none)
           Proj = Weapon.Spawn(class'NewNet_LinkProjectile',,, End, Dir);
       else if(Pawn(Other) != None)
       {
           Proj = Weapon.Spawn(class'NewNet_LinkProjectile',,, HitLocation - Vector(dir)*4.0, Dir);
           if(Proj == None)
               Proj = Weapon.Spawn(class'NewNet_LinkProjectile',,, HitLocation - Vector(dir)*20.0, Dir);
           NewNet_LinkGun(Weapon).DispatchClientEffect(HitLocation - Vector(dir)*4.0, Dir);
       }
       else
       {
           Proj = Weapon.Spawn(class'NewNet_LinkProjectile',,, HitLocation - Vector(dir)*20.0, Dir);
           NewNet_LinkGun(Weapon).DispatchClientEffect(HitLocation - Vector(dir)*20.0, Dir);
       }
    }
    else
        Proj = Weapon.Spawn(class'NewNet_LinkProjectile',,, Start, Dir);
    if ( Proj != None )
    {
		Proj.Links = LinkGun(Weapon).Links;
		Proj.LinkAdjust();
		// As fast as the shooter's own copy is by now
		if(Flown > 0.0 && !Proj.bDeleteMe)
			Proj.Velocity = vector(Dir)*FMin(Proj.MaxSpeed, ProjectileClass.default.Speed + LINK_ACCEL*Flown);
	}
	if(NewNet_LinkProjectile(proj)!=None)
    {
        NewNet_LinkProjectile(proj).Index=NewNet_LinkGun(Weapon).CurIndex;
        NewNet_LinkGun(Weapon).CurIndex++;
    }
    if(Proj != None && !Proj.bDeleteMe && Pawn(Other) != None)
        Proj.ProcessTouch(Other, HitLocation);

    return Proj;
}

// The way of a Link projectile that has flown for Flown seconds in the next dF. It speeds up all the time.
function vector Extrapolate(rotator Dir, float Flown, float dF)
{
    return vector(Dir)*dF*(ProjectileClass.default.Speed + LINK_ACCEL*(Flown + 0.5*dF));
}

// Lag-compensated trace, see TruHistory.TimeTravelTrace
function Actor DoTimeTravelTrace(Out vector Hitlocation, out vector HitNormal, vector End, vector Start)
{
    return NewNet_LinkGun(Weapon).M.TimeTravelTrace(Weapon, Instigator, HitLocation, HitNormal, End, Start);
}

function TimeTravel(float delta)
{
    if(NewNet_LinkGun(Weapon).M == none)
        foreach Weapon.DynamicActors(class'TruHistory',NewNet_LinkGun(Weapon).M)
            break;

    NewNet_LinkGun(Weapon).M.TimeTravelCopies(Delta, Instigator);
}

function UnTimeTravel()
{
    NewNet_LinkGun(Weapon).M.UnTimeTravelCopies();
}

function CheckFireEffect()
{
   if(Level.NetMode == NM_Client && Instigator.IsLocallyControlled())
   {
       if(class'NewNet_PRI'.default.PredictedPing - SLACK > MAX_PROJECTILE_FUDGE)
       {
           OldInstigatorLocation = Instigator.Location;
           OldInstigatorEyePosition = Instigator.EyePosition();
           Weapon.GetViewAxes(OldXAxis,OldYAxis,OldZAxis);
           OldAim=AdjustAim(OldInstigatorLocation+OldInstigatorEyePosition, AimError);
           SetTimer(class'NewNet_PRI'.default.PredictedPing - SLACK - MAX_PROJECTILE_FUDGE, false);
       }
       else
           DoClientFireEffect();
   }
}

function Timer()
{
   DoTimedClientFireEffect();
}

function PlayFiring()
{
   super.PlayFiring();

   if(Level.NetMode != NM_Client || !class'TruSettings'.static.UseNewNet())
       return;
   CheckFireEffect();
}

function DoClientFireEffect()
{
   super.DoFireEffect();
}

simulated function DoTimedClientFireEffect()
{
    local Vector StartProj, StartTrace, X,Y,Z;
    local Rotator R, Aim;
    local Vector HitLocation, HitNormal;
    local Actor Other;
    local int p;
    local int SpawnCount;
    local float theta;

    Instigator.MakeNoise(1.0);
    X = OldXaxis;
    Y = OldYaxis;
    Z = OldZaxis;

    StartTrace = OldInstigatorLocation + OldInstigatorEyePosition;

    StartProj = StartTrace + X*ProjSpawnOffset.X;
    if ( !Weapon.WeaponCentered() )
	    StartProj = StartProj + Weapon.Hand * Y*ProjSpawnOffset.Y + Z*ProjSpawnOffset.Z;

    // check if projectile would spawn through a wall and adjust start location accordingly
    Other = Weapon.Trace(HitLocation, HitNormal, StartProj, StartTrace, false);
    if (Other != None)
    {
        StartProj = HitLocation;
    }

    Aim = OldAim;
    SpawnCount = Max(1, ProjPerFire * int(Load));

    switch (SpreadStyle)
    {
    case SS_Random:
        X = Vector(Aim);
        for (p = 0; p < SpawnCount; p++)
        {
            R.Yaw = Spread * (FRand()-0.5);
            R.Pitch = Spread * (FRand()-0.5);
            R.Roll = Spread * (FRand()-0.5);
            SpawnFakeProjectile(StartProj, Rotator(X >> R));
        }
        break;
    case SS_Line:
        for (p = 0; p < SpawnCount; p++)
        {
            theta = Spread*PI/32768*(p - float(SpawnCount-1)/2.0);
            X.X = Cos(theta);
            X.Y = Sin(theta);
            X.Z = 0.0;
            SpawnFakeProjectile(StartProj, Rotator(X >> Aim));
        }
        break;
    default:
        SpawnFakeProjectile(StartProj, Aim);
    }
}

simulated function projectile SpawnFakeProjectile(Vector Start, Rotator Dir)
{
    local Projectile p;

    if(FPM==None)
        FindFPM();

    if(FPM.AllowFakeProjectile(FakeProjectileClass, NewNet_LinkGun(Weapon).CurIndex) && class'NewNet_PRI'.default.bLocalPlasma)
    {
        p = Spawn(FakeProjectileClass,Weapon.Owner,, Start, Dir);
    }
    if( p == none )
        return None;
    FPM.RegisterFakeProjectile(p, NewNet_LinkGun(Weapon).CurIndex);
    return p;
}

simulated function FindFPM()
{
    foreach Weapon.DynamicActors(class'FakeProjectileManager', FPM)
        break;
}

DefaultProperties
{
    FakeProjectileClass=class'NewNet_Fake_LinkProjectile'
    ProjectileClass=class'NewNet_LinkProjectile'
}
