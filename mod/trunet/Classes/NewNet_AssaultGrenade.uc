class NewNet_AssaultGrenade extends UTComp_AssaultGrenade;

var float PingDT;
var vector LaunchVelocity; // set by NewExtrapolate: velocity at the point the projectile spawns
var bool bUseEnhancedNetCode;

const PROJ_TIMESTEP = 0.0201;
const MAX_PROJECTILE_FUDGE = 0.0750;

function projectile SpawnProjectile(Vector Start, Rotator Dir)
{
    local Grenade g;
    local vector X, Y, Z;
    local float pawnSpeed;
    local vector Velocity;
    local float Speed;

    local rotator NewDir, outDir;
    local actor Other;
    local vector HitNormal,HitLocation,End;
    local float h,f;

    if(!bUseEnhancedNetCode)
    {
        return super.SpawnProjectile(start,dir);
    }

    Weapon.GetViewAxes(X,Y,Z);
    pawnSpeed = X dot Instigator.Velocity;
    if ( Bot(Instigator.Controller) != None )
		Speed = mHoldSpeedMax;
	else
		Speed = mHoldSpeedMin + HoldTime*mHoldSpeedGainPerSec;
	Speed = FClamp(Speed, mHoldSpeedMin, mHoldSpeedMax);
    Speed = pawnSpeed + Speed;
    Velocity = Speed * Vector(Dir);

    if(PingDT > 0.0 && Weapon.Owner!=None)
    {
            OutDir=Dir;
            for(f=0.00; f<pingDT + PROJ_TIMESTEP; f+=PROJ_TIMESTEP)
            {
                //Make sure the last trace we do is right where we want
                //the proj to spawn if it makes it to the end
                h = Fmin(pingdt, f);
                //Where will it be after deltaF, NewDir byRef for next tick

                End = Start + NewExtrapolate(Dir, h, outDir, Speed);

                //Put pawns there
                TimeTravel(pingdt - h);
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
               LaunchVelocity -= Weapon.Owner.PhysicsVolume.Gravity*h*(1.0 - FMin(1.0, VSize(HitLocation - Start)/VSize(End - Start)));

           if(Other!=None && Other.IsA('PawnCollisionCopy'))
           {
                 HitLocation = HitLocation + PawnCollisionCopy(Other).CopiedPawn.Location - Other.Location;
                 Other=PawnCollisionCopy(Other).CopiedPawn;
           }

           Velocity = LaunchVelocity;
           NewDir = OutDir;
           if(Other == none)
               g = Grenade(Weapon.Spawn(ProjectileClass,,, End, NewDir));
           else
               g = Grenade(Weapon.Spawn(ProjectileClass,,, HitLocation - Vector(Newdir)*16.0, NewDir));
    }
    else
        g = Grenade(Weapon.Spawn(ProjectileClass, instigator,, Start, Dir));

    if(g==None)
        return none;

    g.Speed = Speed;
    g.Velocity = Velocity;
    g.Damage *= DamageAtten;

    return g;
}

// Speed is the launch speed of this grenade (hold time and the shooter's run), not the class default.
// Stock adds no TossZ to it.
function vector NewExtrapolate(rotator Dir, float dF, out rotator outDir, float Speed)
{
    local vector V;
    local vector Pos;

    V = vector(Dir)*Speed;

    Pos = V*dF + 0.5*square(dF)*Weapon.Owner.PhysicsVolume.Gravity;
    LaunchVelocity = V + dF*Weapon.Owner.PhysicsVolume.Gravity;
    OutDir = rotator(LaunchVelocity);
    return Pos;
}

function vector Extrapolate(out rotator Dir, float dF, float Speed)
{
    local rotator OldDir;
    OldDir=Dir;

    Dir = rotator(vector(OldDir)*speed + Weapon.Owner.PhysicsVolume.Gravity*dF);

    return vector(OldDir)*speed*dF + 0.5*Square(dF)*Weapon.Owner.PhysicsVolume.Gravity;
}

// Lag-compensated trace, see TruHistory.TimeTravelTrace
function Actor DoTimeTravelTrace(Out vector Hitlocation, out vector HitNormal, vector End, vector Start)
{
    return NewNet_AssaultRifle(Weapon).M.TimeTravelTrace(Weapon, Instigator, HitLocation, HitNormal, End, Start);
}

function TimeTravel(float delta)
{
    if(NewNet_AssaultRifle(Weapon).M == none)
        foreach Weapon.DynamicActors(class'TruHistory',NewNet_AssaultRifle(Weapon).M)
            break;

    NewNet_AssaultRifle(Weapon).M.TimeTravelCopies(Delta, Instigator);
}

function UnTimeTravel()
{
    NewNet_AssaultRifle(Weapon).M.UnTimeTravelCopies();
}

defaultproperties
{
}
