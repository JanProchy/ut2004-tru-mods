class NewNet_ShockProjectile extends UTComp_ShockProjectile;

var PlayerController PC;
var vector DesiredDeltaFake;
var float CurrentDeltaFakeTime;
var bool bInterpFake;
var bool bOwned;

var FakeProjectileManager FPM;
var float FakeSearchEndTime; // owned: give up looking for a matching fake after this

// COMBO-HIDE: client, hidden because our own beam hit it here (see ClientComboHide)
var bool bComboHidden;
var ELightType ComboSavedLightType;
var Sound ComboSavedAmbientSound;

const INTERP_TIME = 0.70;
const PLACEBO_FIX = 0.025;
const COMBO_HIDE_SLACK = 0.1; // COMBO-HIDE: seconds allowed beyond 2x the round trip

replication
{
    unreliable if(bDemoRecording)
       DoMove, DoSetLoc;
}

simulated function PostNetBeginPlay()
{
    super.PostNetBeginPlay();
    if(Level.NetMode != NM_Client)
        return;
    DoPostNet();
}

simulated function DoPostNet()
{
    PC = Level.GetLocalPlayerController();
    if (CheckOwned())
    {
        FakeSearchEndTime = Level.TimeSeconds + FMax(1.0, 2.0*class'NewNet_PRI'.default.PredictedPing);
        if( !CheckForFakeProj())
        {
            class'TruHistory'.static.CoreLead(Self, "fallback", vect(0,0,0));
            DoMove(FMax(0.00, (class'NewNet_PRI'.default.PredictedPing - 1.5*class'TimeStamp'.default.AverDT))*Velocity);
        }
    }
}

// The client Tick is done once colouring is settled and there is no fake to find or follow.
simulated function bool ClientTickDone()
{
    return !bInterpFake && !bOwned && super.ClientTickDone();
}

simulated function DoMove(Vector V)
{
    Move(V);
}

simulated function DoSetLoc(Vector V)
{
    SetLocation(V);
}

simulated function bool CheckOwned()
{
    local TruSettings S;
    S = class'TruSettings'.static.Get();

    if(S != none && S.bEnableEnhancedNetCode==false)
        return false;
    bOwned = (PC!=None && PC.Pawn!=None && PC.Pawn == Instigator);
    return bOwned;
}

simulated function bool CheckForFakeProj()
{
     local Projectile FP;

     if(FPM == none)
        FindFPM();
     FP = FPM.GetFP(class'NewNet_Fake_ShockProjectile');
     if(FP != none)
     {
         bInterpFake=true;
         DesiredDeltaFake = Location - FP.Location;
         DesiredDeltaFake += Normal(Velocity) * class'TruHistory'.static.CoreLead(Self, "matched", DesiredDeltaFake);
         DoSetLoc(FP.Location);
         FPM.RemoveProjectile(FP);
         bOwned=False;
         return true;
     }
     return false;
}

simulated function FindFPM()
{
    foreach DynamicActors(class'FakeProjectileManager', FPM)
        break;
}

simulated function Tick(float deltatime)
{
    // Fake projectile matching and colouring are client-side, so a dedicated
    // server stops ticking this. The bot combo Tick in state WaitForCombo is
    // separate and still runs there.
    if(Level.NetMode == NM_DedicatedServer)
    {
        Disable('Tick');
        return;
    }
    super.Tick(deltatime);
    if(Level.NetMode != NM_Client)
        return;
    DoTick(deltatime);
}

simulated function DoTick(float deltatime)
{
    if(bInterpFake)
        FakeInterp(deltatime);
    else if(bOwned && !CheckForFakeProj() && Level.TimeSeconds > FakeSearchEndTime)
        bOwned = false; // a matching fake would have spawned by now; stop searching
}

simulated function FakeInterp(float dt)
{
    local vector V;
    local float OldDeltaFakeTime;

    V=DesiredDeltaFake*dt/INTERP_TIME;

    OldDeltaFakeTime = CurrentDeltaFakeTime;
    CurrentDeltaFakeTime+=dt;

    if(CurrentDeltaFakeTime < INTERP_TIME)
        Domove(V);
    else // (We overshot)
    {
        DoMove((INTERP_TIME - OldDeltaFakeTime)/dt*V);
        bInterpFake=False;
        //Turn off checking for fakes
    }
}

