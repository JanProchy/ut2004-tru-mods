// One per player. Adds "TUSHexedNET" to TAM's netcode list on the client and
// tells the server whether the player chose it.
// The choice is kept here, in User.ini, because TAM resets a saved mode above 3.
class NetChoice extends ReplicationInfo config(User);

const HEX_INDEX = 4;   // TAM's own modes are 0 to 3

var config bool bPreferHex;       // client: the saved choice
var bool bUseHex;                 // server: the choice used at the next spawn
var bool bChosen;                 // server: the client has sent its choice
var bool bSent;                   // client: the saved choice was sent
var PlayerController PlayerOwner;
var Menu_TabNetcode Tab;

replication
{
    reliable if (Role == ROLE_Authority)
        PlayerOwner;
    reliable if (Role < ROLE_Authority)
        ServerChoose;
}

function ServerChoose(bool bEnable)
{
    bUseHex = bEnable;
    if (!bChosen && PlayerOwner != None && ChoicePawn(PlayerOwner.Pawn) != None)
        ChoicePawn(PlayerOwner.Pawn).LateChoice();
    bChosen = true;
}

simulated event PostNetBeginPlay()
{
    Super.PostNetBeginPlay();
    if (Level.NetMode == NM_Client)
        SetTimer(0.1, true);
}

// TAM builds its menu again each time it opens, so watch for it.
simulated function Timer()
{
    local PlayerController PC;
    local GUIController GUI;
    local Menu_Menu3SPN Page;
    local moComboBox Box;

    PC = Level.GetLocalPlayerController();
    if (PC == None || PlayerOwner != PC || PC.Player == None)
        return;
    if (!bSent)
    {
        SetOwner(PC);
        bSent = true;
        ServerChoose(default.bPreferHex);
    }
    GUI = GUIController(PC.Player.GUIController);
    if (GUI == None)
        return;
    Page = Menu_Menu3SPN(GUI.ActivePage);
    if (Page == None)
    {
        Tab = None;
        return;
    }
    Tab = Menu_TabNetcode(Page.MenuTabNetcode);
    if (Tab == None || Tab.CB_NetcodeMode == None)
        return;
    Box = Tab.CB_NetcodeMode;
    if (Box.ItemCount() != HEX_INDEX)   // already added, or a TAM with another list
        return;
    Box.AddItem("TUSHexedNET");
    Box.OnChange = SelectionChanged;
    if (default.bPreferHex)
        Box.SilentSetIndex(HEX_INDEX);
    Tab.TextBox.SetContent("TUSHexedNET:" $ Tab.TextBox.Separator
        $ "HexedNET lag compensation, the netcode of the MiA server." $ Tab.TextBox.Separator
        $ "Switching to or from it takes effect on your next spawn." $ Tab.TextBox.Separator
        $ Tab.TextBox.Separator
        $ Tab.JoinArray(Tab.InfoText, Tab.TextBox.Separator, true), Tab.TextBox.Separator);
}

simulated function SelectionChanged(GUIComponent Sender)
{
    local bool bHex;

    if (Tab == None || Sender != Tab.CB_NetcodeMode)
        return;
    bHex = Tab.CB_NetcodeMode.GetIndex() == HEX_INDEX;
    // TAM keeps its own mode: it is the one used again after leaving HexedNET.
    if (!bHex)
        Tab.InternalOnChange(Sender);
    if (bHex != default.bPreferHex)
    {
        default.bPreferHex = bHex;
        StaticSaveConfig();
        ServerChoose(bHex);
        PlayerOwner.ClientMessage("Netcode change applies on your next spawn.");
    }
}

defaultproperties
{
    bOnlyRelevantToOwner=True
    bAlwaysRelevant=False
    RemoteRole=ROLE_SimulatedProxy
}
