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

// Lightning Gun verdicts of this match, shown to the owner by the console command "trunet".
var int Shots, Hits, Fixed, Tolerated, Unreg, Ghosts, Revoked, HeadsLost;
var string LastVerdicts;

replication
{
    reliable if(Role<Role_Authority)
        Ping;
    reliable if(Role == Role_Authority && bNetOwner)
        Pong;
    reliable if (Role == ROLE_Authority && bNetOwner)
        Shots, Hits, Fixed, Tolerated, Unreg, Ghosts, Revoked, HeadsLost, LastVerdicts;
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

function Record(string Res, bool bHeadLost)
{
    ++Shots;
    if (Res == "HIT") ++Hits;
    else if (Res == "FIX") ++Fixed;
    else if (Res == "TOL") ++Tolerated;
    else if (Res == "UNREG") ++Unreg;
    else if (Res == "GHOST") ++Ghosts;
    else if (Res == "REV") ++Revoked;
    if (bHeadLost)
    {
        ++HeadsLost;
        Res = Res $ "-HS";
    }
    // Newest first, the last twelve.
    LastVerdicts = Left(Res @ LastVerdicts, 96);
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
