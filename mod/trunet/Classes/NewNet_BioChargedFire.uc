class NewNet_BioChargedFire extends UTComp_BioChargedFire;

var float PingDT;
var vector LaunchVelocity; // set by NewExtrapolate: velocity at the point the projectile spawns
var bool bUseEnhancedNetCode;

const PROJ_TIMESTEP = 0.0201;
const MAX_PROJECTILE_FUDGE = 0.07500;

function projectile OldNetSpawnProjectile(Vector Start, Rotator Dir)
{
    local BioGlob Glob;

    GotoState('');

    if (GoopLoad == 0) return None;

    Glob = Weapon.Spawn(class'TeamColorBioGlob',,, Start, Dir);
    if ( Glob != None )
    {
		Glob.Damage *= DamageAtten;
		Glob.SetGoopLevel(GoopLoad);
		Glob.AdjustSpeed();
    }
    GoopLoad = 0;
    if ( Weapon.AmmoAmount(ThisModeNum) <= 0 )
        Weapon.OutOfAmmo();
    return Glob;
}

function projectile SpawnProjectile(Vector Start, Rotator Dir)
{
    local rotator NewDir,outDir;
    local float f,g;
    local vector End, HitLocation, HitNormal, VZ;
    local actor Other;

    local BioGlob Glob;

    GotoState('');

    if (GoopLoad == 0) return None;

    if(!bUseEnhancedNetCode)
        return OldNetSpawnProjectile(start,Dir);
    if( class'BioGlob' != none )
    {
        if(PingDT > 0.0 && Weapon.Owner!=None)
        {
            OutDir=Dir;
            for(f=0.00; f<pingDT + PROJ_TIMESTEP; f+=PROJ_TIMESTEP)
            {
                //Make sure the last trace we do is right where we want
                //the proj to spawn if it makes it to the end
                g = Fmin(pingdt, f);
                //Where will it be after deltaF, NewDir byRef for next tick
                 End = Start + NewExtrapolate(Dir, g, outDir, GoopLoad);

                //Put pawns there
                TimeTravel(pingdt - g);
                //Trace between the start and extrapolated end
                Other = DoTimeTravelTrace(HitLocation, HitNormal, End, Start);
                if(Other!=None)
                {
                    break;
                }
                //repeat
           }
           UnTimeTravel();

           // Something was hit part of the way through the last step: gravity has not worked for all of it
           if(Other != None && End != Start)
               LaunchVelocity -= Weapon.Owner.PhysicsVolume.Gravity*g*(1.0 - FMin(1.0, VSize(HitLocation - Start)/VSize(End - Start)));

           if(Other!=None && Other.IsA('PawnCollisionCopy'))
           {
                 HitLocation = HitLocation + PawnCollisionCopy(Other).CopiedPawn.Location - Other.Location;
                 Other=PawnCollisionCopy(Other).CopiedPawn;
           }

           VZ.Z = class'BioGlob'.default.TossZ;
           NewDir =  rotator(vector(OutDir)*class'BioGlob'.default.speed - VZ);
           if(Other == none)
               glob = Weapon.Spawn(class'NewNet_BioGlob',,, End, NewDir);
           else if(Pawn(Other) != None)
           {
               glob = Weapon.Spawn(class'NewNet_BioGlob',,, HitLocation - Vector(Newdir)*4.0, NewDir);
               if(glob == None)
                   glob = Weapon.Spawn(class'NewNet_BioGlob',,, HitLocation - Vector(Newdir)*16.0, NewDir);
           }
           else
           {
               glob = Weapon.Spawn(class'NewNet_BioGlob',,, HitLocation - Vector(Newdir)*16.0, NewDir);
           }
        }
        else
            glob = Weapon.Spawn(class'NewNet_BioGlob',,, Start, Dir);
    }

    if ( Glob != None )
    {
		Glob.Damage *= DamageAtten;
		Glob.SetGoopLevel(GoopLoad);
		Glob.AdjustSpeed();
		// AdjustSpeed rebuilt the velocity from the rotation, which is off after a launch further along the arc
		if(PingDT > 0.0 && Weapon.Owner != None && !Glob.bDeleteMe)
			Glob.Velocity = LaunchVelocity;
		if(!Glob.bDeleteMe && Pawn(Other) != None)
			Glob.ProcessTouch(Other, HitLocation);
    }
    GoopLoad = 0;
    if ( Weapon.AmmoAmount(ThisModeNum) <= 0 )
        Weapon.OutOfAmmo();
    return Glob;
}

function vector NewExtrapolate(rotator Dir, float dF, out rotator outDir, byte GoopLoad)
{
    local vector V;
    local vector Pos;
    local float GooSpeed;

    if ( GoopLoad < 1 )
	    GooSpeed =  class'BioGlob'.default.speed;
	else
	    GooSpeed =  class'BioGlob'.default.speed * (0.4 + GoopLoad)/(1.4*GoopLoad);

    V = vector(Dir)*GooSpeed;
    V.Z += ProjectileClass.default.TossZ;

    Pos = V*dF + 0.5*square(dF)*Weapon.Owner.PhysicsVolume.Gravity;
    LaunchVelocity = V + dF*Weapon.Owner.PhysicsVolume.Gravity;
    OutDir = rotator(LaunchVelocity);
    return Pos;
}

function vector Extrapolate(out rotator Dir, float dF, byte GoopLoad)
{
    local rotator OldDir;
    local float GooSpeed;

    OldDir = Dir;

    if ( GoopLoad < 1 )
	    GooSpeed =  class'BioGlob'.default.speed;
	else
	    GooSpeed =  class'BioGlob'.default.speed * (0.4 + GoopLoad)/(1.4*GoopLoad);

    Dir = rotator(vector(OldDir)*Goospeed + Weapon.Owner.PhysicsVolume.Gravity*dF);

    return vector(OldDir)*Goospeed*dF + 0.5*Square(dF)*Weapon.Owner.PhysicsVolume.Gravity;
}

// Lag-compensated trace, see TruHistory.TimeTravelTrace
function Actor DoTimeTravelTrace(Out vector Hitlocation, out vector HitNormal, vector End, vector Start)
{
    return NewNet_BioRifle(Weapon).M.TimeTravelTrace(Weapon, Instigator, HitLocation, HitNormal, End, Start);
}

function TimeTravel(float delta)
{
    if(NewNet_BioRifle(Weapon).M == none)
        foreach Weapon.DynamicActors(class'TruHistory',NewNet_BioRifle(Weapon).M)
            break;

    NewNet_BioRifle(Weapon).M.TimeTravelCopies(Delta, Instigator);
}

function UnTimeTravel()
{
    NewNet_BioRifle(Weapon).M.UnTimeTravelCopies();
}

DefaultProperties
{

}
