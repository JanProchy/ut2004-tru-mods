class ProbePlayer extends ChoicePlayer;

var bool bReportedMove;
var bool bWalk;
var bool bTesting;
var bool bReportedClient, bInTamMove, bReportedTam;
var int PairedMoves;

function ExerciseMove(Pawn Shooter)
{
    local ChoicePawn Target;
    local RocketProj Rocket;
    local ProbeRocket Controlled;
    local int Before;
    local vector Expected;

    Target = ChoicePawn(Pawn);
    if (Target == None || Shooter == None || AcknowledgedPawn != Pawn || bTesting)
        return;
    bTesting = true;
    PairedMoves = 0;
    ServerMove(CurrentTimeStamp + 0.05, vect(0,0,0), Location, false, false,
        bJumpStatus, false, DCLICK_None, 0, 0, 10, 0);
    Log("F7PAIR" @ PairedMoves);
    if (Target.Health <= 0)
        return;
    Controlled = Shooter.Spawn(class'ProbeRocket', Shooter,, Target.Location +
        vect(1,0,0) * (Target.CollisionRadius + class'ProbeRocket'.default.CollisionRadius + 3));
    if (Controlled == None)
        return;
    Controlled.Target = Target;
    Controlled.Instigator = Shooter;
    Controlled.SetPhysics(PHYS_None);
    Controlled.Velocity = vect(0,0,0);
    Target.Velocity = vect(350,0,0);
    ServerMove(CurrentTimeStamp + 0.04, vect(20000,0,0), Target.Location, false, false,
        bJumpStatus, false, DCLICK_None, 0, 0);
    if (Controlled != None && !Controlled.bDeleteMe)
        Controlled.Destroy();

    Controlled = Shooter.Spawn(class'ProbeRocket', Shooter,, Target.Location - vect(55,0,20));
    if (Controlled == None)
        return;
    Controlled.Target = Target;
    Controlled.Instigator = Shooter;
    Target.BeginOwnMove();
    Controlled.ProcessTouch(Target, Controlled.Location);
    Target.AddVelocity(vect(-100,0,0));
    Expected = Target.Velocity;
    Target.EndOwnMove();
    if (VSize(Target.Velocity - Expected) < 0.1 && VSize(Target.OwnMovePush) > 0)
        Log("F7PUSH mixed retained once");

    Target.BeginOwnMove();
    Target.AddVelocity(vect(0,0,120));
    if (Target.OwnMovePush == vect(0,0,0))
        Log("F7PUSH unrelated ignored");
    Target.EndOwnMove();

    Rocket = Shooter.Spawn(class'TRUnet.NewNet_RocketProj', Shooter,, Target.Location - vect(55,0,20));
    if (Rocket == None)
    {
        Log("F7PUSH failed rocket spawn");
        return;
    }
    Rocket.Instigator = Shooter;
    Rocket.Damage = 40;
    Before = Target.Health;
    Target.BeginOwnMove();
    Rocket.ProcessTouch(Target, Rocket.Location);
    Target.EndOwnMove();
    if (Target.Health < Before && Target.Health > 0 && Target.Selector.History.ProjectileContacts == 0)
        Log("F7PUSH rocket damaged target");

    Controlled = Shooter.Spawn(class'ProbeRocket', Shooter,, Target.Location - vect(55,0,20));
    if (Controlled == None)
        return;
    Controlled.Target = Target;
    Controlled.Instigator = Shooter;
    Target.BeginOwnMove();
    Controlled.ProcessTouch(Target, Controlled.Location);
    if (VSize(Target.OwnMovePush - vect(140,0,50)) < 0.1)
    {
        Target.SetPhysics(PHYS_Falling);
        Target.Velocity = Target.OwnMoveOldVelocity;
        Target.EndOwnMove();
        if (VSize(Target.Velocity - Target.OwnMoveOldVelocity - Target.OwnMovePush) < 0.1)
            Log("F7PUSH rocket restored");
    }
    else
        Target.EndOwnMove();
}

// TAM's clients send their moves with this function, not with ServerMove.
function UTComp_ServerMove(float TimeStamp, vector InAccel, vector ClientLoc, bool NewbRun, bool NewbDuck,
    bool NewbJumpStatus, bool NewbDoubleJump, eDoubleClickDir DoubleClickMove, byte ClientRoll, int View,
    optional byte OldTimeDelta, optional int OldAccel)
{
    if (!bReportedTam)
        Log("F7MOVE tam path" @ Pawn);
    bReportedTam = true;
    bInTamMove = true;
    Super.UTComp_ServerMove(TimeStamp, InAccel, ClientLoc, NewbRun, NewbDuck, NewbJumpStatus, NewbDoubleJump,
        DoubleClickMove, ClientRoll, View, OldTimeDelta, OldAccel);
    bInTamMove = false;
}

function HandleWalking()
{
    if (Role == ROLE_Authority && ChoicePawn(Pawn) != None)
        bWalk = ChoicePawn(Pawn).bInOwnMove;
    Super.HandleWalking();
}

function EndOwnMove()
{
    local ChoicePawn Target;
    local vector Before;
    Target = ChoicePawn(Pawn);
    if (Target != None)
        Before = Target.Velocity;
    Super.EndOwnMove();
    if (Target != None && bTesting && Target.OwnMovePush.X > 139)
    {
        Log("F7IMPACT" @ Target.OwnMoveOldVelocity @ Before @ Target.Velocity);
        if (Target.Velocity.X - Target.OwnMoveOldVelocity.X > 70
            && Target.Velocity.X - Target.OwnMoveOldVelocity.X < 210)
            Log("F7PUSH collision once");
    }
    // A move the real client sent through TAM's own move function (RePlayer.UTComp_ServerMove)
    if (bInTamMove && !bReportedClient && Target != None)
    {
        bReportedClient = true;
        Log("F7MOVE client path" @ Pawn);
    }
    if (bWalk && ChoicePawn(Pawn) != None && !ChoicePawn(Pawn).bInOwnMove)
    {
        ++PairedMoves;
        if (!bReportedMove)
            Log("F7MOVE balanced" @ Pawn);
        bReportedMove = true;
    }
    bWalk = false;
}
