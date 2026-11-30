// iTAM: Team ArenaMaster with instagib and lives. Every player gets LivesPerRound lives per round;
// a death that leaves lives respawns the player after RespawnDelay seconds with RespawnProtection
// seconds of spawn protection, at a spot near the own team and away from (and out of sight of) the
// enemy. The last death is the usual TAM elimination. Adrenaline and Necro are off, kills score 1,
// and nothing is written to the persistent player stats (TAM ranks and Elo stay TAM only).
class iTeamArenaMaster extends TeamArenaMaster
    config;

var config int   LivesPerRound;          // lives per player per round (1 = plain instagib TAM)
var config float RespawnDelay;           // seconds from a death to the respawn
var config float RespawnProtection;      // seconds of spawn protection after a respawn (ends on firing)
var config bool  bSuddenDeathOvertime;   // in overtime a death is final, so overtime ends the round
var config bool  bDebugLog;              // extra log lines (respawn spots, protection, round ends), URL ?iTAMDebug=1

struct PendingRespawn
{
    var Controller C;
    var float Time;
};
var array<PendingRespawn> Pending;

struct SpawnShield
{
    var Misc_Pawn P;
    var float Until;
    var float Start;
};
var array<SpawnShield> Shields;

var array<iTAM_Lives> LivesList;

var Controller ChangedTeam;  // the last player to switch sides with a pawn, and when: PlayerController.ServerChangeTeam
var float ChangedTeamTime;   // kills the pawn right after ChangeTeam returns, and that death is final
var Controller LosingLife;   // during Super.Killed: the player whose death only costs a life
var bool bLifeRespawn;       // during RestartPlayer for a respawn: RatePlayerStart picks a respawn spot
var NavigationPoint FoundStart;          // the spot FindPlayerStart picked during the current RestartPlayer
var array<NavigationPoint> BadStarts;    // spots where the pawn did not fit (Spawn failed), not picked again on this map

event InitGame(string Options, out string Error)
{
    local string InOpt;

    Super.InitGame(Options, Error);

    InOpt = ParseOption(Options, "Lives");
    if(InOpt != "")
        LivesPerRound = int(InOpt);
    LivesPerRound = Clamp(LivesPerRound, 1, 99);

    InOpt = ParseOption(Options, "iTAMDebug");
    if(InOpt != "")
        bDebugLog = bool(InOpt);

    bDisableNecro = true;
    bDisableNecroMessage = true;
    PickupMode = 0;

    // TAM ranks and Elo are not mixed with instagib kills
    DisablePersistentStatsForMatch = true;

    // the lives counter is drawn on the clients
    AddToPackageMap();
}

function InitGameReplicationInfo()
{
    Super.InitGameReplicationInfo();

    Misc_BaseGRI(GameReplicationInfo).bDisableNecro = true;
    Misc_BaseGRI(GameReplicationInfo).bDisableNecroMessage = true;
}

function GetServerDetails(out ServerResponseLine ServerState)
{
    Super.GetServerDetails(ServerState);

    AddServerDetail(ServerState, "Instagib", true);
    AddServerDetail(ServerState, "Lives", LivesPerRound);
}

static function FillPlayInfo(PlayInfo PI)
{
    Super.FillPlayInfo(PI);

    PI.AddSetting("3SPN", "LivesPerRound", "iTAM Lives Per Round", 0, 113, "Text", "2;1:99");
    PI.AddSetting("3SPN", "RespawnDelay", "iTAM Respawn Delay", 0, 114, "Text", "4;0.0:10.0");
    PI.AddSetting("3SPN", "RespawnProtection", "iTAM Respawn Protection", 0, 115, "Text", "4;0.0:10.0");
    PI.AddSetting("3SPN", "bSuddenDeathOvertime", "iTAM Sudden Death Overtime", 0, 116, "Check");
}

