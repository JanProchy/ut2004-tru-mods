// TUS career looks on TRUnet's weapons, as TAM shows them on its own: from the counters on RePRI
// (TotalShockCombos, TotalHeadShots, TotalBioKills). TAM's attachments, tier effects and textures are used
// as they are; the first person skins and the shock core are TAM's Apply* code, which lives in TAM's
// weapons and cannot be called on ours. Thresholds and colours are TAM's (TAMv45_Alpha, unchanged from 19 Nov to 26 Dec 2026).
class TUSLook extends TruLook;

static function RePRI Counters(Actor A)
{
    if (A == None || A.Instigator == None)
        return None;
    return RePRI(A.Instigator.PlayerReplicationInfo);
}

// 0 none, 1 bronze (50 combos), 2 silver (250), 3 gold (500): GoldenShockAttachment, NewNet_ShockRifle
static function int ShockTier(Actor A)
{
    local RePRI PRI;

    PRI = Counters(A);
    if (PRI == None)
        return 0;
    if (PRI.TotalShockCombos >= 500)
        return 3;
    if (PRI.TotalShockCombos >= 250)
        return 2;
    if (PRI.TotalShockCombos >= 50)
        return 1;
    return 0;
}

// 0 none, 1 bronze (100 headshots), 2 silver (500), 3 gold (1000): GoldenSniperAttachment, NewNet_SniperRifle
static function int LGTier(Actor A)
{
    local RePRI PRI;

    PRI = Counters(A);
    if (PRI == None)
        return 0;
    if (PRI.TotalHeadShots >= 1000)
        return 3;
    if (PRI.TotalHeadShots >= 500)
        return 2;
    if (PRI.TotalHeadShots >= 100)
        return 1;
    return 0;
}

// 100 bio kills: WhiteBioAttachment, NewNet_BioRifle, NewNet_BioGlob
static function bool WhiteBio(Actor A)
{
    local RePRI PRI;

    PRI = Counters(A);
    return PRI != None && PRI.TotalBioKills >= 100;
}

// TAM's attachments pick their tier themselves. TAM's combo only for a shooter with a tier.
static function class<Actor> Swap(Actor Source, class<Actor> Stock)
{
    if (ClassIsChildOf(Stock, class'ShockAttachment'))
        return class'GoldenShockAttachment';
    if (ClassIsChildOf(Stock, class'SniperAttachment'))
        return class'GoldenSniperAttachment';
    if (ClassIsChildOf(Stock, class'BioAttachment'))
        return class'WhiteBioAttachment';
    if (ClassIsChildOf(Stock, class'ShockCombo') && ShockTier(Source) >= 1)
        return class'TierShockCombo';
    return Stock;
}

static simulated function Dress(Actor A)
{
    if (ShockRifle(A) != None && SuperShockRifle(A) == None)
        DressWeapon(A, ShockSkin(ShockTier(A)));
    else if (SniperRifle(A) != None)
        DressWeapon(A, LGSkin(LGTier(A)));
    else if (BioRifle(A) != None)
    {
        if (WhiteBio(A))
            DressWeapon(A, Texture'TAMv45_Alpha.Skins.WhiteBio');
    }
    else if (ShockProjectile(A) != None)
        DressCore(ShockProjectile(A));
    else if (BioGlob(A) != None)
    {
        if (WhiteBio(A))
            SetSkin(A, 0, Texture'TAMv45_Alpha.Skins.WhiteBio');
    }
    else if (NewLightningBolt(A) != None)
    {
        // NewNet_GoldenLightningBolt and NewNet_Client_LightningBolt: from silver on
        if (LGTier(A) >= 3)
            SetSkin(A, 0, Texture'TAMv45_Alpha.Skins.PinkLightning');
        else if (LGTier(A) == 2)
            SetSkin(A, 0, Texture'TAMv45_Alpha.Skins.SilverLightning');
    }
}

// TierColorShockBeamEffect: bronze from 50 combos, silver from 250 (gold stays silver, as in TAM)
static simulated function bool Tint(Actor A, out Color C, out Material White)
{
    local int Tier;

    if (ShockBeamEffect(A) == None)
        return false;
    Tier = ShockTier(A);
    if (Tier == 0)
        return false;
    if (Tier >= 2)
    {
        C.R = 190; C.G = 220; C.B = 255;
    }
    else
    {
        C.R = 255; C.G = 140; C.B = 45;
    }
    C.A = 255;
    White = Texture'TAMv45_Alpha.Skins.ShockBeamTex_white';
    return true;
}

static function Material ShockSkin(int Tier)
{
    switch (Tier)
    {
        case 3: return Texture'TAMv45_Alpha.Skins.GoldShock';
        case 2: return Texture'TAMv45_Alpha.Skins.SilverLG';
        case 1: return Texture'TAMv45_Alpha.Skins.BronzeLG';
    }
    return None;
}

static function Material LGSkin(int Tier)
{
    switch (Tier)
    {
        case 3: return Texture'TAMv45_Alpha.Skins.GoldLG';
        case 2: return Texture'TAMv45_Alpha.Skins.SilverLG';
        case 1: return Texture'TAMv45_Alpha.Skins.BronzeLG';
    }
    return None;
}

// ApplyGoldShock, ApplyGoldenLG, ApplyWhiteBio: no tier keeps the weapon's own skins
static simulated function DressWeapon(Actor W, Material M)
{
    if (M == None)
        return;
    SetSkin(W, 1, M);
    SetSkin(W, 0, M);
    W.HighDetailOverlay = M;
}

static simulated function SetSkin(Actor A, int Index, Material M)
{
    if (A.Skins.Length <= Index)
        A.Skins.Length = Index + 1;
    A.Skins[Index] = M;
}

// NewNet_ShockProjectile.ApplyBallTierSkin: the core glows in TierShockBall from bronze on
static simulated function DressCore(ShockProjectile Core)
{
    local int Tier;

    Tier = ShockTier(Core);
    if (Tier == 0 || TierShockBall(Core.ShockBallEffect) != None)
        return;
    if (Core.ShockBallEffect != None)
        Core.ShockBallEffect.Destroy();
    Core.ShockBallEffect = Core.Spawn(class'TierShockBall', Core);
    if (Core.ShockBallEffect == None)
        return;
    Core.ShockBallEffect.SetBase(Core);
    TierShockBall(Core.ShockBallEffect).ShockTier = Min(Tier, 2);
}
