# 📊 Final benchmark: 9 netcodes, 145,643 LG shots

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Back to [overview](README.md). Method: [02 NetBench method](02-netbench-method.md). Interactive version of the same data: repo `docs/netbench-showcase.html`.

---

## Conditions

- Set "final", **25 Oct 2026 14:01 → 26 Oct 2026 ~10:00**, bench `TRUNetBench_t19`, 4 bench instances in parallel.
- **443 runs × 600 s, 145,643 shots** (~15–17k per netcode), 90 Hz server tick (smoothness also at 120 Hz).
- Every netcode ran the same scenarios with the same seeds, rotated across bench instances.

## Netcodes

| Netcode | Package | What it is |
|---|---|---|
| **TRUnet v7** | `TRUUTComp_t35` | WSUTComp + headshot search, 2.0× head and 10 UU body tolerance, client-gated ([03 TRUnet versions](03-trunet-versions.md)) |
| WSUTComp | `WSUTComp_V30` | Official UTComp V30 (zenakuten): NewNet rewind + ±time believed-hit search + revocation |
| HexedNET | `HexedNETv10rc1` | hexengraf, release defaults: smoothed-RTT rewind, narrow ±1 tick search on the claimed target |
| TUS Legacy (1.75 × DT) | `TRUUTComp_t30` | TUS formula on WSUTComp+: delay + 1.75 ticks, search off |
| TUS Softmax Buffer | `TRUUTComp_t92` | TUS formula on WSUTComp+: logistic buffer on (quarter-scaled) ping, search off, MinPuffer assumed 0 |
| TUS Clamp Mode Ultra | `TRUUTComp_t91` | TUS formula copied literally: integer clamp bug, adds 0 ms, search off |
| TUS Clamp Mode | `TRUUTComp_t32` | Same integer clamp bug, adds 0 ms, search off |
| MiA NewNet | `MiA_NewNetv4` | Third party (UTComp 1.7/1.8 base): delay + 1.75 ticks, one check, search commented out |
| Stock | – | UT2004 without ping compensation |

Code details: [05 Other netcodes](05-other-netcodes.md).

## Overall ranking

Scored columns pool **the latest run per scenario over the scenarios every netcode measured** (11 damage scenarios, 2 ghost scenarios); 95 % Wilson intervals in brackets. Reference columns (unreg, dropped headshots) pool **all** runs weighted by shots.

| # | Netcode | Damage lost | Ghost hits | Unreg | Dropped headshots |
|---|---|---|---|---|---|
| 1 | **TRUnet v7** | **1.24 %** [1.00–1.54] | 0.76 % [0.35–1.63] ≈ | **0.09 %** (n = 13,503) | **3.71 %** (n = 6,123) |
| 2 | WSUTComp | 7.41 % [6.80–8.07] | 1.00 % [0.51–1.96] ≈ | 0.39 % | 24.3 % |
| 3 | HexedNET | 10.72 % [9.99–11.50] | **0.65 %** [0.28–1.50] 🏆 | 1.53 % | 29.2 % |
| 4 | TUS Legacy | 10.93 % [10.20–11.71] | 7.00 % [5.43–8.98] | 2.01 % | 30.0 % |
| 5 | TUS Softmax | 11.52 % [10.77–12.32] | 5.35 % [3.99–7.13] | 2.65 % | 30.5 % |
| 6 | TUS Clamp Ultra | 12.61 % [11.83–13.44] | 6.55 % [5.03–8.49] | 3.71 % | 29.4 % |
| 7 | TUS Clamp | 12.78 % [11.99–13.61] | 4.81 % [3.54–6.52] | 4.19 % | 30.8 % |
| 8 | MiA NewNet | 14.17 % [13.33–15.04] | 6.09 % [4.62–7.98] | 1.97 % | 42.1 % |
| 9 | Stock | 31.11 % [30.00–32.25] | 21.18 % [18.47–24.17] | 14.77 % | 63.4 % |

≈ = interval overlaps the winner. TRUnet v7, WSUTComp and HexedNET are statistically tied on ghost hits.

## Per scenario (all 3–4 repeats pooled)

### Unreg, body aim (%)

| Network | Shooter | Target | v7 | WSUT | Hexed | TUS Leg | TUS Soft | TUS C.Ult | TUS Clamp | MiA | Stock |
|---|---|---|---|---|---|---|---|---|---|---|---|
| clean | still | bot | 0.07 | 0.00 | 0.17 | 0.23 | 0.48 | 0.48 | 1.13 | 0.12 | 1.17 |
| 25±8 | still | bot | 0.07 | 0.07 | 2.47 | 0.90 | 1.57 | 1.77 | 1.87 | 0.40 | 10.87 |
| 25±8 | still | client | 0.13 | 0.07 | 0.70 | 0.73 | 1.15 | 0.97 | 0.70 | 0.13 | 16.77 |
| 25±8 | moving | client | 0.23 | 0.90 | 0.53 | 1.05 | 1.63 | 1.50 | 2.07 | 0.70 | 6.89 |
| 30±15 | still | client | 0.07 | 0.07 | 0.63 | 1.98 | 1.02 | 1.77 | 1.37 | 0.33 | 16.55 |
| 30±15 | moving | client | **0.00** | 0.73 | 1.10 | 1.63 | 1.97 | 1.40 | 2.10 | 1.03 | 13.19 |

