# 🔧 TRUnet versions: v1 → v8

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md). TRUnet is a patch set on top of WSUTComp (zenakuten): **V30** up to v7, **V34** from v8. "WSUTComp+" is our rebuild with telemetry only, same netcode. Live patch: `mod/patches/wsutcomp/0003-trunet-v7-head-2.0-body-tolerance.patch`. Each version was measured against WSUTComp+ in the same time slot.

---

## Summary

| Version | Change | Result | Verdict |
|---|---|---|---|
| v1 | Delayed shots (refire timer) keep the client's eye and aim | **53 % unreg** (25±8 ms): rewind was not extended by the hold time | Broken, never shipped |
| v2 | v1 + rewind extended by the hold time | No regression, no measurable gain (2.0 % vs 0.5 % stationary, within noise) | Dropped |
| v3 | A headshot the client saw is also searched in the ±time window | 20.7 % lost vs ~25 % (58 headshots): small gain. **Most lost headshots are not a timing problem** | Superseded |
| v4 | v3 + a seen headshot counts within **1.5× head radius** of the server's head estimate | Night set: **7.8–12 % lost vs 26–47 %** for everyone else | Kept as base |
| v5 | v4 with **2.0× head radius** | 4.5 % lost vs 8.2 % (v4), 23.6 % (WSUTComp+) | Head part of v7 |
| v6 | v4 + **10 UU body tolerance** | Unreg **0.05 %** vs 0.33–0.38 %; 22 shots saved by `TOL` | Body part of v7 |
| **v7** | **v5 head tolerance + v6 body tolerance** | Unreg 0.17 %, dropped headshots 4.9 %, damage lost **1.64 % vs 8.74 %** for WSUTComp+ (validation set) | Live 2026-10-23 → 2026-12-12 |
| **v8** | **v7 ported onto WSUTComp V34** (no tolerance change) | Live telemetry (36 runs): 0.09 % unreg, 4.28 % dropped headshots (64 % in-air, median `hd` 23 UU) | Superseded by v9 |
| **v9** | **v8 + 2.0× head tolerance across ±time search**, `FastTrace` wall guard + `TelFix` on body tolerance, **Classic Sniper** head/body tolerances, **Shock primary** body tolerance, **immediate `ProcessTouch`** on rewound projectile pawn hits (Link, Bio, Flak alt, Rocket) + Link `OldYAxis`/`OldZAxis` fix | 31 lag runs: 0.10 % body unreg, 2.41 % dropped headshots (down from 4.28 %), 0.00 % ghost hits, 54.8 snaps/min; Classic Sniper client head check non-simulated | Superseded by v10 |
| **v10** | **v9 + direct ray-to-rewound-head distance** in ±time search (doesn't require cylinder re-hit at offset `F`) + **simulated `TRUClientHeadShot`** on Classic Sniper | Full `std1` (138/138): LG body unreg **0.08 %**, dropped headshots **1.75 %** (vs 3.60 % v7, 23.89 % WSUTComp V34), ghost hits **0.15 %** (vs 0.40 % v7), smoothness **53.77/min**; Classic Sniper dropped headshots **4.15 % / 3.11 %** (vs 27.5 % / 23.3 % V34) with **0.00 %** ghost hits; Rocket feet **0.00 %**, Bio charged **0.00 %** | **Published on `/netcode/` (`TRUUTComp_t56`), ready for live release `v13`** |

## What v7 does, step by step

On top of WSUTComp's rewind, ±time body search and revocation:

1. **Headshot search.** WSUTComp stops as soon as it finds a body hit. If the client saw a **headshot** and the server found only the body, v7 searches the same ±(0.04 + 2·AverDT) window for a moment at which the ray goes through the head of the **same pawn** (`TRUIsHeadShot`, `TelHeadFix`).
2. **Head tolerance.** If the client saw a headshot, the ray counts as a headshot when it passes within **2.0 × HeadRadius × HeadScale** of the head centre in the server's pose estimate (`TRUHeadDist`, same math as `Pawn.IsHeadShot`). HeadRadius ≈ 9 UU, so ≈ 18 UU from the head centre.
3. **Body tolerance.** If the client saw a hit and both the trace and the ±time search missed, the hit counts when the ray passed within **10 UU** of the claimed target's rewound collision cylinder somewhere in the search window, provided the world does not block it (`TRUNearMiss`, logged `res=TOL`).
4. **Anti-ghost guard.** All tolerances are **off when the client did not see a hit**. WSUTComp's revocation of server hits the client did not see (`res=REV`) stays active.

## Why these limits and not bigger

- **Head, 2.0×.** Lost headshots in v4 had a median ray distance from the head estimate (`hd`) of 18 UU; half of them would pass at 2.0×, which is what v5 showed. In v5 the remaining losses had a median of 23 UU and ⅔ had the target in the air. Going further means accepting rays that pass beside the head, and the abuse risk grows faster than the gain.
- **Body, 10 UU.** In v6 the remaining 3 unregs had closest misses of 13, 141 and 154 UU. A tolerance big enough to catch them would trust the client far more. Only ~13 UU would have been worth discussing.
- **Independent effects.** Head and body tolerance are separate code paths, both gated on the client's claim, so they add up. That was the reason to combine them in v7.

## What v7 does on the final set (TRUNET telemetry, 61 runs, 15,108 shots)

| | Count | Share |
|---|---|---|
| Client-seen headshots that hit, server pose agrees directly | 4,613 | 75.9 % |
| … rescued by the headshot time search | 104 | 1.7 % |
| … rescued by the 2.0× head tolerance | 1,160 | 19.1 % |
| … still dropped to a body hit (median `hd` 23 UU) | 199 | 3.3 % |
| Body/head shots found by the ±time search (`FIX`) | 335 | ~2.5 % of seen hits |
| Accepted by the 10 UU body tolerance (`TOL`) | 40 | ~0.3 % of seen hits |
| Still unreg | 9 | 0.07 % |
| Ghost hits in the miss test | 12 | (see [04 Final benchmark](04-final-benchmark.md)) |

So about **1 in 5 headshots** depends on the head tolerance. That is the price of fixing animation desync from the server side, and the reason it is gated and monitored ([06 Client trust and open questions](06-client-trust-and-open-questions.md)).

## Live builds

| Live package | Netcode | Since |
|---|---|---|
| `TRUUTComp_v3` | WSUTComp+ (telemetry) | 2026-10-23 00:35 |
| `TRUUTComp_v4` | **TRUnet v7** | 2026-10-23 17:46 |
| `TRUUTComp_v5` … `v11` | TRUnet v7 (other patches: settings import, UI, brightskins, logo, scoreboard defaults) | 2026-10-24 → 2026-12-12 |
| `TRUUTComp_v12` | **TRUnet v8** (bench build `TRUUTComp_t53`) | 2026-12-12 03:28 |

## v8: the same tolerances on WSUTComp V34

WSUTComp V31–V34 (zenakuten, Calypto) reworked NewNet itself:

- **Delayed shots.** A shot that reaches the server just before its refire timer now keeps the client's aim (and its eye position when believable) and its rewind grows by the time it waited. This is what TRUnet v1/v2 tried; upstream now does it.
- **Aim rounding.** Client and server use the angle the camera is actually drawn at (`BS_xPlayer.AlignToView` / `AimVector`), so beams no longer go slightly down and left of the crosshair.
- **Shared lag-compensation trace.** All NewNet weapons go through `MutUTComp.TimeTravelTrace` / `TimeTravelCopies`, with optional optimisations (`bPlaceCopiesNearTracesOnly`, `bSinglePassTimeTravelTrace`, both off by default).
- Fixes for shots on stairs, lifts and in knockback, held alt-fire on SSR and Flak, classic sniper headshots.

v8 = the v7 patch rebased onto that code, nothing else changed: head tolerance 2.0 head radii, body tolerance 10 UU, both only for hits the shooter's client saw. One adjustment: the body tolerance measures against the rewound copy's `PendingLocation` instead of its `Location`, because with `bPlaceCopiesNearTracesOnly` a copy far from the beam is no longer moved. The TRUNET telemetry fields are unchanged; `err` is now logged for delayed shots too (V34 keeps their client position).
