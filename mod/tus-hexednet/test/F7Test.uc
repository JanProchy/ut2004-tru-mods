class F7Test extends Mutator config(F7Probe);
var config bool bProbeMovement;
var config bool bProbeBeam;
var config bool bProbeRecord;     // change the map once, for the netcode records of NetRecord
var bool bBeamChecked, bVerdictsChecked;
var int BeamStep;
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

// The Shock beam's share of the player's own statistics: a hit, a lost hit, a miss, and a core that does not count.
function CheckVerdicts(Pawn Shooter, Pawn Target, Weapon Rifle)
{
    local NewNet_ShockBeamFire Beam;
    local NewNet_PRI P;
    local ShockProjectile Core;
    local int i, Health;
    local vector Away;

    Beam = NewNet_ShockBeamFire(Rifle.GetFireMode(0));
    P = class'TRUnet.NewNet_PRI'.static.Find(Shooter.PlayerReplicationInfo);
    if (Beam == None || P == None)
        return;
    Health = Target.Health;
    Target.Health = 1000;
    Away = Shooter.Location + vect(0,0,300);
    for (i = 0; i < 5; ++i)   // the last one: a hit seen on a body, the server gets no target
    {
        Beam.bUseEnhancedNetCode = true;
        Beam.PingDT = 0;
        Beam.bFirstGo = true;
        Beam.bBelievesHit = i < 2 || i == 4;
        Beam.BelievedHitActor = None;
        if (i < 2)
            Beam.BelievedHitActor = Target;
        if (i == 3)
        {
            Core = Shooter.Spawn(class'XWeapons.ShockProjectile', Shooter,, Target.Location - vect(90,0,0));
            Core.Instigator = Shooter;
            Core.SetPhysics(PHYS_None);
            Core.ComboDamage = 0;
            Beam.DoTrace(Core.Location - vect(40,0,0), rot(0,0,0));
        }
        else if (i == 0)
            Beam.DoTrace(Target.Location - vect(60,0,0), rot(0,0,0));
        else
            Beam.DoTrace(Away, rot(16384,0,0));
    }
    Target.Health = Health;
    Beam.bBelievesHit = false;
    Log("F7VERDICT shots" @ P.Shots[1] @ "hits" @ P.Hits[1] @ "unreg" @ P.Unreg[1] @ "other" @ P.Fixed[1] + P.Tolerated[1] + P.Ghosts[1] + P.Revoked[1]
        @ "lightning" @ P.Unreg[0] @ "line" @ P.UnregLine[0] @ "latest" @ P.LastVerdicts[1]);
}