static event string GetDescriptionText(string PropName)
{
    switch(PropName)
    {
        case "LivesPerRound":        return "Lives each player has per round.";
        case "RespawnDelay":         return "Seconds from a death to the respawn.";
        case "RespawnProtection":    return "Seconds of spawn protection after a respawn (ends when the player fires).";
        case "bSuddenDeathOvertime": return "In overtime a death is final.";
    }

    return Super.GetDescriptionText(PropName);
}

/* lives */

function iTAM_Lives GetLives(Controller C, optional bool bCreate)
{
    local int i;
    local iTAM_Lives L;

    if(C == None || C.PlayerReplicationInfo == None)
        return None;

    for(i = LivesList.Length - 1; i >= 0; i--)
    {
        if(LivesList[i] == None || LivesList[i].PRI == None)
        {
            if(LivesList[i] != None)
                LivesList[i].Destroy();
            LivesList.Remove(i, 1);
        }
        else if(LivesList[i].PRI == C.PlayerReplicationInfo)
            return LivesList[i];
    }

    if(!bCreate)
        return None;

    L = Spawn(class'iTAM_Lives', C);
    L.PRI = C.PlayerReplicationInfo;
    L.MaxLives = LivesPerRound;
    LivesList[LivesList.Length] = L;
    return L;
}

function bool LosesOnlyALife(Controller C, iTAM_Lives L)
{
    return L != None && L.Lives > 1
        && C.PlayerReplicationInfo != None && !C.PlayerReplicationInfo.bOnlySpectator && C.GetTeamNum() != 255
        && !(C == ChangedTeam && Level.TimeSeconds == ChangedTeamTime)
        && !bRespawning && !bEndOfRound && EndOfRoundTime == 0 && !InWarmup()
        && !(bRoundOT && bSuddenDeathOvertime);
}

function Killed(Controller Killer, Controller Killed, Pawn KilledPawn, class<DamageType> DamageType)
{
    local iTAM_Lives L;

    L = GetLives(Killed);
    if(bDebugLog && Killed != None && Killed.PlayerReplicationInfo != None)
        DebugDeath(Killer, Killed, KilledPawn, DamageType, L);
    if(Killed != None && LosesOnlyALife(Killed, L))
    {
        L.SetLives(L.Lives - 1);
        Pending.Length = Pending.Length + 1;
        Pending[Pending.Length - 1].C = Killed;
        Pending[Pending.Length - 1].Time = Level.TimeSeconds + RespawnDelay;

        // With bRespawning set, Team_GameBase.Killed keeps the player in the round instead of
        // marking them out; its RestartPlayer call waits in RestartPlayer below until Tick.
        LosingLife = Killed;
        bRespawning = true;
        Super.Killed(Killer, Killed, KilledPawn, DamageType);
        bRespawning = false;
        LosingLife = None;

        if(PlayerController(Killed) != None)
            PlayerController(Killed).ReceiveLocalizedMessage(class'iTAM_Message', L.Lives);
        Log(Killed.PlayerReplicationInfo.PlayerName@"lost a life,"@L.Lives@"left", 'iTAM');
        return;
    }

    Super.Killed(Killer, Killed, KilledPawn, DamageType);

    if(L != None && Killed.PlayerReplicationInfo != None && Killed.PlayerReplicationInfo.bOutOfLives)
    {
        L.SetLives(0);
        Log(Killed.PlayerReplicationInfo.PlayerName@"is out", 'iTAM');
    }
}

function bool ChangeTeam(Controller Other, int Num, bool bNewTeam)
{
    local bool bChanged;

    // switching sides mid-round puts the player out for the round, as in TAM, instead of
    // costing one life and carrying the rest over to the other team
    bChanged = Super.ChangeTeam(Other, Num, bNewTeam);
    if(bChanged && Other != None && Other.Pawn != None)
    {
        ChangedTeam = Other;
        ChangedTeamTime = Level.TimeSeconds;
    }
    return bChanged;
}

