# ⚡ TRUnet: what we learned about UT2004 hit registration

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

> [!NOTE]
> **What this folder is**
> Between 21 and 26 October 2026 we measured why Lightning Gun (LG) shots "unreg" in UT2004 TAM, built an automated benchmark (**NetBench**) to count it, and used it to iterate our own netcode, **TRUnet**, on top of WSUTComp (UTComp NewNet). The final comparison covers **9 netcodes, 443 runs and 145,643 LG shots** from one test environment. **TRUnet v7 has been live on The Real Unreal since 23 October 2026.**

---

## 🧭 The notes

| # | Note | What it is |
|---|---|---|
| 01 | [01 Hit registration in UT2004](01-hit-registration.md) | How stock UT2004 and NewNet register hitscan shots and the five ways a shot gets lost |
| 02 | [02 NetBench method](02-netbench-method.md) | How the benchmark works, what it counts, scenarios, statistics, and the bench bugs we had to fix |
| 03 | [03 TRUnet versions](03-trunet-versions.md) | v1 → v7: what each version changed, what the data said, why we kept or dropped it |
| 04 | [04 Final benchmark](04-final-benchmark.md) | The 9-netcode comparison (Stock, WSUTComp, HexedNET, MiA, 4× TUS, TRUnet v7) with every number |
| 05 | [05 Other netcodes](05-other-netcodes.md) | Code-level findings about TUS, HexedNET and MiA NewNet (including the TUS integer-clamp bug) |
| 06 | [06 Client trust and open questions](06-client-trust-and-open-questions.md) | Where TRUnet trusts the client, how we watch for abuse, head tolerance vs client-reported head position, next experiments |

---

## 🏁 Key findings (short version)

1. **Ping compensation is essential.** Without it (Stock) the server loses **14.8 %** of LG hits the shooter saw, and **63 %** of headshots, at ordinary EU pings (17–60 ms) with jitter.
2. **Plain NewNet (WSUTComp) already fixes body shots** (0.39 % unreg) thanks to its ±time "believed hit" search. Netcodes that disable that search (TUS modes, MiA) lose 2–4 % of body hits and accept 5–7 % ghost hits.
3. **Every netcode we tested loses 24–42 % of headshots** the shooter clearly saw, even with perfect ping compensation. The cause is not lag: a dedicated server checks the head against a **made-up animation pose** (idle/air frame), not the pose the client was drawing. Rewinding the collision cylinder does not rewind the skeleton.
4. **TRUnet v7 = WSUTComp + headshot search + bounded tolerances** (2.0× head radius, 10 UU body), only for shots the client says it hit. Result: **dropped headshots 24.3 % → 3.7 %**, **unreg 0.39 % → 0.09 %**, ghost hits unchanged (0.76 %, CI overlaps the best). Overall **damage lost 7.4 % → 1.24 %** (WSUTComp), vs **31.1 %** for Stock.
5. **Bigger rewind buffers make headshots worse** (MiA/TUS Legacy +1.75 ticks: 30–42 % dropped).
6. **The remaining body unregs** are almost all airborne targets (dodge/jump/landing): the client extrapolated a position the server never had, so no time offset finds it. That is what the 10 UU body tolerance catches.
7. **Movement smoothness is the same** for all NewNet variants (they share the movement code); 120 Hz tick is slightly smoother than 90 Hz.
8. The cost of TRUnet's gains is **trust in the client's "I hit" claim**, bounded by fixed geometric limits and watched per player on the live server. See [06 Client trust and open questions](06-client-trust-and-open-questions.md).

## 📊 Headline table (final set, 25–26 Oct 2026)

Damage lost = share of LG damage the shooter saw that the server did not apply (body 70 HP, head 140 HP; an unreg loses the whole shot, a dropped headshot loses 70). Lower is better everywhere. Details and confidence intervals: [04 Final benchmark](04-final-benchmark.md).

| # | Netcode | Damage lost | Ghost hits | Unreg | Dropped headshots |
|---|---|---|---|---|---|
| 1 | **TRUnet v7** | **1.24 %** | 0.76 % | **0.09 %** | **3.71 %** |
| 2 | WSUTComp (V30) | 7.41 % | 1.00 % | 0.39 % | 24.3 % |
| 3 | HexedNET v10rc1 | 10.72 % | **0.65 %** | 1.53 % | 29.2 % |
| 4 | TUS Legacy (1.75 × DT) | 10.93 % | 7.00 % | 2.01 % | 30.0 % |
| 5 | TUS Softmax Buffer | 11.52 % | 5.35 % | 2.65 % | 30.5 % |
| 6 | TUS Clamp Mode Ultra | 12.61 % | 6.55 % | 3.71 % | 29.4 % |
| 7 | TUS Clamp Mode | 12.78 % | 4.81 % | 4.19 % | 30.8 % |
| 8 | MiA NewNet v4 | 14.17 % | 6.09 % | 1.97 % | 42.1 % |
| 9 | Stock UT2004 | 31.11 % | 21.18 % | 14.77 % | 63.4 % |

> [!WARNING]
> **Caveats in one place**
> One shooter vs one target on an otherwise empty server (DM, not a full TAM server). The shooter is a bot-perfect headless client, so the numbers measure the **netcode**, not human aim. TUS modes are their formulas rebuilt on WSUTComp+, not the TUS package itself. More in [02 NetBench method](02-netbench-method.md).

## 🕐 Timeline

| Date | What |
|---|---|
| 2026-10-21 | Code study of stock UT2004, WSUTComp, HexedNET; live rules queries of TUS servers; tick rate measurement from query phase |
| 2026-10-22 | NetBench built (scripted target, headless shooter, `tc netem`), TRUNET per-shot telemetry; first result: everyone loses 25–30 % of headshots |
| 2026-10-22 | TRUnet v1 (broken) and v2 (no gain): delayed-shot aim handling, dropped |
| 2026-10-22/23 | Night set, 8 netcodes, 45,757 shots, 4 bench instances in parallel; TRUnet v3/v4 head search + tolerance |
| 2026-10-23 | Morning + equalize sets: v5 (2.0× head), v6 (10 UU body), tick 120; v7 validation (88 runs) |
| **2026-10-23 17:46** | **TRUnet v7 live** (`TRUUTComp_v4`), with per-player abuse monitoring in ut-admin |
| 2026-10-25/26 | Final 9-netcode set: 443 runs, 145,643 shots, ghost-hit and smoothness tests |
| 2026-11-30 | This write-up |
