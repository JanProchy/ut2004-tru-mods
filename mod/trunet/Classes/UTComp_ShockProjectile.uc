class UTComp_ShockProjectile extends TeamColorShockProjectile;

var class<WeaponDamageType> ComboRadiusDamageType;

// total damage this combo dealt to enemy pawns (set in HurtRadiusEx)
var float ComboDamageDealt;
// The stock combo cost, kept before SetComboCost changes it: class defaults outlive a map change.
var int StockComboCost;

// COMBO-BLAST: server, set by NewNet_ShockBeamFire.DoTrace around the TakeDamage call when
// the shooter's client already showed this combo (Settings.bInstantComboBlast)
var bool bComboPredicted;

// Cores a Shock Combo costs, for every shock core: stock, team colour, UTComp and TRUnet. 0 or less: stock (3).
// Server only, once per map before the first shot: a core takes the cost of its class when it spawns.
static function SetComboCost(int Cost)
{
    if (class'UTComp_ShockProjectile'.default.StockComboCost <= 0)
        class'UTComp_ShockProjectile'.default.StockComboCost = class'ShockProjectile'.default.ComboAmmoCost;
    if (Cost <= 0)
        Cost = class'UTComp_ShockProjectile'.default.StockComboCost;
    class'ShockProjectile'.default.ComboAmmoCost = Cost;
    class'TeamColorShockProjectile'.default.ComboAmmoCost = Cost;
    class'UTComp_ShockProjectile'.default.ComboAmmoCost = Cost;
    class'NewNet_ShockProjectile'.default.ComboAmmoCost = Cost;
}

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
    local Actor combo;
    local Vector Dir, InstDir;
    local float dot;
    local bool bKilledPlayer;
    local bool bIsImpressive;
    local bool bMostImpressive;
    local PlayerReplicationInfo PredictedBy;
    local bool bSoundPlayed;

    // COMBO-BLAST: the shooter's client already played the sound and showed the blast.
    // PlayOwnedSound skips the owner's client when that owner is a remote pawn, so the
    // sound goes to everyone else. Done before the damage, which could kill the shooter
    // and unpossess the pawn.
    if(bComboPredicted && Instigator != None)
    {
        PredictedBy = Instigator.PlayerReplicationInfo;
        SetOwner(Instigator);
        PlayOwnedSound(ComboSound, SLOT_None, 1.0,, 800,, true);
        bSoundPlayed = true;
    }

	bKilledPlayer = HurtRadiusEx(ComboDamage, ComboRadius, ComboRadiusDamageType, ComboMomentumTransfer, Location );

	// The explosion is only a look: the host may show its own (TruLook)
	combo = Spawn(class'TruLook'.static.Pick(Self, class'TeamColorShockCombo'));
    if(TeamColorShockCombo(combo) != None)
    {
        TeamColorShockCombo(combo).TeamNum = TeamNum;
        TeamColorShockCombo(combo).PredictedBy = PredictedBy; // COMBO-BLAST: that client drops this copy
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
                class'TruHistory'.static.Award(Instigator.Controller, 'MostImpressive',0.5, 2.0);
            else if(bIsImpressive)
                class'TruHistory'.static.Award(Instigator.Controller, 'Impressive',0.5, 2.0);
        }
    }

    if(!bSoundPlayed) // COMBO-BLAST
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
}
