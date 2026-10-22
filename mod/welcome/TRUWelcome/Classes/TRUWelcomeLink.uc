// Replicated only to its owner. On the client it attaches the welcome interaction once.
class TRUWelcomeLink extends Info;

simulated function PostNetBeginPlay()
{
    local PlayerController PC;
    local int i;

    Super.PostNetBeginPlay();
    if (Level.NetMode == NM_DedicatedServer)
        return;
    PC = Level.GetLocalPlayerController();
    if (PC == None || PC.Player == None || PC.Player.InteractionMaster == None)
        return;
    for (i = 0; i < PC.Player.LocalInteractions.Length; i++)
        if (PC.Player.LocalInteractions[i] != None && PC.Player.LocalInteractions[i].Class == class'TRUWelcomeInteraction')
            return;
    PC.Player.InteractionMaster.AddInteraction(string(class'TRUWelcomeInteraction'), PC.Player);
}

defaultproperties
{
    RemoteRole=ROLE_SimulatedProxy
    bOnlyRelevantToOwner=True
    bAlwaysRelevant=False
    bSkipActorPropertyReplication=True
    NetUpdateFrequency=1
    LifeSpan=20
}
