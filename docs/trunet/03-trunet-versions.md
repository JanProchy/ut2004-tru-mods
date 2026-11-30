# 🔧 TRUnet versions: v1 → v7

Back to [overview](README.md). TRUnet is a patch set on top of **WSUTComp V30** (zenakuten). "WSUTComp+" is our rebuild with telemetry only, same netcode. Live patch: `mod/patches/wsutcomp/0003-trunet-v7-head-2.0-body-tolerance.patch`. Each version was measured against WSUTComp+ in the same time slot.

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
| **v7** | **v5 head tolerance + v6 body tolerance** | Unreg 0.17 %, dropped headshots 4.9 %, damage lost **1.64 % vs 8.74 %** for WSUTComp+ (validation set) | **Live since 2026-10-23** |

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
| `TRUUTComp_v5` … `v8` | TRUnet v7 (other patches: settings import, UI, brightskins) | 2026-10-24 → |