// COMBO-HIDE: our client-side beam (NewNet_ShockBeamFire.DoClientTrace) hit this ball,
// our own, so the server combos it about one round trip from now. Hide it until then
// instead of letting it fly on. Collision stays, so traces still stop here. If the
// server's destroy never comes, Timer shows the ball again.
// COMBO-BLAST: with Settings.bInstantComboBlast and bMayBlast (the shot is being sent with
// its flag), also show the blast and play its sound now. Returns true then, so the fire
// RPC tells the server not to send us its own.
simulated function bool ClientComboHide(bool bMayBlast)
{
    local TeamColorShockCombo Combo;
    local class<Actor> ComboClass;
    local bool bBlast;

    bBlast = bMayBlast && class'TruSettings'.static.Get().bInstantComboBlast;
    if(bBlast)
    {
        // The server's copy must be one that this client can drop (TeamColorShockCombo.PredictedBy)
        ComboClass = class'TruLook'.static.Pick(Self, class'TeamColorShockCombo');
        bBlast = ClassIsChildOf(ComboClass, class'TeamColorShockCombo');
    }
    if(bComboHidden || (!bBlast && !class'TruServerInfo'.static.HideComboedCore(Self)))
        return false;
    bComboHidden = true;
    bHidden = true;
    ComboSavedLightType = LightType;
    LightType = LT_None; // hidden actors still light
    ComboSavedAmbientSound = AmbientSound;
    AmbientSound = None;
    if(ShockBallEffect != None)
    {
        ShockBallEffect.Destroy();
        ShockBallEffect = None;
    }
    SetTimer(2.0*class'NewNet_PRI'.default.PredictedPing + COMBO_HIDE_SLACK, false);

    // COMBO-BLAST: as UTComp_ShockProjectile.SuperExplosion does on the server
    if(!bBlast)
        return false;
    Combo = TeamColorShockCombo(Spawn(ComboClass));
    if(Combo == None)
        return false;
    Combo.TeamNum = TeamNum;
    // On a client this plays locally only. Unlike PlaySound it also goes into a client demo.
    Combo.PlayOwnedSound(ComboSound, SLOT_None, 1.0,, 800,, true);
    return true;
}

// Server: ShockProjectile.Timer, inlined (grow the collision after 0.4 s).
// COMBO-HIDE client: the server never comboed this ball, so show it again.
simulated function Timer()
{
    if(Role == ROLE_Authority)
        SetCollisionSize(20, 20);
    else if(bComboHidden)
    {
        bComboHidden = false;
        bHidden = false;
        LightType = ComboSavedLightType;
        AmbientSound = ComboSavedAmbientSound;
        // as in TeamColorShockProjectile.PostBeginPlay
        ShockBallEffect = Spawn(class'TeamColorShockBall', self);
        if(ShockBallEffect != None)
            ShockBallEffect.SetBase(self);
        class'TruLook'.static.Apply(Self);
    }
}

// COMBO-HIDE: a hidden ball that hits something here before the combo arrives
// goes without the small explosion
simulated function Explode(vector HitLocation, vector HitNormal)
{
    if(bComboHidden)
    {
        Destroy();
        return;
    }
    super.Explode(HitLocation, HitNormal);
}

simulated function ProcessTouch(Actor Other, vector HitLocation)
{
    local TruHistory H;

    H = class'TruHistory'.static.BeginContact(Self);
    Super.ProcessTouch(Other, HitLocation);
    if (H != None)
        --H.ProjectileContacts;
}

event TakeDamage(int Damage, Pawn Shooter, vector HitLocation,
    vector Momentum, class<DamageType> DamageType)
{
    local TruHistory L;

    if (Role == ROLE_Authority && DamageType == ComboDamageType && Shooter != None)
    {
        L = class'TruHistory'.static.For(Shooter);
        if (L != None)
            L.OnShockCombo(Shooter, Instigator);
    }
    Super.TakeDamage(Damage, Shooter, HitLocation, Momentum, DamageType);
}

defaultproperties
{
}
