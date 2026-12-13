# 🔍 Other netcodes: what their code does

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md). Results: [04 Final benchmark](04-final-benchmark.md).

---

## WSUTComp V30 (zenakuten + Calypto)

> The benchmark has measured **V34** since 1. 12. 2026 ([release](https://github.com/zenakuten/WSUTComp/releases)). V33 fixed misses at full fire rate, misses on stairs and lifts, held alt-fire, and the classic sniper. The notes below describe V30.

Used by WS3SPN TAM, SoL and the TUS pickup server. Per-shot timestamped rewind, client eye/aim accepted within 35 UU, **±(0.04 + 2·AverDT) believed-hit search** and revocation of hits the client did not see. Details: [01 Hit registration in UT2004](01-hit-registration.md).

- Strong on body hits (0.39 % unreg) and ghost hits (1.0 %).
- Headshots use the real pawn's server pose, so it drops ~24 % of them.
- `PingDT` is quantised to server ticks and the stamp rides on a pawn rotation, so it replicates at that pawn's update rate. The search hides most of that.

## HexedNET v10rc1 (hexengraf, 2026-10-21)

> The benchmark has measured **v10** (2026-11-23, [release](https://github.com/hexengraf/HexedUT2k4/releases)) since 1. 12. 2026, with its defaults. In v10 the client sends position and rotation with every shot (BAS). Client-side collisions (`bClientSideCollisions`) are on by default, with `PingSpikeTolerance` 60 ms. Ping is measured in a new way, and `LagCompensationLimit` is 300 ms (`ProjectileCompensationLimit` 125 ms). The notes below describe v10rc1.

Started as a WSUTComp fork, now mostly rewritten; same compensation idea.

- **Compensation time = smoothed RTT**, not a per-shot stamp: `FMin(FMax(0, AvgRTT), LagCompensationLimit)`, with server and client frame time removed from a ping/pong EMA. Smoother, but wrong for single shots during jitter spikes.
- **Boosted Aim Synchronisation (BAS)**: client sends shot origin and rotation; accepted within `BASLocationTolerance = 360` (squared UU ≈ 19 UU) **and** a view angle check. The HexedNET docs themselves warn BAS could be exploited for aimbots.
- **Client-side collision (CSC)**: the client sends what it hit; the server re-rewinds in half-tick steps up to `CSCTolerance = 2` ticks. Removed in August 2026, re-added as an option on 2026-10-21.
- Search is narrower than WSUTComp (±1 tick on the claimed target). That costs body hits under jitter (1.53 % unreg) but gives the lowest ghost hits (0.65 %).
- Headshots still use the real pawn after `GetPresentHitLocation`, so 29 % are dropped.
- Bench note: it moves its fire timer several times per shot, and parallel clients sharing ini files broke it (see [02 NetBench method](02-netbench-method.md)).

## MiA NewNet (third party)

**Current build: `MiA_NewNet_3e594e7`.** The NewNet code of ukpiglet's [3SPNv3225PIG](https://github.com/ukpiglet/3SPNv3225PIG) (commit `3e594e7`, the 3SPN that MiA runs), ported to a standalone mutator by [`mod/mia-newnet`](../../mod/mia-newnet/README.md) with 3SPN's defaults:

- `NewNetExp` on. Hitscan rewind = measured delay **+ 1 tick**, capped at 200 ms. Projectiles: delay − 2 ticks, capped at 45 ms.
- One trace, no ±search.
- The pawn history is interpolated with curves (`InterpCurve`) instead of a linear lerp with a gravity fix.
- `AverDT` is a 10-sample average, sent every 20 s.
- Ping prediction: a 4-sample average every 1 s.

**Old build `MiA_NewNetv4`** (UTComp 1.7/1.8 base). Rewind = measured delay **+ 1.75 ticks**, one trace, **±search commented out**. Result: 1.97 % unreg, **42 % dropped headshots** (the worst of the compensated netcodes), 6.1 % ghost hits. It is no longer in the lineup: the new build replaced it.

## TUS "TAM v4.5" (The Usual Suspects)

Main server (live rules query, 21 Oct 2026): `ReTAM_Mutator` "Re - Version 4.5" (Rejecht's TAM 4.0 + horst), `ServerVersion 3369`, `GameSpeed 1.04`, **no UTComp / Enhanced Netcode / TickRate key advertised**. Tick rate estimated from query reply phase: **~71.5 Hz with weak regularity** (Rayleigh R 0.39–0.61 vs 0.80–0.92 on servers that report 60/90), which suggests irregular frame times under load. That is an indirect indicator, not proof. The TUS pickup server advertises WSUTComp V26 with Enhanced Netcode at ~83.6 Hz.

TUS offers four netcode modes in its menu. The package is not public; we rebuilt each mode's **formula** on WSUTComp+ with the ±search **off**, as in TUS:

| Mode | TUS description | What the code actually does |
|---|---|---|
| **Legacy (1.75 × DT)** | classic | Rewind = measured delay + 1.75 server ticks (~19 ms at 90 Hz), checked once |
| **Clamp Mode** | "More aggressive buffering than Softmax… snappier" | `clamp(Ping * 0.001, 0.005, 0.035)`. In UnrealScript `Clamp` is the **integer** function (the float one is `FClamp`), and `PRI.Ping` holds **ping / 4**, so it always adds **0 ms**: no buffer, checked once |
| **Clamp Mode Ultra** | "Very aggressive, tightest buffer… only for very low pings" | `clamp(Ping * 0.001, 0.001, 0.015)`: same integer clamp bug, also adds 0 ms. Built literally and measured, behaves like Clamp Mode |
| **Softmax Buffer** | "Uses your real ping… Low pings (<35 ms) receive a bonus buffer of 10 ms" | Delay + MinPuffer + (MaxPuffer − MinPuffer) · sigmoid(α · weighted ping): a logistic curve, not a softmax. It receives `PRI.Ping` = ping / 4, so the "< 35 ms" low-ping bonus applies up to **~140 ms real ping**. MinPuffer assumed 0 |

> [!IMPORTANT]
> **Takeaway for TUS**
> All four modes disable the ±time search, which is what costs them 2–4 % body hits and 5–7 % ghost hits, and none of them address headshot pose desync (29–31 % dropped). The "aggressive" Clamp modes do not do what their description says because of the integer clamp and the quarter-scaled ping.
