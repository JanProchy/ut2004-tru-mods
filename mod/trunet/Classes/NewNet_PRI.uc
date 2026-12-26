/*
UTComp - UT2004 Mutator
Copyright (C) 2004-2005 Aaron Everitt & Jo�l Moffatt

This program is free software; you can redistribute it and/or
modify it under the terms of the GNU General Public License
as published by the Free Software Foundation; either version 2
of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.
*/
class NewNet_PRI extends LinkedReplicationInfo;

var float PredictedPing;
var bool bLocalPlasma; // client, default only: Link and bio shots show a local copy at once (see Pong)
var float PingSendTime;
var bool bPingReceived;
var int numPings;
var TruServerInfo RepInfo;

var float PingTweenTime;

// Hitscan verdicts of this match, shown to the owner by the console command "trunet".
// The index is the weapon: 0 Lightning Gun and Classic Sniper, 1 Shock beam. A host with a second netcode can count
// that one's shots too: the same weapons from GUN_HOST on, under the name HostNetcode.
const GUN_LIGHTNING = 0;
const GUN_SHOCK = 1;
const GUN_HOST = 2;
var int Shots[4], Hits[4], Fixed[4], Tolerated[4], Unreg[4], Ghosts[4], Revoked[4], HeadsLost;
var int Cores[4], Blocked[4];   // Lightning Gun shots that a shock core or another projectile stopped on the shooter's screen
var string LastVerdicts[4];
var string HostNetcode;
// The latest lost hits, a ring: the newest is at (UnregLines - 1) % 5. One entry changes per lost hit.
var string UnregLine[5];
var int UnregLines;

replication
{
    reliable if(Role<Role_Authority)
        Ping;
    reliable if(Role == Role_Authority && bNetOwner)
        Pong;
    reliable if (Role == ROLE_Authority && bNetOwner)
        Shots, Hits, Fixed, Tolerated, Unreg, Ghosts, Revoked, HeadsLost, Cores, Blocked, LastVerdicts, HostNetcode, UnregLine, UnregLines;
}

simulated function PostBeginPlay()
{
    super.PostBeginPlay();

    if(RepInfo == None)
        ForEach DynamicActors(class'TruServerInfo', RepInfo)
            break;

    if(RepInfo != none)
    {
        if(RepInfo.NewNetUpdateFrequency > 0)
        {
            NetUpdateFrequency=RepInfo.NewNetUpdateFrequency;
        }

        if(RepInfo.PingTweenTime > 0)
        {
            PingTweenTime=RepInfo.PingTweenTime;
        }

    }
}

static function NewNet_PRI Find(PlayerReplicationInfo PRI)
{
    local LinkedReplicationInfo L;

    if (PRI == None)
        return None;
    for (L = PRI.CustomReplicationInfo; L != None; L = L.NextReplicationInfo)
        if (NewNet_PRI(L) != None)
            return NewNet_PRI(L);
    return None;
}

// One Shock beam. First is what the first rewind hit, Final what counts after the search. A shot that hit a
// shock core on either side was no shot at a player: left out. So is one at a player who was dead by then: a body
// is the client's own copy, the server gets no target for it (Saw is None) and would count a lost hit.
static function RecordBeam(Pawn Shooter, bool bSaw, Actor Saw, Actor First, Actor Final, bool bTolerated, bool bSawCombo)
{
    local NewNet_PRI Stats;
    local string Res;
    local bool bPlayer, bDead;

    if (Shooter == None || (!bSaw && (bSawCombo || ShockProjectile(Final) != None)))
        return;
    Stats = Find(Shooter.PlayerReplicationInfo);
    if (Stats == None)
        return;
    bPlayer = xPawn(Final) != None || Vehicle(Final) != None;
    if (bSaw && Final != Saw)
        Res = "UNREG";
    else if (bSaw && bTolerated)
        Res = "TOL";
    else if (bSaw && First != Saw)
        Res = "FIX";
    else if (bSaw)
        Res = "HIT";
    else if (bPlayer)
        Res = "GHOST";
    else if (xPawn(First) != None || Vehicle(First) != None)
        Res = "REV";
    else
        Res = "MISS";
    bDead = bSaw && (Saw == None || (Pawn(Saw) != None && Pawn(Saw).Health <= 0));
    Log("TRUNET beam t="$Shooter.Level.TimeSeconds$" pid="$Shooter.PlayerReplicationInfo.PlayerID$" ping="$(4 * Shooter.PlayerReplicationInfo.Ping)
        $" res="$Res$" dead="$int(bDead)$" saw="$Saw$" first="$First$" final="$Final$" name="$Shooter.PlayerReplicationInfo.PlayerName);
    if (!bDead)
        Stats.Record(GUN_SHOCK, Res, false, Shooter, Pawn(Saw));
}

