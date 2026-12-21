class F7Test extends Mutator config(F7Probe);
var config bool bProbeMovement;
var config bool bProbeBeam;
var bool bBeamChecked;
var int Steps;

// Simulate a predicted core whose server counterpart never reached the client.
simulated function CheckCorePreview(Weapon Rifle)
{
    local NewNet_ShockProjFire Fire;
    local Projectile OldCore, NewCore;
    local vector Start;

    Fire = NewNet_ShockProjFire(Rifle.GetFireMode(1));
    if (Fire == None)
        return;
    Start = Rifle.Instigator.Location + Rifle.Instigator.EyePosition();
    OldCore = Fire.SpawnFakeProjectile(Start, rot(0,0,0));
    if (OldCore == None)
        return;
    NewCore = Fire.SpawnFakeProjectile(Start, rot(0,16384,0));
    if (NewCore != None && (OldCore == None || OldCore.bDeleteMe)
        && Fire.FPM.GetFP(Fire.FakeProjectileClass) == NewCore)
        Log("F7CORE fresh preview");
    else
        Log("F7CORE stale preview");
    if (NewCore != None)
        Fire.FPM.RemoveProjectile(NewCore);
    if (OldCore != None && !OldCore.bDeleteMe)
        Fire.FPM.RemoveProjectile(OldCore);
}

// The core gives every game type the console command "trunet".
simulated function CheckCommand(GUIController GUI)
{
    local TruMenuPage Page;

    Page = TruMenuPage(GUI.ActivePage);
    if (Page == None)
    {
        Log("TRUCMD no page:" @ GUI.ActivePage);
        return;
    }
    Page.Refresh();
    Log("TRUCMD" @ Repl(Page.Text, Page.lb_Text.Separator, " | "));
    GUI.CloseAll(false);
}

simulated function CheckStats(PlayerController PC)
{
    local AwardPRI A;
    local int i, j;

    A = AwardPRI(PC.PlayerReplicationInfo);
    if (Steps == 17 || Steps == 24)
        RePlayer(PC).Statistics_ServerRequest_Update();
    for (i=0; i<A.ClientWeaponRecord.Length; ++i)
        for (j=0; j<A.ClientWeaponRecord[i].WeaponDamageRecord.Length; ++j)
            if (A.ClientWeaponRecord[i].WeaponDamageRecord[j].Fired > 0)
                Log("F3STAT" @ A.ClientWeaponRecord[i].WeaponDamageRecord[j].Class_WeaponDamageType
                    @ A.ClientWeaponRecord[i].WeaponDamageRecord[j].Fired
                    @ A.ClientWeaponRecord[i].WeaponDamageRecord[j].Accuracy);
}

