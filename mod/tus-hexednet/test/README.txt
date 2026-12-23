TUS-TRUnet 1.10 | TRUnet core TRUnet_v20

Version numbers follow the TRUnet core: core TRUnet_v20 is version 1.10.
Changes since 1.8 (1.9 was not released for TUS):
- Enhanced netcode of UTComp V35 (fixes only):
  - Lightning Gun, Classic Sniper, Shock and Super Shock beam are checked
    against exactly what you saw (was half a server tick off on average).
  - A Shock beam or Flak shot held through the other mode's refire is sent
    when it fires, with that aim.
  - Rewinding players for a shot takes less work on the server.
- Fix: other players on a lift no longer jump about ten times a second (the
  engine sends their position less often there). Movement, speed and your own
  view are unchanged. To turn it off: bLiftRiders=False in TUSHexedNET.ini.
- Fix: AR grenades, flak shells, bio goo and Link plasma keep the speed of
  the stock weapons when they are moved ahead for ping.
- Fix: with a ping around 50 the instant copy of Link and bio shots no longer
  switches on and off between shots.
Four more V35 options are off and are set in TUSHexedNET.ini:
bPushedFireStartGrace, bClientLinkBeamHits, bLocalLinkBeam, bHideComboedCore.
Changes in 1.8, since RC2:
- One package working with UTComp/TAM servers
- Fix: rocket knockback on moving players (39 % lost -> 0 %)
- Fix: shock combo changed from 5 to 4 cores (in total, same as with legacy
  netcodes; ShockComboCost under [TUSNetSelect.MutTUSChoice], 0 = TAM's)
- Fix: TUS TAM career weapons skins
- Fix: TRUnet version shown in F7 menu
Shock Core timing is unchanged since RC2.
Known issue: TAMv45_Alpha.NewNet_ShockProjectile.TakeDamage can report
Statistics_WeaponDamage out of bounds (21/18). Trigger not yet confirmed.

Requires TAMv45_Alpha.ReTAM (19 Nov 2026). Keep TAMv45_Alpha.u unchanged.
1. Stop the server. Back up the old extension, INI and redirect files.
2. Copy System/ to the server's System/ and Redirect/ to the HTTP redirect.
   If keeping an existing TUSHexedNET.ini, merge the test settings.
   Under [TUSNetSelect.MutTUSChoice] set bPreserveCoreLead=True (default)
   and bLogReconciliation=False. Enable diagnostics only for test matches.
   Check "TUSNET start build=1.10" and "coreLead=True" after restart.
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
