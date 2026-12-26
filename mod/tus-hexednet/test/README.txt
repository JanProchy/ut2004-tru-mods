TUS-TRUnet 1.11 | TRUnet core TRUnet_v21

Version numbers follow the TRUnet core: core TRUnet_v21 is version 1.11.
What is new since RC2: CHANGELOG.txt.

Requires the new TAMv45_Alpha.u (on TUS since 26 Dec 2026, 134415606 bytes, SHA-256
d58261797eeb18befa94ba2f67ddb53783282951ddd4391512924ef4ead550e3).
It is not included and stays unchanged.

Update from RC2
1. Stop the server. Back up TUSHexedNET.u, TUSNetSelect.u, TUSNetSelect.ucl,
   TUSHexedNET.ini, TUSTruNet.u and their redirect files.
2. Copy System/ to the server's System/ and Redirect/ to the HTTP redirect.
   Replace the old TUSHexedNET.ini too. If you changed settings in it, set
   them again in the new file. PingSpikeTolerance is gone: HexedNET now uses
   CSCTemporalTolerance and LagCompensationLimit.
   The TRUnet file has a new name, TRUnet_v21.u. TUSTruNet.u is not used
   any more. Keep it with the backup, the way back to RC2 needs it.
3. The launch URL and MapVote stay as they are:
   ?mutator=TUSNetSelect.MutTUSChoice
4. Start the server. The log must say "TUSNET start build=1.11" and
   "coreLead=True".
5. Join, press F7 > NetCodeSettings and choose a netcode. It applies on the
   next spawn. Saved choices from RC2 are kept.

First installation only: set EnableNewNet=True and EnemyBoost=1.0 under
[TAMv45_Alpha.ReTAM] in the server INI (EnemyBoost 0 disables enemy knockback
for all netcodes), and add the mutator to the launch URL and MapVote.

Which netcode do players use?
TAMv45PlayerSettings.ini gets a section for each player who played:
  [<player id> NetRecord]
  Netcode=TRUnet
  LastPlayed=2026-12-26
It is written when the player leaves or the map changes. TAM's own sections
are not changed. The server log has the same as "TUSNET netcode id=... ".
TAM's own NetcodeMode knows only the four TUS modes, do not count that.

Problems
Players: type "trunet" in the console for the version and your own hit
statistics. Send a screenshot with the time, map and what you saw.
Admins: keep bLogReconciliation=False. Turn it on only for test matches, see
TEST.txt. Save the server log before a restart. Remove IPs and private chat
before sharing it.
Known issue: TAMv45_Alpha.NewNet_ShockProjectile.TakeDamage can report
Statistics_WeaponDamage out of bounds (21/18). Trigger not yet confirmed.

Back to RC2: stop the server, restore the files of step 1, start it.
Without any of it: remove the mutator from the launch URL and MapVote.
