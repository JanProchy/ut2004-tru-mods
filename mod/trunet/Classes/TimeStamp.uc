//-----------------------------------------------------------
//
//-----------------------------------------------------------
class TimeStamp extends ReplicationInfo;

var float AverDT;

replication
{
   unreliable if(Role == Role_Authority)
       /*ClientTimeStamp,*/ averDT;
}

simulated function tick(float DeltaTime)
{
    // default.AverDT is only read by client-side fake projectile code
    if(Level.NetMode != NM_Client)
    {
        Disable('Tick');
        return;
    }
    default.AverDT = Averdt;
}

function ReplicatetimeStamp(float f)
{
}

function REplicatedAverDT(float f)
{
    AverDT = f;
}

defaultproperties
{
    NetUpdateFrequency=100.0
    NetPriority=5.0
}