### Dropped headshots, head aim (%)

| Network | Shooter | Target | v7 | WSUT | Hexed | TUS Leg | TUS Soft | TUS C.Ult | TUS Clamp | MiA | Stock |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 25±8 | still | bot | **5.8** | 30.4 | 37.7 | 36.6 | 31.1 | 35.5 | 35.0 | 44.5 | 74.7 |
| 25±8 | still | client | **3.1** | 26.9 | 24.9 | 33.7 | 28.0 | 30.9 | 31.7 | 47.0 | 66.9 |
| 25±8 | moving | client | **4.1** | 21.8 | 24.2 | 25.9 | 32.5 | 25.1 | 27.9 | 39.2 | 62.3 |
| 30±15 | still | client | **3.1** | 23.2 | 38.9 | 37.8 | 28.6 | 28.6 | 30.2 | 46.9 | 70.1 |
| 30±15 | moving | client | **2.5** | 19.3 | 23.4 | 15.7 | 32.1 | 27.1 | 29.3 | 32.4 | 42.5 |

### Ghost hits, miss aim (%)

| Network | Shooter | v7 | WSUT | Hexed | TUS Leg | TUS Soft | TUS C.Ult | TUS Clamp | MiA | Stock |
|---|---|---|---|---|---|---|---|---|---|---|
| 25±8 | still | 0.30 | 0.27 | 0.70 | 7.30 | 4.43 | 5.93 | 7.13 | 9.37 | 21.75 |
| 30±15 | moving | 1.20 | 1.10 | 0.43 | 6.30 | 5.93 | 5.09 | 5.33 | 5.10 | 21.24 |

### Smoothness, snaps ≥ 10 UU per minute (lower = smoother)

| Network | Tick | v7 | WSUT | Hexed | MiA | Stock |
|---|---|---|---|---|---|---|
| clean | 90 Hz | 53.4 | 56.7 | 57.5 | 51.4 | 55.7 |
| clean | 120 Hz | 48.8 | 52.5 | – | – | – |
| 25±8 | 90 Hz | 54.1 | 54.9 | 56.0 | 53.7 | 52.7 |
| 25±8 | 120 Hz | 49.9 | 49.0 | – | – | – |
| 30±15 | 90 Hz | 53.2 | 52.4 | 53.2 | 52.4 | 51.3 |
| 30±15 | 120 Hz | 48.0 | 47.0 | – | – | – |

TUS builds share WSUTComp's movement code and were not measured separately.

## What the data says

1. **TRUnet v7 wins damage lost by a wide margin** (1.24 % vs 7.41 % for the next best) and wins every head scenario, without paying for it in ghost hits (tied with WSUTComp and HexedNET).
2. **Headshots dominate damage lost.** Body unregs are tiny for every NewNet with the ±time search; the 24–42 % dropped headshots are what separates netcodes.
3. **The ±time search matters for body shots and ghost hits.** The netcodes without it (TUS, MiA) have 2–4 % body unreg *and* 5–7 % ghost hits, because without the search there is also no revocation path. In the night set the same TUS formula **with** WSUTComp's search dropped to 0.1–0.4 % body unreg.
4. **HexedNET has the lowest ghost hits** but the narrow ±1 tick search costs body hits under jitter (2.47 % with a jittery bot target).
5. **Bigger rewind buffers hurt headshots**: MiA (+1.75 ticks) is the worst ping-compensated netcode at 42 %.
6. **Smoothness is a wash.** All NewNet variants are within ~5 snaps/min of each other at 90 Hz; differences between v7 and WSUTComp are run-to-run variance (same movement code). **120 Hz is ~8 % smoother** than 90 Hz.
7. **Stock is far behind** on every metric except smoothness: 1 in 7 LG hits and 2 in 3 headshots lost, and 1 in 5 deliberate misses still hits.

## Earlier sets (for context)

- **Night 22/23 Oct** (8 netcodes, 112 runs, 45,757 shots): TUS-style single check loses 3–10 % of head-aimed shots **entirely**; with search 0.2–0.7 %. TRUnet v4 loses 4–5× fewer headshots than everyone else.
- **Morning 23 Oct**: Stock with a client target loses 13–19 % of body hits and 68.5 % of headshots. **Tick 120 vs 90** (WSUTComp+, body): 1 unreg in 1,638 shots vs 8 in 1,644; delayed shots (`rep=0`) fell from ~97 % to ~45 %. Headshots unchanged. Promising, small sample, CPU under load not checked.
- **v7 validation** (88 runs, v7/v6/v5/WSUTComp+ at the same time, 11 scenarios × 2 seeds): v7 is the only build in the top group on both unreg and headshots.
