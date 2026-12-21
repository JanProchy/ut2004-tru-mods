// Client side: gives every game type the console command "trunet".
class TruInteraction extends Interaction;

exec function TRUnet()
{
    if (ViewportOwner != None && ViewportOwner.Actor != None)
        ViewportOwner.Actor.ClientOpenMenu(string(class'TruMenuPage'));
}

event NotifyLevelChange()
{
    Master.RemoveInteraction(Self);
}

defaultproperties
{
    bVisible=False
}