function ScoreKill(Controller Killer, Controller Other)
{
    if(Other != None && Other == LosingLife && Other.PlayerReplicationInfo != None)
    {
        // DeathMatch.ScoreKill counts the death against MaxLives (1 in TAM), would mark the player
        // out and end the round in CheckScore
        Other.PlayerReplicationInfo.NumLives = -MaxLives;
        Super.ScoreKill(Killer, Other);
        Other.PlayerReplicationInfo.NumLives = 1;
        Other.PlayerReplicationInfo.bOutOfLives = false;
        return;
    }

    Super.ScoreKill(Killer, Other);
}

function NotifyKilled(Controller Killer, Controller Other, Pawn OtherPawn)
{
    // no "player is out" message for a death that only costs a life
    if(Other != None && Other == LosingLife)
        Super(TeamGame).NotifyKilled(Killer, Other, OtherPawn);
    else
        Super.NotifyKilled(Killer, Other, OtherPawn);
}

function RestartPlayer(Controller C)
{
    local int i, Tries;
    local bool bRespawn;
    local iTAM_Lives L;

    if(C == None)
        return;

    for(i = 0; i < Pending.Length; i++)
    {
        if(Pending[i].C != C)
            continue;
        if(Level.TimeSeconds < Pending[i].Time)
            return;     // too early (forced respawn, fire pressed while dead), Tick respawns on time
        Pending.Remove(i, 1);
        bRespawn = true;
        break;
    }

    C.bAdrenalineEnabled = false;
    C.Adrenaline = 0;

    // GameInfo.RestartPlayer leaves the player dead when the pawn does not fit at the picked spot
    // (DM-Deck17-FPS PathNode534-536 never fit): drop the spot for this map and pick another one
    bLifeRespawn = bRespawn;
    for(Tries = 0; Tries < 4; Tries++)
    {
        FoundStart = None;
        Super.RestartPlayer(C);
        if(C == None || C.bDeleteMe || C.Pawn != None || FoundStart == None)
            break;
        BadStarts[BadStarts.Length] = FoundStart;
        Log("no room for a pawn at"@FoundStart$", not used again on this map", 'iTAM');
    }
    bLifeRespawn = false;
    FoundStart = None;

    if(C == None || C.bDeleteMe)
        return;     // a bot over the bot count is destroyed instead

    if(bRespawn && C.Pawn == None && C.PlayerReplicationInfo != None)
    {
        // still nowhere to spawn: Tick tries again shortly instead of the life being lost
        Pending.Length = Pending.Length + 1;
        Pending[Pending.Length - 1].C = C;
        Pending[Pending.Length - 1].Time = Level.TimeSeconds + 0.5;
        Log(C.PlayerReplicationInfo.PlayerName@"could not respawn, trying again", 'iTAM');
        return;
    }

    if(bRespawn)
    {
        ProtectRespawned(Misc_Pawn(C.Pawn));
        if(C.Pawn != None)
            Log(C.PlayerReplicationInfo.PlayerName@"respawned at"@C.StartSpot, 'iTAM');
        if(bDebugLog && C.Pawn != None)
            DebugSpot(C);
        return;
    }

    // a fresh spawn in the round (round start, joining while players still spawn) gets all lives
    L = GetLives(C, C.Pawn != None);
    if(L != None && L.Lives == 0 && C.Pawn != None)
        L.SetLives(LivesPerRound);
}

function StartNewRound()
{
    local Controller C;
    local iTAM_Lives L;
    local int OldRound;

    OldRound = CurrentRound;
    Super.StartNewRound();
    if(CurrentRound == OldRound)
        return;     // not started (warmup countdown)

    Pending.Length = 0;
    Shields.Length = 0;

    for(C = Level.ControllerList; C != None; C = C.NextController)
    {
        if(C.PlayerReplicationInfo == None || C.PlayerReplicationInfo.bOnlySpectator)
            continue;
        L = GetLives(C, true);
        L.MaxLives = LivesPerRound;
        L.SetLives(LivesPerRound);
    }
    Log("round"@CurrentRound$":"@LivesPerRound@"lives each", 'iTAM');
}

