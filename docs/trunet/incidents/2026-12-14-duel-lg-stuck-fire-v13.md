# 2026-12-14 Duel: Lightning Gun stuck fire on TRUnet v13, cause found

**Server:** Duel (`/opt/ut2004-duel`, DM-Rankin-NE2, UTDuel_v125). Netcode: `TRUUTComp_v17` = WSUTComp V34 + TRUnet v13
(patch 0010, fire diagnostics, logging only).
**Player:** `dmg.normal` (pid 6, ping 128, Canada, OldUnreal 3374 on Linux). Opponent `morte^` (pid 7, ping 20).
**When:** joined 23:08:56 CET, stuck from level time ~19415 until he quit at 23:20:12. It never ended on its own.

Raw evidence: [`2026-12-14-duel-dmg-normal-v13.log`](2026-12-14-duel-dmg-normal-v13.log) (his `TRUNET` lines and
connects from `duel.log`) and [`2026-12-14-duel-dmg-normal-v13-client.log`](2026-12-14-duel-dmg-normal-v13-client.log)
(the weapon lines of his own `UT2004.log`). Full server logs: `~/stuckfire-20261214/` on the game server.

## Server side (v13 diagnostics)

Every shot without its own client report (`new=0`, 84 of them) reads the same:

```
TRUNET shot t=19481.27 pid=6 ... rep=0 ... new=0 hgate=0 lrep=67185 lstop=-1 ns=0 sst= lres=-1 nr=0 rs1= rs2=
            st=1/0/0/-1/67185 cs=0 pw=None name=dmg.normal
```

- `lstop=-1 lres=-1`: in the whole life of that weapon the server **never received a stop**, neither the engine's
  `ServerStopFire` nor a v12 resend (`TRUServerStopFire`). No stop was lost on the way: the client never sent one.
- `st=1/0/0`: firing, no engine-delayed start or stop. No `TRUNET firediag` line (no weapon mismatch, rejected start,
  waiting start or bring-up while firing).
- `cs=0` means nothing here: `ClientState` is always `WS_None` on a server.
- The one `new=0` at t=19325.46 sits between held shots (`lrep=1605`) and is ordinary: the report for that refire
  arrived after the server's own refire.

## Client side

His `UT2004.log` (whole session, clean exit) shows the same sequence on both Lightning Guns he switched to:

```
ScriptWarning: NewNet_SniperRifle ... (Function XWeapons.SniperRifle.BringUp:000F) Accessed None 'Instigator'
ScriptStack: BS_xPlayer.PlayerController.SwitchWeapon -> UTComp_xPawn.Pawn.SwitchWeapon -> xPawn.ChangedWeapon
             -> Pawn.ChangedWeapon -> NewNet_SniperRifle.BringUp -> UTComp_SniperRifle.BringUp -> SniperRifle.BringUp
Log: NewNet_SniperRifle ClientState was WRONG! (0)
ScriptWarning: NewNet_SniperFire ... (Function TRUUTComp_v17.NewNet_SniperFire.DoInstantFireEffect:0023) Accessed None 'Instigator'
ScriptStack: NewNet_SniperRifle.ClientStartFire -> NewNet_SniperRifle.NewNet_ClientStartFire -> NewNet_SniperFire.DoInstantFireEffect
```

`ClientState was WRONG! (%d)` is a native message (`Engine.so`), not script.

## Cause

1. He switched to a Lightning Gun he had just picked up before the server's `ClientWeaponSet` had set it up on his
   client (`Instigator` not replicated yet; at 128 ms the window is wide, and Duel has no weapon stay, so every
   pickup is a new weapon).
2. `Weapon.BringUp` only moves `WS_Hidden` to `WS_BringUp`, so the weapon stayed in `WS_None`.
3. `NewNet_ClientStartFire` does not look at `ClientState`, so it fired and the server started its fire loop.
4. The engine does not stop a weapon in that state (`ClientState was WRONG!`), so `ClientStopFire` never ran: no
   `ServerStopFire`, and no v12 resend either, since those are armed in `ClientStopFire`.

This is stock NewNet code (WSUTComp V34 and the older UTComp NewNet sources have no `ClientState` check either); the
TRU patches do not touch these paths. That he sees it only on TRU most likely comes from his ping to the EU server.

## Fix: TRUnet v14 (patch 0011, `TRUUTComp_v18`)

- Client: no primary fire while the weapon is in `WS_None` or has no `Instigator`.
- Client: `BringUp` sends the stop when it clears a running fire (the engine repairs a `WS_None` weapon through
  `BringUp`, which would otherwise drop the fire without telling the server).
- Client: a primary fire still running 0.25 s after the fire button is up is stopped (`TRUNET client stopfix`).
- Server: a NewNet fire loop with no client report for 1.5 refire intervals, counted from the later of the last
  report and the last reported shot (an engine-delayed start fires after its report arrived), is stopped and that
  shot is skipped (`TRUNET stopguard pid= held= lstop= nr=`). A held LG reports every shot, so with normal timing a
  single late report (like t=19325.46) still fires, and the second unreported refire in a row does not. The server
  guard leaves bots, listen hosts and clients with NewNet off alone; the client guards apply to every client.
