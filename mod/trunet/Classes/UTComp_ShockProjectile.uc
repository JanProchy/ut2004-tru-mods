class UTComp_ShockProjectile extends TeamColorShockProjectile;

#exec AUDIO IMPORT FILE=Sounds\Impressive.wav        GROUP=Sounds
#exec AUDIO IMPORT FILE=Sounds\MostImpressive.wav    GROUP=Sounds

var Sound ImpressiveSound;
var Sound MostImpressiveSound;

var class<WeaponDamageType> ComboRadiusDamageType;

// total damage this combo dealt to enemy pawns (set in HurtRadiusEx)
var float ComboDamageDealt;

// copy from projectile -> hurt radius, return true if anybody killed
simulated function bool HurtRadiusEx( float DamageAmount, float DamageRadius, class<DamageType> DamageType, float Momentum, vector HitLocation )
{
	local actor Victims;
	local float damageScale, dist;
	local vector dir;
    local bool bKilledPlayer;
    local float prevHealth;

	if ( bHurtEntry )
		return false;

	bHurtEntry = true;
    bKilledPlayer = false;
    ComboDamageDealt = 0.0;
	foreach VisibleCollidingActors( class 'Actor', Victims, DamageRadius, HitLocation )
	{
		// don't let blast damage affect fluid - VisibleCollisingActors doesn't really work for them - jag
		if( (Victims != self) && (Hurtwall != Victims) && (Victims.Role == ROLE_Authority) && !Victims.IsA('FluidSurfaceInfo') )
		{
            if(Pawn(Victims) != None)
                prevHealth = Pawn(Victims).Health;

			dir = Victims.Location - HitLocation;
			dist = FMax(1,VSize(dir));
			dir = dir/dist;
			damageScale = 1 - FMax(0,(dist - Victims.CollisionRadius)/DamageRadius);
			if ( Instigator == None || Instigator.Controller == None )
				Victims.SetDelayedDamageInstigatorController( InstigatorController );
			if ( Victims == LastTouched )
				LastTouched = None;
			Victims.TakeDamage
			(
				damageScale * DamageAmount,
				Instigator,
				Victims.Location - 0.5 * (Victims.CollisionHeight + Victims.CollisionRadius) * dir,
				(damageScale * Momentum * dir),
				DamageType
			);
			if (Vehicle(Victims) != None && Vehicle(Victims).Health > 0)
				Vehicle(Victims).DriverRadiusDamage(DamageAmount, DamageRadius, InstigatorController, DamageType, Momentum, HitLocation);

            if(xPawn(Victims) != None && Victims != Instigator)
                ComboDamageDealt += damageScale * DamageAmount;

            if(Pawn(Victims) != None && Pawn(Victims).Health <= 0 && prevHealth > 0 && Victims != Instigator)
                bKilledPlayer = true;

		}
	}
	if ( (LastTouched != None) && (LastTouched != self) && (LastTouched.Role == ROLE_Authority) && !LastTouched.IsA('FluidSurfaceInfo') )
	{
		Victims = LastTouched;
		LastTouched = None;
		dir = Victims.Location - HitLocation;
		dist = FMax(1,VSize(dir));
		dir = dir/dist;
		damageScale = FMax(Victims.CollisionRadius/(Victims.CollisionRadius + Victims.CollisionHeight),1 - FMax(0,(dist - Victims.CollisionRadius)/DamageRadius));
		if ( Instigator == None || Instigator.Controller == None )
			Victims.SetDelayedDamageInstigatorController(InstigatorController);

        if(Pawn(Victims) != None)
            prevHealth = Pawn(Victims).Health;

		Victims.TakeDamage
		(
			damageScale * DamageAmount,
			Instigator,
			Victims.Location - 0.5 * (Victims.CollisionHeight + Victims.CollisionRadius) * dir,
			(damageScale * Momentum * dir),
			DamageType
		);
		if (Vehicle(Victims) != None && Vehicle(Victims).Health > 0)
			Vehicle(Victims).DriverRadiusDamage(DamageAmount, DamageRadius, InstigatorController, DamageType, Momentum, HitLocation);

        if(xPawn(Victims) != None && Victims != Instigator)
            ComboDamageDealt += damageScale * DamageAmount;

        if(Pawn(Victims) != None && Pawn(Victims).Health <= 0 && prevHealth > 0.0 && Victims != Instigator)
            bKilledPlayer = true;
	}

	bHurtEntry = false;

    return bKilledPlayer;
}

function SuperExplosion()
{
	local actor HitActor;
	local vector HitLocation, HitNormal;
    local TeamColorShockCombo combo;
    local Vector Dir, InstDir;
    local float dot;
    local bool bKilledPlayer;
    local bool bIsImpressive;
    local bool bMostImpressive;

	bKilledPlayer = HurtRadiusEx(ComboDamage, ComboRadius, ComboRadiusDamageType, ComboMomentumTransfer, Location );

	combo = Spawn(class'TeamColorShockCombo');
    if(combo != None)
    {
        combo.TeamNum = TeamNum;
    }

    HitActor = Trace(HitLocation, HitNormal,Location - Vect(0,0,120), Location,false);
	if( HitActor != None)
	{
    	if ( (Level.NetMode != NM_DedicatedServer) && EffectIsRelevant(Location,false) )
        {
			Spawn(class'ComboDecal',self,,HitLocation, rotator(vect(0,0,-1)));
        }
	}

    if(bKilledPlayer)
    {
        bIsImpressive=false;
        bMostImpressive=false;
        Dir=Normal(Velocity);
        InstDir=Vector(Instigator.Controller.Rotation);
        dot = InstDir Dot Dir;

        //impressive requires the combo made at an angle AND in air at dodge speed
        if(dot > 0.0 && dot < 0.94
            && Instigator.Physics == PHYS_Falling
            && VSize(Instigator.Velocity) > Instigator.GroundSpeed * 1.2)
        {
            bIsImpressive = true;

            //most impressive additionally requires at least 120 combo damage
            if(ComboDamageDealt >= 120.0)
                bMostImpressive = true;
        }

        if(PlayerController(Instigator.Controller) != None)
        {
            if(bMostImpressive)
                class'TruHistory'.static.Award(Instigator.Controller, MostImpressiveSound,0.5, 2.0);
            else if(bIsImpressive)
                class'TruHistory'.static.Award(Instigator.Controller, ImpressiveSound,0.5, 2.0);
        }
    }

	PlaySound(ComboSound, SLOT_None,1.0,,800);
    DestroyTrails();
    Destroy();
}

event TakeDamage( int Damage, Pawn EventInstigator, vector HitLocation, vector Momentum, class<DamageType> DamageType)
{
    local TruHistory uPRI;
    if (EventInstigator != None && EventInstigator.Controller!=None)
        uPRI=class'TruHistory'.static.For(EventInstigator.Controller);

    if (DamageType == ComboDamageType)
    {
        Instigator = EventInstigator;
        SuperExplosion();

        if(uPRI != None)
        {
            uPRI.CountShot(EventInstigator.Controller, false, 0, 1);
	        uPRI.CountShot(EventInstigator.Controller, true, 10, -1);
	        uPRI.CountShot(EventInstigator.Controller, false, 10, -1);
	    }
        if( EventInstigator.Weapon != None )
        {
			EventInstigator.Weapon.ConsumeAmmo(0, ComboAmmoCost, true);
            Instigator = EventInstigator;
        }
    }
}

defaultproperties
{
    ComboRadiusDamageType=class'DamTypeShockCombo'
     ImpressiveSound=Sound'Sounds.Impressive'
     MostImpressiveSound=Sound'Sounds.MostImpressive'
}
