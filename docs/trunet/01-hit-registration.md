# 🎯 How UT2004 registers hitscan shots

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md). Sources: UT2004 3369 script source, `github.com/zenakuten/WSUTComp` (`NewNet_SniperRifle.uc`, `NewNet_SniperFire.uc`, `PawnCollisionCopy.uc`, `TimeStamp*.uc`), `github.com/hexengraf/HexedNET`, our TRUNET telemetry.

---

## 1. Stock UT2004 (no ping compensation)

- The LG (`XWeapons.SniperRifle` / `SniperFire`) is **pure server-side hitscan**. The client sends "fire"; the server traces **from its own copy of the shooter's eye and aim** against the **current** server positions of targets, on the first server tick after the RPC arrives.
- The shooter aimed at a remote pawn that was already ~½ RTT old when it arrived, plus client extrapolation; the shot then needs another ~½ RTT to reach the server. A full RTT of target movement is lost.
- At 440 UU/s (walk) to 660 UU/s (dodge) and 30–60 ms ping, the target moves **15–40 UU**, compared to a **25 UU** collision cylinder radius. Unless you lead the target by your ping, you miss on the server.
- The beam you see is the server's result replicated back, so stock also produces "hits" on the server that the shooter did not see (ghost hits: 21 % in our miss test).

## 2. NewNet ping compensation (UTComp / WSUTComp)

1. Every server tick the server increments a counter, stores the time in `StampArray[counter % 256]` and encodes the counter into the rotation of an invisible always-relevant `TimeStamp_Pawn`.
2. On fire, the client sends `NewNet_ServerStartFire(mode, stamp, dt, rotation, eye position, bBelievesHit, hit actor)`; `dt` = time since the last stamp arrived.
3. The server computes `PingDT = now − StampArray[stamp] − dt + 0.5·AverDT` and moves **collision copies** of all pawns (`PawnCollisionCopy`) back in time by linear interpolation in a position history (one entry per server tick, max 0.35 s).
4. The trace uses the **client's** eye position and aim only if `IsReasonable`: client eye within √1250 ≈ **35 UU** of the server eye. Otherwise the server uses its own eye and rotation.
5. If the client claims a hit (`bBelievesHit`) and the trace misses, the server **searches** time offsets in 0.01 s steps up to **±(0.04 + 2·AverDT)** (≈ ±62 ms at 90 Hz). If the client did **not** see a hit but the server trace hits, the server can **revoke** it (anti-ghost path).
6. **Headshots** are evaluated with `Pawn(Other).IsHeadShot(...)` on the **real, non-rewound** pawn; the hit point is just shifted by the position difference. The collision copy carries only location, rotation and crouch: no physics, no animation.

## 3. Five ways a shot gets lost

| # | Failure mode | What happens | Who fixes it |
|---|---|---|---|
| 1 | **No ping compensation** | Server checks against live positions; you must lead by your ping | Any NewNet |
| 2 | **Client extrapolation on direction change** | UE2 has no interpolation buffer: remote pawns are extrapolated with their velocity between updates. On a dodge, jump or landing, your screen shows a position that **never existed** on the server, so no rewind time contains it | ±time search helps partly; **TRUnet body tolerance (10 UU)** catches the rest |
| 3 | **Headshot animation desync** | Rewind moves the cylinder, not the skeleton. On a dedicated server `xPawn.IsHeadShot` forces an idle / crouch-idle / air / swim frame before reading the head bone, so a running, dodging or jumping player's head is not where the client drew it. LG headshot = 140 HP vs 70 HP body, a big loss in TAM with 100/100 starts | **TRUnet head search + 2.0× head radius tolerance** |
| 4 | **Jitter, packet loss, low tick rate** | Rewind time is quantised to server ticks and taken from a stamp that replicates with pawn updates; jitter puts it off target. Low or irregular tick rates give a coarser history | ±time search; higher tick (120 Hz looked better in a short test) |
| 5 | **Eye-position desync > 35 UU** | After a dodge, lift, position correction or lost packet, `IsReasonable` fails and the server shoots from **its** eye and aim: an exact shot becomes an unreg | Not changed by TRUnet (HexedNET is stricter: 19 UU + view angle check) |

> [!NOTE]
> **What the telemetry showed**
> The remaining body unregs after WSUTComp's search were almost always `first=W` (the server's first trace hit the world) with the target half on the ground, half in the air. Their closest-miss distance (`md`) was mostly within 10–13 UU; a few were 120–300 UU away (genuinely different positions, which no sane tolerance should accept).

## 4. Bandwidth note

With saturated bandwidth (netspeed 10000, 10+ players, effects) the server does not update every pawn every tick, so the client sees a target older than the stamp suggests and NewNet rewinds to the wrong time. Not measured in NetBench (1v1).
