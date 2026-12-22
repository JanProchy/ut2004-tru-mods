TUS-TRUnet 1.8 | TRUnet core TRUnet_v18

Version numbers now follow the TRUnet core: core TRUnet_v18 is version 1.8.
Changes since RC2:
- One TRUnet core shared with our UTComp/TAM servers.
- Rocket knockback on a player who is moving is no longer lost
  (TUS: 39 % of such pushes were dropped, now 0 %).
- TRUnet players keep TAM's career looks (gold Shock, white Bio ...).
- The F7 menu shows the TRUnet version.
- A Shock Combo costs TRUnet and HexedNET players TAM's 2 cores, like TAM's
  own netcode. New setting ShockComboCost under [TUSNetSelect.MutTUSChoice]
  sets another cost for every netcode; 0 keeps TAM's.
Hit registration and Shock Core timing are unchanged since RC2.
Known issue: TAMv45_Alpha.NewNet_ShockProjectile.TakeDamage can report
Statistics_WeaponDamage out of bounds (21/18). Trigger not yet confirmed.

Requires TAMv45_Alpha.ReTAM (19 Nov 2026). Keep TAMv45_Alpha.u unchanged.
1. Stop the server. Back up the old extension, INI and redirect files.
2. Copy System/ to the server's System/ and Redirect/ to the HTTP redirect.
   If keeping an existing TUSHexedNET.ini, merge the test settings.
   Under [TUSNetSelect.MutTUSChoice] set bPreserveCoreLead=True (default)
   and bLogReconciliation=False. Enable diagnostics only for test matches.
   Check "TUSNET start build=1.8" and "coreLead=True" after restart.
3. Set EnableNewNet=True under [TAMv45_Alpha.ReTAM] in the active server INI.
   Set EnemyBoost=1.0 in the same section for normal enemy knockback.
   ReTAM defaults to 0, which disables enemy knockback for all modes.
4. Add ?mutator=TUSNetSelect.MutTUSChoice to the launch URL and use the same
   mutator in MapVote. Append to an existing list with a comma. Restart.
5. F7 > NetCodeSettings > Netcode Mode > TRUnet. Applies on the next spawn.

Check the server log for "TUSNET start". Save server and affected clients'
logs before restarting. Note map, time, player and symptom. Redact secrets,
IPs and private chat before sharing. See TEST.txt for the short checklist.
To compare the old timing, set bPreserveCoreLead=False and restart.
Full rollback: remove the mutator from launch and MapVote, then restart.
