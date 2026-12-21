class UTComp_BioRifle extends BioRifle
    HideDropDown
	CacheExempt;

var float NextLook;   // TruLook.Refresh

var bool bCantFire;

replication
{
    reliable if( Role==ROLE_Authority )
        LockOut, UnLock;
}

simulated function PostBeginPlay()
{
    super.PostBeginPlay();

    //these weapon settings are per class config, stored under [Package.Class], so nothing the
    //player sets on the stock weapon ever reaches this subclass.  we are also CacheExempt, so
    //we are left out of the .ucl records the stock weapon/crosshair menu lists, meaning they
    //never get set on us directly either.  take them from the stock weapon on every spawn -
    //keeping our own saved copy meant each new package name orphaned the player's settings
    if(Level.NetMode != NM_DedicatedServer)
    {
        ExchangeFireModes=class'BioRifle'.default.ExchangeFireModes;
        Priority=class'BioRifle'.default.Priority;
        CustomCrosshair=class'BioRifle'.default.CustomCrosshair;
        CustomCrosshairColor=class'BioRifle'.default.CustomCrosshairColor;
        CustomCrosshairScale=class'BioRifle'.default.CustomCrosshairScale;
        CustomCrosshairTextureName=class'BioRifle'.default.CustomCrosshairTextureName;
    }
}

simulated function LockOut()
{
    bCantFire=true;
}

simulated function UnLock()
{
    bCantFire=false;
}

// The host's look (TruLook): the third person attachment, chosen on the server
function AttachToPawn(Pawn P)
{
    local class<InventoryAttachment> Shown;

    Shown = class<InventoryAttachment>(class'TruLook'.static.Pick(Self, AttachmentClass));
    if (Shown != None)
        AttachmentClass = Shown;
    Super.AttachToPawn(P);
}

// The host's look (TruLook): first person skins
simulated function BringUp(optional Weapon PrevWeapon)
{
    Super.BringUp(PrevWeapon);
    class'TruLook'.static.Apply(Self);
}

simulated function Tick(float DeltaTime)
{
    Super.Tick(DeltaTime);
    class'TruLook'.static.Refresh(Self, NextLook);
}

simulated function bool ReadyToFire(int Mode)
{
    if(bCantFire)
	    return false;
	return super.ReadyToFire(mode);
}

DefaultProperties
{
    FireModeClass(0)=class'UTComp_BioFire'
    FireModeClass(1)=class'UTComp_BioChargedFire'
    PickupClass=Class'UTComp_BioRiflePickup'
}