function ProtectRespawned(Misc_Pawn P)
{
    if(P == None)
        return;

    // Misc_Pawn counts its protection down in whole seconds from the game timer; this one ends
    // at Until in Tick, or earlier when the player fires (Misc_Pawn.DeactivateSpawnProtection)
    P.SpawnProtectionTimer = 0;
    if(RespawnProtection <= 0)
    {
        P.DeactivateSpawnProtection();
        return;
    }

    P.SpawnProtectionEnabled = true;
    Shields.Length = Shields.Length + 1;
    Shields[Shields.Length - 1].P = P;
    Shields[Shields.Length - 1].Until = Level.TimeSeconds + RespawnProtection;
    Shields[Shields.Length - 1].Start = Level.TimeSeconds;
}

event Tick(float DeltaTime)
{
    local int i;
    local Controller C;

    Super.Tick(DeltaTime);

    for(i = Shields.Length - 1; i >= 0; i--)
    {
        if(Shields[i].P == None || Shields[i].P.bDeleteMe)
            Shields.Remove(i, 1);
        else if(!Shields[i].P.SpawnProtectionEnabled)
        {
            if(bDebugLog)
                Log("debug: protection of"@PawnName(Shields[i].P)@"ended early after"@(Level.TimeSeconds - Shields[i].Start)@"s (fired)", 'iTAM');
            Shields.Remove(i, 1);
        }
        else if(Level.TimeSeconds >= Shields[i].Until)
        {
            if(Shields[i].P.SpawnProtectionEnabled)
            {
                // a timer value other than the default makes Misc_Pawn announce the end
                Shields[i].P.SpawnProtectionTimer = 1;
                Shields[i].P.DeactivateSpawnProtection();
                if(bDebugLog)
                    Log("debug: protection of"@PawnName(Shields[i].P)@"ended after"@(Level.TimeSeconds - Shields[i].Start)@"s", 'iTAM');
            }
            Shields.Remove(i, 1);
        }
    }

    for(i = Pending.Length - 1; i >= 0; i--)
    {
        if(Level.TimeSeconds < Pending[i].Time)
            continue;

        C = Pending[i].C;
        if(C == None || C.Pawn != None || C.PlayerReplicationInfo == None || C.PlayerReplicationInfo.bOnlySpectator
            || C.PlayerReplicationInfo.bOutOfLives || C.GetTeamNum() == 255 || bEndOfRound || EndOfRoundTime > 0)
        {
            Pending.Remove(i, 1);
            continue;
        }

        RestartPlayer(C);     // removes the entry
    }
}

/* debug checks (bDebugLog) */

function string PawnName(Pawn P)
{
    if(P != None && P.PlayerReplicationInfo != None)
        return P.PlayerReplicationInfo.PlayerName;
    return string(P);
}