function CheckBeam(Pawn Shooter)
{
    local Controller C;
    local Pawn Target;
    local Weapon Rifle;
    local ShockBeamFire Beam;
    local ShockProjectile Core;
    local int Before;

    if (bBeamChecked || !AwardPRI(Shooter.PlayerReplicationInfo).Statistics_ShouldLog())
        return;
    if (ChoicePawn(Shooter).Family == 1)
        Rifle = Weapon(Shooter.FindInventoryType(class'TUSHexedNET.HxNet_ShockRifle'));
    else
        Rifle = Weapon(Shooter.FindInventoryType(class'TRUnet.NewNet_ShockRifle'));
    if (Rifle == None)
        return;
    Beam = ShockBeamFire(Rifle.GetFireMode(0));
    for (C=Level.ControllerList; C!=None; C=C.NextController)
    {
        Target = C.Pawn;
        if (Bot(C)==None || Target==None || Target.Health<=50
            || Shooter.PlayerReplicationInfo.Team == C.PlayerReplicationInfo.Team)
            continue;
        Target.Velocity = vect(0,0,0);
        Before = Target.Health;
        if (ChoicePawn(Shooter).Family == 2)
        {
            Beam.SetPropertyText("bUseEnhancedNetCode", "True");
            Beam.SetPropertyText("PingDT", "0");
        }
        // One miss, one hit and an own combo: two beams at 50%, one combo.
        Rifle.ConsumeAmmo(0, 1);
        Rifle.ConsumeAmmo(0, 1);
        Beam.DoTrace(Target.Location - vect(60,0,0), rot(0,0,0));
        Log("F7BEAM" @ Target.Class @ Before @ Target.Health @ Target.Velocity @ Beam.Momentum);
        bBeamChecked = true;
        if (Target.Health >= Before || Target.Velocity.X <= 0)
            return;
        Log("F7BEAM enemy pushed");
        Core = ShockProjectile(Rifle.Spawn(ProjectileFire(Rifle.GetFireMode(1)).ProjectileClass,
            Shooter,, Shooter.Location + vect(0,0,60)));
        if (Core == None)
            return;
        Core.Instigator = Shooter;
        Core.ComboDamage = 0;
        Rifle.ConsumeAmmo(1, 1);
        Rifle.ConsumeAmmo(0, 1);
        // The combo takes its cost from the weapon in hand: TAM's, not stock's.
        Before = Shooter.Weapon.AmmoAmount(0);
        Core.TakeDamage(45, Shooter, Core.Location, vect(0,0,0), class'DamTypeShockBeam');
        Log("F7BEAM combo cost" @ Before - Shooter.Weapon.AmmoAmount(0) @ Shooter.Weapon.Class);
        return;
    }
}
simulated event PostBeginPlay()
{
    Super.PostBeginPlay();
    if (Role == ROLE_Authority && bProbeMovement)
    {
        Level.Game.PlayerControllerClassName = string(class'ProbePlayer');
        Level.Game.PlayerControllerClass = class'ProbePlayer';
    }
    SetTimer(1,true);
}
simulated function Timer()
{
    local Controller C;
    local PlayerController PC;
    local Inventory I;
    local GUIController GUI;
    local Menu_Menu3SPN Page;
    local Menu_TabNetcode Tab;
    local moComboBox Box;
    local int Mode;
    local NetChoice Choice;
    local int Count;
    local Pawn Shooter;

    if(Level.NetMode==NM_Client)
    {
        PC = Level.GetLocalPlayerController();
        if (PC == None || PC.PlayerReplicationInfo == None) return;
        ++Steps;
        if (Steps >= 17)
            CheckStats(PC);
        GUI = GUIController(PC.Player.GUIController);
        Mode = 3;
        if (PC.PlayerReplicationInfo.PlayerName == "HexTest")
            Mode = 4;
        if (PC.PlayerReplicationInfo.PlayerName == "TruTest")
            Mode = 5;
        if (Steps==2 || Steps==8 || Steps==21)
        {
            GUI.CloseAll(true);
            RePlayer(PC).Menu3SPN();
        }
        if (Steps==4 || Steps==10 || Steps==23)
        {
            Page = Menu_Menu3SPN(GUI.ActivePage);
            Tab = Menu_TabNetcode(Page.MenuTabNetcode);
            Box = Tab.CB_NetcodeMode;
            Log("F7BOX" @ Box.ItemCount() @ Box.GetIndex());
            if (Steps==4)
                Box.SetIndex(Mode);
            if (Steps==23)
                Box.SetIndex(1);
            Log("F7CHANGED" @ Box.GetIndex());
            GUI.CloseAll(false);
        }
        if (Steps == 19)
        {
            GUI.CloseAll(true);
            PC.ConsoleCommand("trunet");
        }
        if (Steps == 20)
            CheckCommand(GUI);
        if (Mode == 5 && PC.Pawn != None && Steps == 11)
            PC.SwitchWeapon(4);
        if (Mode == 5 && PC.Pawn != None && Steps == 13 && PC.Pawn.Weapon != None)
            CheckCorePreview(PC.Pawn.Weapon);
        if (Steps>13 && PC.Pawn!=None && PC.Pawn.Weapon!=None)
        {
            if (PC.Pawn.Weapon.InventoryGroup!=9)
                PC.SwitchWeapon(9);
            else if (Steps%2==0)
                PC.Pawn.Weapon.ClientStartFire(0);
        }
        return;
    }
    ++Steps;
    if (bProbeMovement && Steps >= 27)
        for (C=Level.ControllerList; C!=None; C=C.NextController)
            if (C.PlayerReplicationInfo != None && C.PlayerReplicationInfo.PlayerName == "TruTest")
                Shooter = C.Pawn;
    for (C=Level.ControllerList; C!=None; C=C.NextController)
    {
        if (AMPlayer(C)==None || C.PlayerReplicationInfo==None) continue;
        if (bProbeMovement)
        {
            Count = 0;
            foreach DynamicActors(class'NetChoice', Choice)
                if (Choice.Owner == C)
                    ++Count;
            Log("F7OWNER" @ C.PlayerReplicationInfo.PlayerName @ C.Class @ Count);
        }
        C.PlayerReplicationInfo.bReadyToPlay=true;
        if (C.Pawn==None) Level.Game.RestartPlayer(C);
        if (C.Pawn==None) continue;
        if (bProbeBeam && Steps >= 14 && ChoicePawn(C.Pawn) != None)
            CheckBeam(C.Pawn);
        if (Shooter != None && C.Pawn != Shooter && ProbePlayer(C) != None)
            ProbePlayer(C).ExerciseMove(Shooter);
        for (I=C.Pawn.Inventory; I!=None; I=I.Inventory)
            if (SniperRifle(I)!=None)
                Log("F7RESULT" @ C.PlayerReplicationInfo.PlayerName @ RePRI(C.PlayerReplicationInfo).NetcodeMode @ C.Pawn.Class @ I.Class @ Weapon(I).GetFireMode(0).Class);
    }
}
defaultproperties
{
    bAddToServerPackages=True
    bAlwaysRelevant=True
    RemoteRole=ROLE_SimulatedProxy
}
