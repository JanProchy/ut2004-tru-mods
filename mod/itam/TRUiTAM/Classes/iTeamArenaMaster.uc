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
};
var array<SpawnShield> Shields;

var array<iTAM_Lives> LivesList;

var Controller LosingLife;   // during Super.Killed: the player whose death only costs a life
var bool bLifeRespawn;       // during RestartPlayer for a respawn: RatePlayerStart picks a respawn spot

event InitGame(string Options, out string Error)
{
    local string InOpt;

    Super.InitGame(Options, Error);

    InOpt = ParseOption(Options, "Lives");
    if(InOpt != "")
        LivesPerRound = int(InOpt);
    LivesPerRound = Clamp(LivesPerRound, 1, 99);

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
        && !bRespawning && !bEndOfRound && EndOfRoundTime == 0 && !InWarmup()
        && !(bRoundOT && bSuddenDeathOvertime);
}

function Killed(Controller Killer, Controller Killed, Pawn KilledPawn, class<DamageType> DamageType)
{
    local iTAM_Lives L;

    L = GetLives(Killed);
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
    local int i;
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

    bLifeRespawn = bRespawn;
    Super.RestartPlayer(C);
    bLifeRespawn = false;

    if(C == None || C.bDeleteMe)
        return;     // a bot over the bot count is destroyed instead

    if(bRespawn)
    {
        ProtectRespawned(Misc_Pawn(C.Pawn));
        if(C.Pawn != None)
            Log(C.PlayerReplicationInfo.PlayerName@"respawned at"@C.StartSpot, 'iTAM');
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

    Pending.Length = 0;
    Shields.Length = 0;

    Super.StartNewRound();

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
        else if(Level.TimeSeconds >= Shields[i].Until)
        {
            if(Shields[i].P.SpawnProtectionEnabled)
            {
                // a timer value other than the default makes Misc_Pawn announce the end
                Shields[i].P.SpawnProtectionTimer = 1;
                Shields[i].P.DeactivateSpawnProtection();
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

/* respawn spot: near the own team, away from and out of sight of the enemy */

function float RatePlayerStart(NavigationPoint N, byte Team, Controller Player)
{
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

    Score = 1000000.0;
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
                Score -= 60000.0;     // an enemy sees the spot: only if nothing else is left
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
