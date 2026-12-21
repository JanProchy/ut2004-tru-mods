class NewNet_Client_LightningBolt extends NewLightningBolt;

function PostBeginPlay()
{
   super.PostBeginPlay();
   // The shooter sees the look the other players see (TruLook)
   class'TruLook'.static.Apply(Self);
   if(Level.NetMode!=NM_Client)
       Warn("Server should never spawn the client lightningbolt");
}

DefaultProperties
{

}
