// Server settings the clients need. A host (UTComp) copies its own configuration in.
class TruServerInfo extends ReplicationInfo;

var int NewNetUpdateFrequency;
var float PingTweenTime;
var bool bAllowColorWeapons;
var int VehicleHealScore, NodeHealBonusPct;
var bool bNodeHealBonusForLockedNodes, bNodeHealBonusForConstructor;
// UTComp V35, off by default: they change what a player sees or how far the server trusts a client.
// bClientLinkBeamHits (LINK-AIM): the client sends each Link beam hit with its own aim and eye position.
// bLocalLinkBeam: the shooter's own Link beam is drawn from the press to the release, not a round trip late.
// bHideComboedCore (COMBO-HIDE): the shooter's own core disappears when the beam hits it, not a round trip later.
var bool bClientLinkBeamHits, bLocalLinkBeam, bHideComboedCore;

replication
{
    reliable if (Role == ROLE_Authority)
        NewNetUpdateFrequency, PingTweenTime, bAllowColorWeapons, VehicleHealScore, NodeHealBonusPct,
        bNodeHealBonusForLockedNodes, bNodeHealBonusForConstructor, bClientLinkBeamHits, bLocalLinkBeam, bHideComboedCore;
}

static simulated function TruServerInfo Find(Actor A)
{
    local TruServerInfo Info;

    if (A != None)
        foreach A.DynamicActors(class'TruServerInfo', Info)
            return Info;
    return None;
}

static simulated function bool LinkHits(Actor A)
{
    local TruServerInfo Info;

    Info = Find(A);
    return Info != None && Info.bClientLinkBeamHits;
}

static simulated function bool LocalLinkBeam(Actor A)
{
    local TruServerInfo Info;

    Info = Find(A);
    return Info != None && Info.bLocalLinkBeam;
}

static simulated function bool HideComboedCore(Actor A)
{
    local TruServerInfo Info;

    Info = Find(A);
    return Info != None && Info.bHideComboedCore;
}

defaultproperties
{
    NewNetUpdateFrequency=1
    bAllowColorWeapons=True
    PingTweenTime=3.0
    VehicleHealScore=200
    NodeHealBonusPct=60
}
