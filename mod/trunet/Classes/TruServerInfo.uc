// Server settings the clients need. A host (UTComp) copies its own configuration in.
class TruServerInfo extends ReplicationInfo;

var int NewNetUpdateFrequency;
var float PingTweenTime;
var bool bAllowColorWeapons;
var int VehicleHealScore, NodeHealBonusPct;
var bool bNodeHealBonusForLockedNodes, bNodeHealBonusForConstructor;

replication
{
    reliable if (Role == ROLE_Authority)
        NewNetUpdateFrequency, PingTweenTime, bAllowColorWeapons, VehicleHealScore, NodeHealBonusPct,
        bNodeHealBonusForLockedNodes, bNodeHealBonusForConstructor;
}

static simulated function TruServerInfo Find(Actor A)
{
    local TruServerInfo Info;

    if (A != None)
        foreach A.DynamicActors(class'TruServerInfo', Info)
            return Info;
    return None;
}

defaultproperties
{
    NewNetUpdateFrequency=1
    bAllowColorWeapons=True
    PingTweenTime=3.0
    VehicleHealScore=200
    NodeHealBonusPct=60
}
