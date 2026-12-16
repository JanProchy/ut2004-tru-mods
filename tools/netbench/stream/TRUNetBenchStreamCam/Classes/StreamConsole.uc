// NetBench stream: console of the spectator client that streams the bench. Client-only package, never on
// the server. It only adds StreamCam, the side camera; everything else is the stock console.
// Stream.ini: [Engine.Engine] Console=TRUNetBenchStreamCam.StreamConsole
class StreamConsole extends ExtendedConsole;

var bool bCamAdded;

// The viewport is not attached yet when the console is initialized: add the camera on the first tick.
event Tick(float DeltaTime)
{
    Super.Tick(DeltaTime);
    if (!bCamAdded && ViewportOwner != None && ViewportOwner.InteractionMaster != None)
    {
        bCamAdded = true;
        ViewportOwner.InteractionMaster.AddInteraction("TRUNetBenchStreamCam.StreamCam", ViewportOwner);
        Log("StreamConsole: side camera added");
    }
}

defaultproperties
{
    bRequiresTick=True
}