function CheckBeam(Pawn Shooter)
{
    local Controller C;
    local Pawn Target;
    local Weapon Rifle;
    local ShockBeamFire Beam;
    local ShockProjectile Core;
    local int Before;
    local vector HitAt, HitNormal;

    // Later: these beams would change the accuracy the client reads in between
    if (bBeamChecked && !bVerdictsChecked && Steps >= BeamStep + 9 && ChoicePawn(Shooter).Family == 2)
    {
        Rifle = Weapon(Shooter.FindInventoryType(class'TRUnet.NewNet_ShockRifle'));
        for (C=Level.ControllerList; C!=None && Rifle != None; C=C.NextController)
            if (Bot(C) != None && C.Pawn != None && C.Pawn.Health > 0
                && Shooter.PlayerReplicationInfo.Team != C.PlayerReplicationInfo.Team
                && Rifle.Trace(HitAt, HitNormal, C.Pawn.Location, C.Pawn.Location - vect(130,0,0), true) == C.Pawn)
            {
                bVerdictsChecked = true;
                CheckVerdicts(Shooter, C.Pawn, Rifle);
                return;
            }
    }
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
        BeamStep = Steps;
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
    local NetPage Our;
    local float Net[4];
    local int Mode;
    local NetChoice Choice;
    local int Count;
    local Pawn Shooter;

    if (Role == ROLE_Authority && default.bProbeRecord && Level.TimeSeconds > 24)
    {
        default.bProbeRecord = false;   // outlives the map change
        Log("F7RECORD travel");
        class'NetRecord'.static.Write("0123456789abcdef0123456789abcdef", "Legacy", "2026-01-02");
        // A mode picked while dead was not played
        for (C = Level.ControllerList; C != None; C = C.NextController)
            if (C.PlayerReplicationInfo != None && C.PlayerReplicationInfo.PlayerName == "TusTest" && C.Pawn != None)
            {
                C.Pawn.Died(None, class'Suicided', C.Pawn.Location);
                RePRI(C.PlayerReplicationInfo).NetcodeMode = 0;
                Log("F7RECORD dead" @ C.Pawn);
            }
        // Far too many probes: only the burst is answered
        foreach DynamicActors(class'NetChoice', Choice)
            break;
        Choice.ServerProbe(0, 0);
        for (Count = 1; Count < 500; ++Count)
            Choice.ServerProbe(Count, 0);
        Log("F7RECORD probes" @ Choice.ProbeCount);
        StopWatch(false);
        Level.Game.BaseMutator.ServerTraveling("", false);
        StopWatch(true);
        Level.ServerTravel("DM-Rankin?game=TAMv45_Alpha.ReTAM?mutator=TUSNetSelect.MutTUSChoice,F7Probe.F7Test", false);
        return;
    }
    // The id a player has while connected: the record of one who leaves before the map change must have the same
    if (Role == ROLE_Authority && default.bProbeRecord)
        for (C = Level.ControllerList; C != None; C = C.NextController)
            if (PlayerController(C) != None && C.PlayerReplicationInfo != None && C.PlayerReplicationInfo.PlayerName == "LeftTest")
                Log("F7RECORD connected id=" $ PlayerController(C).GetPlayerIDHash() $ " pawn=" $ C.Pawn);
    if(Level.NetMode==NM_Client)
    {
        PC = Level.GetLocalPlayerController();
        if (PC == None || PC.PlayerReplicationInfo == None) return;
        ++Steps;
        if (PC.PlayerReplicationInfo.PlayerName == "LeftTest")
        {
            if (Steps == 10)
                PC.ConsoleCommand("disconnect");
            return;
        }
        if (Steps >= 17)
            CheckStats(PC);
        GUI = GUIController(PC.Player.GUIController);
        Mode = 3;
        if (PC.PlayerReplicationInfo.PlayerName == "HexTest")
            Mode = 4;
        if (PC.PlayerReplicationInfo.PlayerName == "TruTest")
            Mode = 5;
        if (Steps==2 || Steps==8 || Steps==22)
        {
            GUI.CloseAll(true);
            RePlayer(PC).Menu3SPN();
        }
        if (Steps==4 || Steps==12 || Steps==27)
        {
            Page = Menu_Menu3SPN(GUI.ActivePage);
            Tab = Menu_TabNetcode(Page.MenuTabNetcode);
            for (Count = 0; Count < Tab.Controls.Length; ++Count)
                if (NetPage(Tab.Controls[Count]) != None)
                    Our = NetPage(Tab.Controls[Count]);
            if (Our == None)
            {
                Log("F7PAGE missing");
                return;
            }
            Choice = Our.Choice();
            if (Choice.Connection(Net[0], Net[1], Net[2], Net[3]))
                Log("F7NET jitter up" @ Net[0] @ "down" @ Net[1] @ "loss up" @ Net[2] @ "down" @ Net[3] @ "of" @ Choice.Pongs
                    @ "tick" @ 1000 * Choice.ServerTick @ "frame" @ 1000 * Choice.TickTime);
            Log("F7BOX" @ Choice.Offered @ Choice.Resolve() @ Choice.Active());
            if (Steps==4)
                Our.b_Row[Mode].OnClick(Our.b_Row[Mode]);
            if (Steps==27)
                Our.b_Row[1].OnClick(Our.b_Row[1]);
            Log("F7CHANGED" @ Choice.Resolve());
            GUI.CloseAll(false);
        }
        if (Steps == 19)
        {
            GUI.CloseAll(true);
            PC.ConsoleCommand("trunet");
        }
        if (Steps == 20)
            CheckCommand(GUI);
        if (Mode == 5 && PC.Pawn != None && Steps == 12)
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
