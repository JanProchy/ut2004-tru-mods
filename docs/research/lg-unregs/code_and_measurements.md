# LG unregs: code analysis and measurements (21 Oct 2026)

## 1. What TUS actually runs (UT2004 query type 1 = rules, 21 Oct 2026 ~23:45 CEST)

**TUS main, 185.107.97.16:7777 ("The Usual Suspects TAM v4.5")**
- ServerVersion = 3369 (not 3374, even though 333networks previously reported 3374)
- TAM: `ReTAM_Mutator`, "Re - Version = 4.5" – a custom/private TAM, not 3SPN/WS3SPN
- No "Enhanced Netcode" key, no UTComp → most likely **without ping compensation (NewNet)**
- GameSpeed = 1.04 (game 4 % faster → higher movement speeds)
- Mutators: TRUltimateAdmin, MutVendetta, MutAIAimCorrection, Zound v5.5, MutDMOverride, MutNecro, splitadre, MutGameSpeed, MutEmoticons, MutSoLToolz v12, MutClanManager, Misc_StatsAdminMutator, HorstieZound100(xl), MutRealtimeEditRecords, MutTunnelcast
- Rules: StartingHealth 100, StartingArmor 100, RoundTimeLimit 2, RoundScoreLimit 11, bRandomPickups, overtime health drain 5/3 s, FF 50 % reverse, all adrenaline combos disabled
- AdminEmail = https://discord.gg/6BWEmmqQfS

**TUS pickup, 185.107.97.18:7777 ("Hitscan]x[TuS TAM PICKUP")**
- 3369, `TAM_Mutator` + **UTComp/3SPN "Wicked Sick V26"** (= zenakuten WSUTComp/WS3SPN), **Enhanced Netcode = True**, Max Tick Rate 90, Current 83.58

**{New} International, 185.107.96.227:7777**
- 3374, 3SPN 3.195 AT (Freon), TickRate 60/60, MutUTAN, GameSpeed 1.10, no UTComp/NewNet

## 2. Estimating tickrate from the phase of query replies

The server replies to UDP queries only at a tick boundary → reply arrival times are phase-aligned with the tick period. For candidate frequencies, the Rayleigh phase concentration R is computed (0 = random, 1 = perfectly regular). Verified on servers that report their tickrate.

| Server | Reported | Measured | R in 10 s windows |
|---|---|---|---|
| {New} | 60/60 | 60.00 Hz | 0.70–0.92 |
| TUS pickup | 83.58 (max 90) | 83.60 Hz | 0.80–0.85 |
| TUS main (8/16 players) | not reported | 71.3–71.7 Hz | 0.39–0.61 |
| TUS Leaseweb (0/16) | not reported | ~67 Hz | weak |

All three NFO servers are on the same network and route (185.107.96–97.x), so the difference in R is not network-related. Interpretation: under load the main TUS has a more irregular tick length (frame-time jitter, CPU hitches), which is worse for both hitscan and movement. This is an indirect indicator, not proof.

## 3. How WSUTComp (NewNet) ping compensation works for the LG – from the code

Source: github.com/zenakuten/WSUTComp, Classes/NewNet_SniperRifle.uc, NewNet_SniperFire.uc, PawnCollisionCopy.uc, MutUTComp.uc, TimeStamp*.uc

1. Every tick the server increments a counter, stores the time in `StampArray[counter%256]` and encodes the counter into the rotation of an invisible `TimeStamp_Pawn` (bAlwaysRelevant, NetPriority 50).
2. When firing, the client sends `NewNet_ServerStartFire(mode, stamp, dt, rotation, eye position, bBelievesHit, hit actor)`. `dt` = time since the last stamp arrived.
3. The server computes `PingDT = now − StampArray[stamp] − dt + 0.5·AverDT` and "rewinds" copies of the players (`PawnCollisionCopy`) into the past by linear interpolation in the position history (history max. 0.35 s, one entry per server tick).
4. The shot is traced from the client-sent position and direction **only if** `IsReasonable`: the distance of the client eye position from the server's < √1250 ≈ 35 UU. Otherwise the server uses **its own** position and rotation.
5. If the client claims a hit and the server does not find it, the server tries time offsets of ±0.01 s up to ±(0.04 + 2·AverDT) s (at 35 Hz ≈ ±97 ms, at 90 Hz ≈ ±62 ms). Conversely, it can also "remove" a hit the client did not see.
6. A **headshot** is evaluated with `Pawn(Other).IsHeadShot(PawnHitLocation, ...)` on the **real** (non-rewound) player – the hit point is only shifted by the position difference. The copy carries only position, rotation and crouch; not physics/animation. The code has a TODO "handle crouching differences".

HexedNET (hexengraf) uses the same principle, but its own RTT estimate and a stricter position check: `(Diff dot Diff) < 360` (≈ 19 UU) **and** view angle `dot > −0.5`. It has an optional "client-side collision" with reconciliation (`ReconTrace`) in steps around the estimated time.

## 4. Mechanisms that cause unregs (from the code + UE2 netcode)

- **Without ping compensation (stock 3369/3374, ReTAM?)**: the server traces at the moment the RPC arrives, against current positions. The player sees the target ~ping/2 old (state from the server) + extrapolation; the shot arrives another ~ping/2 later. At a speed of 440 UU/s (walking) up to ~660 UU/s (dodge), ×1.04 GameSpeed on TUS, and a ping of 30–60 ms, the offset is 15–40 UU, comparable to the cylinder radius of 25 UU. Anyone who does not aim "ahead by the ping" misses.
- **Client-side extrapolation**: UE2 has no interpolation buffer, simulated proxies are extrapolated by velocity. On a change of direction (dodge, jump, landing) the client sees a position that never existed on the server → even with NewNet a "hit" can fall outside the history; only the ±40–100 ms search addresses this.
- **Position plausibility check (IsReasonable)**: on a dodge, lift, position correction or packet loss, the client and server positions of the shooter diverge by more than 35 UU → the server fires from its own position with its own rotation → unreg on an otherwise accurate shot.
- **Headshots**: the head is computed from the current (not rewound) animation on the server; on a dedicated server the animation is estimated (stock xPawn.IsHeadShot plays the idle/air pose). LG headshot = 2× damage → an "unregged headshot" is very noticeable in TAM with 100/100 HP.
- **Low or irregular tickrate**: coarser history, coarser stamps, longer wait for RPC processing, worse extrapolation. Irregular ticks (jitter) make all of the above worse.
- **Netspeed / bandwidth**: under saturation (netspeed 10000, 10+ players, effects) the server does not send updates for all pawns every tick → the client sees the target older than the stamp implies → NewNet rewinds to the wrong time.