function DebugSpot(Controller C)
{
    local Controller O;
    local int Seen, Spots, Open;
    local float Dist, NearestEnemy, NearestMate;
    local vector Eye;
    local NavigationPoint N;

    NearestEnemy = 100000;
    NearestMate = 100000;
    for(O = Level.ControllerList; O != None; O = O.NextController)
    {
        if(O == C || !O.bIsPlayer || O.Pawn == None || O.Pawn.Health <= 0)
            continue;
        Dist = VSize(O.Pawn.Location - C.Pawn.Location);
        if(O.GetTeamNum() == C.GetTeamNum())
            NearestMate = FMin(NearestMate, Dist);
        else
        {
            NearestEnemy = FMin(NearestEnemy, Dist);
            Eye = O.Pawn.Location;
            Eye.Z += O.Pawn.BaseEyeHeight;
            if(FastTrace(C.StartSpot.Location, Eye))
                Seen++;
        }
    }

    // how many candidate spots were out of every enemy's sight
    for(N = Level.NavigationPointList; N != None; N = N.NextNavigationPoint)
    {
        if(N == C.StartSpot || N.PhysicsVolume.bWaterVolume)
            continue;
        if(!((N.IsA('PathNode') && bSpawnAtPathNodes) || (N.IsA('JumpSpot') && bSpawnatJumpSpots) || N.IsA('PlayerStart')))
            continue;
        Spots++;
        if(EnemiesSeeing(N, C) == 0)
            Open++;
    }

    Log("debug: spot for"@C.PlayerReplicationInfo.PlayerName$": seen by"@Seen@"enemies, nearest enemy"@int(NearestEnemy)
        $", nearest mate"@int(NearestMate)$", unseen spots"@Open$"/"$Spots, 'iTAM');
    if(Seen > 0 && Open > 0)
        Log("debug: VIOLATION spawned in enemy sight although"@Open@"unseen spots existed", 'iTAM');
}

function int EnemiesSeeing(NavigationPoint N, Controller C)
{
    local Controller O;
    local vector Eye;
    local int Seen;

    for(O = Level.ControllerList; O != None; O = O.NextController)
    {
        if(O == C || !O.bIsPlayer || O.Pawn == None || O.Pawn.Health <= 0 || O.GetTeamNum() == C.GetTeamNum())
            continue;
        Eye = O.Pawn.Location;
        Eye.Z += O.Pawn.BaseEyeHeight;
        if(FastTrace(N.Location, Eye))
            Seen++;
    }
    return Seen;
}

function DebugDeath(Controller Killer, Controller Killed, Pawn KilledPawn, class<DamageType> DamageType, iTAM_Lives L)
{
    local string KillerName;

    KillerName = "nobody";
    if(Killer != None && Killer.PlayerReplicationInfo != None)
        KillerName = Killer.PlayerReplicationInfo.PlayerName;

    if(Misc_Pawn(KilledPawn) != None && Misc_Pawn(KilledPawn).SpawnProtectionEnabled && Killer != None && Killer != Killed)
        Log("debug: VIOLATION"@Killed.PlayerReplicationInfo.PlayerName@"killed by"@KillerName@"while protected ("$DamageType$")", 'iTAM');

    if(bRoundOT && L != None)
        Log("debug: overtime death of"@Killed.PlayerReplicationInfo.PlayerName@"with"@L.Lives@"lives, final ="@!LosesOnlyALife(Killed, L), 'iTAM');
}

function EndRound(PlayerReplicationInfo Scorer)
{
    local Controller C;
    local iTAM_Lives L;
    local int t, i, Alive[2], Waiting[2], Lives[2];
    local string Winner;

    if(bDebugLog)
    {
        for(C = Level.ControllerList; C != None; C = C.NextController)
        {
            t = C.GetTeamNum();
            if(t > 1 || C.PlayerReplicationInfo == None || C.PlayerReplicationInfo.bOnlySpectator)
                continue;
            if(C.Pawn != None && C.Pawn.Health > 0)
                Alive[t]++;
            for(i = 0; i < Pending.Length; i++)
                if(Pending[i].C == C)
                    Waiting[t]++;
            L = GetLives(C);
            if(L != None)
                Lives[t] += L.Lives;
        }
        Winner = "tie";
        if(Scorer != None && Scorer.Team != None)
            Winner = string(Scorer.Team.TeamIndex);
        Log("debug: round"@CurrentRound@"ends, winner team"@Winner$", OT"@bRoundOT$": red alive"@Alive[0]@"waiting"@Waiting[0]@"lives"@Lives[0]
            $" | blue alive"@Alive[1]@"waiting"@Waiting[1]@"lives"@Lives[1], 'iTAM');
        if((Alive[0] + Waiting[0] > 0) && (Alive[1] + Waiting[1] > 0))
            Log("debug: VIOLATION round ended with both teams still in", 'iTAM');
    }

    Super.EndRound(Scorer);
}

