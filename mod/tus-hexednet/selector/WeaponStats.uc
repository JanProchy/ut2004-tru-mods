class WeaponStats extends Object;

static function int Register(AwardPRI A, class<WeaponDamageType> Kind, int Mode, optional int Pellets)
{
    local int i;

    i = A.Statistics_RegisterWeaponDamageType(Kind, Mode, Pellets);
    // Damage taken can create the record before the weapon is issued.
    if (A.Statistics_WeaponDamage[i].Projectiles == 0)
    {
        A.Statistics_WeaponDamage[i].FireModeIndex = Mode;
        A.Statistics_WeaponDamage[i].Projectiles = Max(1, Pellets);
    }
    return i;
}

static function RegisterDamageTypes(AwardPRI A)
{
    if (A == None)
        return;
    Register(A, class'DamTypeShockBeam', 0);
    Register(A, class'DamTypeShockBall', 1);
    Register(A, class'DamTypeShockCombo', 2);
    Register(A, class'DamTypeSniperShot', 0);
    Register(A, class'DamTypeSniperHeadShot', 2);
    Register(A, class'DamTypeRocket', 0);
    Register(A, class'DamTypeRocketHoming', 2);
    Register(A, class'DamTypeFlakChunk', 0, 9);
    Register(A, class'DamTypeFlakShell', 1);
    Register(A, class'DamTypeMinigunBullet', 0);
    Register(A, class'DamTypeMinigunAlt', 1);
    Register(A, class'DamTypeLinkPlasma', 0);
    Register(A, class'DamTypeLinkShaft', 1);
    Register(A, class'DamTypeBioGlob', 0);
    Register(A, class'DamTypeAssaultBullet', 0);
    Register(A, class'DamTypeAssaultGrenade', 1);
}

static function Record(Weapon W, int Mode, int Amount)
{
    local AwardPRI A;
    local class<WeaponDamageType> Kind;
    local int Count;

    if (W.Instigator == None)
        return;
    A = AwardPRI(W.Instigator.PlayerReplicationInfo);
    if (A == None)
        return;

    Count = 1;
    if (SuperShockRifle(W) != None)
        Kind = class'DamTypeSuperShockBeam';
    else if (ShockRifle(W) != None)
    {
        if (Mode == 0) Kind = class'DamTypeShockBeam';
        else Kind = class'DamTypeShockBall';
    }
    else if (ClassicSniperRifle(W) != None)
        Kind = class'DamTypeClassicSniper';
    else if (SniperRifle(W) != None)
        Kind = class'DamTypeSniperShot';
    else if (RocketLauncher(W) != None)
    {
        Kind = class'DamTypeRocket';
        Mode = 0;
        Count = Amount;
    }
    else if (FlakCannon(W) != None)
    {
        if (Mode == 0)
        {
            Kind = class'DamTypeFlakChunk';
            Count = 9;
        }
        else Kind = class'DamTypeFlakShell';
    }
    else if (MiniGun(W) != None)
    {
        if (Mode == 0) Kind = class'DamTypeMinigunBullet';
        else Kind = class'DamTypeMinigunAlt';
    }
    else if (LinkGun(W) != None)
    {
        if (Mode == 0) Kind = class'DamTypeLinkPlasma';
        else if (LinkGun(W).Linking) return;
        else Kind = class'DamTypeLinkShaft';
    }
    else if (BioRifle(W) != None)
    {
        Kind = class'DamTypeBioGlob';
        Mode = 0;
    }
    else if (AssaultRifle(W) != None)
    {
        if (Mode == 0) Kind = class'DamTypeAssaultBullet';
        else Kind = class'DamTypeAssaultGrenade';
    }
    if (Kind != None)
        A.Statistics_LogWeaponFiredByIndex(Register(A, Kind, Mode), Count);
}

static function Combo(Pawn Shooter, Pawn CoreOwner)
{
    local AwardPRI A;
    local int i;

    A = AwardPRI(Shooter.PlayerReplicationInfo);
    if (A == None || !A.Statistics_ShouldLog())
        return;
    // TAM treats a combo as one shot, not a beam plus a ball.
    i = Register(A, class'DamTypeShockBeam', 0);
    if (A.Statistics_WeaponDamage[i].Fired > 0)
        A.Statistics_WeaponDamage[i].Fired--;
    if (Shooter == CoreOwner)
    {
        i = Register(A, class'DamTypeShockBall', 1);
        if (A.Statistics_WeaponDamage[i].Fired > 0)
            A.Statistics_WeaponDamage[i].Fired--;
    }
    A.Statistics_LogWeaponFiredByIndex(Register(A, class'DamTypeShockCombo', 2), 1);
}