function Record(int Gun, string Res, bool bHeadLost, Pawn Shooter, Pawn Target)
{
    local string S;

    ++Shots[Gun];
    if (Res == "HIT") ++Hits[Gun];
    else if (Res == "FIX") ++Fixed[Gun];
    else if (Res == "TOL") ++Tolerated[Gun];
    else if (Res == "UNREG")
    {
        ++Unreg[Gun];
        S = "t=" $ int(Level.TimeSeconds);
        if (Gun >= GUN_HOST)
            S = S @ HostNetcode;
        if (Gun % GUN_HOST == GUN_SHOCK)
            S = S @ "shock";
        else
            S = S @ "lightning";
        if (Shooter != None && Shooter.PlayerReplicationInfo != None)
            S = S $ " ping=" $ (4 * Shooter.PlayerReplicationInfo.Ping);
        if (Shooter != None && Target != None)
            S = S $ " dist=" $ int(VSize(Target.Location - Shooter.Location)) $ " speed=" $ int(VSize(Target.Velocity));
        else
            S = S $ " target gone";
        UnregLine[UnregLines % ArrayCount(UnregLine)] = S;
        ++UnregLines;
    }
    else if (Res == "GHOST") ++Ghosts[Gun];
    else if (Res == "REV") ++Revoked[Gun];
    else if (Res == "CORE") ++Cores[Gun];
    else if (Res == "BLOCK") ++Blocked[Gun];
    if (bHeadLost)
    {
        ++HeadsLost;
        Res = Res $ "-HS";
    }
    // Newest first, as many whole words as fit into 96 characters.
    S = Res @ LastVerdicts[Gun];
    if (Len(S) > 96)
    {
        S = Left(S, 97);
        while (Right(S, 1) != " ")
            S = Left(S, Len(S) - 1);
        S = Left(S, Len(S) - 1);
    }
    LastVerdicts[Gun] = S;
    NetUpdateTime = Level.TimeSeconds - 1;
}

simulated function Ping()
{
    Pong();
}

simulated function Pong()
{
    bPingReceived = true;
    // Running average: 2/3 old estimate, 1/3 new sample. PingTweenTime is only
    // the time between pings; dividing by it here broke the average when it wasn't 3
    PredictedPing = (2.0*PredictedPing + (Level.TimeSeconds - PingSendTime))/3.0;
    default.predictedping=predictedping;
    numPings++;
    if(NumPings < 8)
        default.PredictedPing = (Level.TimeSeconds - PingSendTime);

    // From 50 ms of ping, and then until it falls below 40: a ping around 50 switched the copies on and off
    // from shot to shot.
    if(numPings == 1)
        default.bLocalPlasma = false; // not what the last server left
    if(default.PredictedPing >= 0.050)
        default.bLocalPlasma = true;
    else if(default.PredictedPing < 0.040)
        default.bLocalPlasma = false;
}

simulated function Tick(float deltatime)
{
    // Clients ping on every player's NewNet_PRI; the server only answers the owner's.
    // Don't gate this on bNetOwner: limiting it to the local player's copy (2026-11-12)
    // broke projectile prediction. Servers never ping, so they stop ticking this.
    if(Level.NetMode != NM_Client)
    {
        Disable('Tick');
        return;
    }
    super.Tick(deltatime);
    if(bPingReceived && Level.TimeSeconds > PingSendTime + PingTweenTime)
    {
        PingSendTime = Level.TimeSeconds;
        bPingReceived = false;
        Ping();
    }
}

defaultproperties
{
     bPingReceived=True
     NetUpdateFrequency=1.000000
     NetPriority=5.000000
     PingTweenTime=3.0
}