/* respawn spot: near the own team, away from and out of sight of the enemy */

function NavigationPoint FindPlayerStart(Controller Player, optional byte InTeam, optional string incomingName)
{
    FoundStart = Super.FindPlayerStart(Player, InTeam, incomingName);
    return FoundStart;
}

function bool IsBadStart(NavigationPoint N)
{
    local int i;

    for(i = 0; i < BadStarts.Length; i++)
        if(BadStarts[i] == N)
            return true;
    return false;
}

function float RatePlayerStart(NavigationPoint N, byte Team, Controller Player)
{
    if(BadStarts.Length > 0 && IsBadStart(N))
        return -10000000;
    if(!bLifeRespawn)
        return Super.RatePlayerStart(N, Team, Player);

    return RateRespawnStart(N, Player);
}

function float RateRespawnStart(NavigationPoint N, Controller Player)
{
    local Controller C;
    local float Score, Dist, NearestEnemy, NearestMate;
    local vector Eye;

    if(N == None || N.PhysicsVolume.bWaterVolume || Player == None)
        return -10000000;

    Score = 10000000.0;      // high enough that spots seen by many enemies still rank by distance
    NearestEnemy = 3000.0;      // caps: beyond these distances it makes no difference
    NearestMate = 4000.0;

    for(C = Level.ControllerList; C != None; C = C.NextController)
    {
        if(C == Player || !C.bIsPlayer || C.Pawn == None || C.Pawn.Health <= 0)
            continue;

        Dist = VSize(C.Pawn.Location - N.Location);
        if(Dist < C.Pawn.CollisionRadius + C.Pawn.CollisionHeight)
            return 0.0;     // occupied

        if(C.GetTeamNum() == Player.GetTeamNum())
            NearestMate = FMin(NearestMate, Dist);
        else
        {
            NearestEnemy = FMin(NearestEnemy, Dist);
            Eye = C.Pawn.Location;
            Eye.Z += C.Pawn.BaseEyeHeight;
            if(FastTrace(N.Location, Eye))
                Score -= 200000.0;    // an enemy sees the spot: more than the distances can make up, so only if nothing else is left
        }
    }

    Score += 15.0 * NearestEnemy - 10.0 * NearestMate + 500.0 * FRand();
    return FMax(Score, 5.0);
}

/* instagib loadout */

function AddDefaultInventory(Pawn P)
{
    local int i;

    // no shield gun / assault rifle
    if(UnrealPawn(P) != None)
        for(i = 0; i < 16; i++)
        {
            UnrealPawn(P).RequiredEquipment[i] = "";
            UnrealPawn(P).SelectedEquipment[i] = 0;
        }

    Super.AddDefaultInventory(P);
}

function AddGameSpecificInventory(Pawn P)
{
    // skips Team_GameBase, which gives the TAM loadout
    Super(TeamGame).AddGameSpecificInventory(P);

    if(P == None || P.Controller == None || P.Controller.PlayerReplicationInfo == None)
        return;

    if(MutTAM != None && MutTAM.bEnhancedNetCodeEnabledAtStartOfMap)
        P.GiveWeapon(string(class'NewNet_SuperShockRifle'));
    else
        P.GiveWeapon(string(class'UTComp_SuperShockRifle'));
}

defaultproperties
{
     LivesPerRound=5
     RespawnDelay=1.000000
     RespawnProtection=2.000000
     bSuddenDeathOvertime=True
     FriendlyFireScale=0.000000
     bDisableNecro=True
     bDisableNecroMessage=True
     PickupMode=0
     MapListType="TRUiTAM.iTAM_MapList"
     GameName="Instagib Team ArenaMaster"
     Acronym="iTAM"
     Description="Team ArenaMaster with instagib: every player has lives per round and respawns until they run out. The last team with players left wins the round."
}
