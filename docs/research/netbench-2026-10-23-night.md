# NetBench: night measurement 22/23 Oct 2026

> [!WARNING]
> **Historical snapshot (October 2026) — superseded, see live data at [therealunreal.net/netcode](https://therealunreal.net/netcode/).**
> The netcode versions, bench version and numbers here are from October 2026 and no longer current. Kept as a record; quote current results only from the live data.

Lightning Gun hit registration for eight netcodes, measured simultaneously on four bench instances (01:50–06:42). Tool and methodology: `tools/netbench/README.md`. Data: `~/netbench-results/sets/20261022-2349*`, `20261022-2350*` (the machine the measurements run from), progress and comparison in ut-admin (https://ut-admin.example/netbench).

## Conditions

- 112 runs of 600 s each, **45,757 shots**, 0 failed runs, server tick 90 Hz, client fps 244–250.
- 7 scenarios × 2 repetitions (different seeds), all netcodes of each scenario at the same time (4 instances in parallel, each client with its own game directory).
- `pl-*` = the target is a second client (player) with its own network and its own movement; `bot-*` = scripted target on the server. `jit` = 25 ± 8 ms + 0.5 % loss on both clients, `bad` = pareto 30 ± 15 ms + 1 % burst loss, `0` = no added latency (real route ~17 ms), `move` = the shooter strafes and dodges.
- Unreg = a shot the client saw as a hit that the server did not count. Headshot lost = the client saw a head hit, the server gave only body damage or nothing.

## Netcode

| name | what it is |
|---|---|
| WSUTComp+ | official WSUTComp V30 netcode, our build with TRUNET telemetry (measures the same as the official one) |
| MiA NewNet | MiA_NewNetv4 (third-party package, bench only): rewind = measured delay + 1.75 ticks, one trace, no search |
| TUS Legacy | formula from TUS TAMv45 built on WSUTComp+: + 1.75 ticks, no search |
| TUS Clamp | TAMv45 "Clamp": integer `clamp()` to ping/4 → buffer 0, no search |
| … + search | the same with the ±time search from WSUTComp (our hybrid for comparison) |
| TRUnet v4 | WSUTComp+ + headshot: ±time search for the head and a tolerance of 1.5 head radii if the client saw a headshot |
| HexedNET | HexedNET v10rc1 (release, default settings) |

## Results (%, ~820 shots per cell, 95% interval in the data)

| scenario | WSUTComp+ | MiA | TUS Leg. | TUS Leg.+s | TUS Clamp | TUS Clamp+s | TRUnet v4 | HexedNET |
|---|---|---|---|---|---|---|---|---|
| body, player, jitter | 0.0 | 0.4 | 1.1 | 0.5 | 0.7 | 0.1 | 0.2 | 0.9 |
| body, player, bad network | 0.1 | 0.6 | 1.5 | 0.1 | 1.0 | 0.1 | 0.6 | 0.5 |
| body, player, no latency | 0.1 | 0.5 | 0.9 | 0.1 | 1.0 | 0.2 | 0.2 | 0.2 |
| body, player, shooter moving | 0.4 | 0.4 | 1.5 | 0.2 | 1.2 | 0.4 | 0.6 | 0.9 |
| body, bot, jitter | 0.4 | 0.5 | 1.1 | 0.7 | 1.6 | 0.4 | 0.2 | 1.4 |
| head aim, whole shot lost (player) | 0.6 | 3.3 | 3.4 | 0.2 | 6.5 | 0.2 | 0.4 | 0.9 |
| head aim, whole shot lost (bot) | 0.9 | 3.0 | 4.0 | 0.7 | 9.8 | 0.7 | 0.5 | 2.0 |
| **headshot lost** (player) | 26.3 | 47.2 | 29.5 | 37.9 | 29.2 | 28.6 | **7.8** | 28.8 |
| **headshot lost** (bot) | 31.3 | 45.1 | 39.0 | 36.4 | 33.7 | 34.6 | **12.0** | 35.3 |

## Conclusions

1. **Netcodes without the ±time search (TUS, MiA) lose 3–10 % of head-aimed shots completely** (the beam passes through the head, no damage: a typical "unreg"). The same TUS formula with the search: 0.2–0.7 %. On the body without the search 1–1.6 %, with it 0.1–0.4 %. This is the most likely explanation for the complaints about unregs on TUS.
2. **WSUTComp(+) is practically zero on the body (0.0–0.4 %)**, TRUnet v4 the same within noise (v4 does not change the body).
3. **TRUnet v4 loses 4–5× fewer headshots than all the others** (8–12 % vs 26–47 %), even with a player as the target and jitter. All netcodes lose headshots because of the made-up head pose on the dedicated server, not because of lag.
4. A larger rewind buffer (MiA, TUS Legacy: +1.75 ticks) makes headshots worse (39–47 %).
5. Telemetry of the remaining body unregs: mostly the target in the air (jump, dodge), where the client's extrapolation showed a position the server never had; no time shift will find it. Hence TRUnet v6 (body tolerance, in testing).

## Caveats

- One shooter and one target, so the server is without the load of 10–16 players; DM instead of TAM (same NewNet weapons).
- The shooter aims perfectly at what the client displays; a real player misses more, but unregs are counted only from shots the client saw as a hit.
- All clients see the same player model as the server; forced models (UTComp) will make headshots worse in reality, not measured yet.
- `TUS Clamp`/`Legacy` are formulas from TAMv45 ported to WSUTComp+, not the TUS package itself.

## Follow-up morning set (06:45–08:34, 4 parts simultaneously, ~410 shots per run)

| question | result |
|---|---|
| **Stock vs WSUTComp+, player as target** | Stock: unreg **13.1 %** (jitter), **13.6 %** (bad network), **18.6 %** (shooter moving), 0.7 % (no latency); head aim: 19.1 % of shots lost, **68.5 % of headshots lost**. WSUTComp+ at the same time: 0.0–1.2 %, headshots 22.5 %. |
| **Tick 120 vs 90** (WSUTComp+, body) | 120 Hz: 1 unreg out of 1,638 shots (0.06 %); 90 Hz: 8 out of 1,644 (0.5 %). The share of "deferred" shots (`rep0`) dropped from ~97 % to ~45 %. Headshots unchanged (25.6 % vs 22.5 %). Promising, small number of shots, server CPU with 16 players not verified. |
| **TRUnet v4 (1.5 radii) vs v5 (2.0)**, headshots | v5 loses fewer: player/jitter 1.7 % vs 5.1 %, player moving 4.4 % vs 5.9 %, bad network 3.7 % vs 6.4 %, bot 6.9 % vs 11.8 %. Body unchanged. Larger tolerance = more trust in the client. |
| **TRUnet v6 (body tolerance) vs WSUTComp+** | v6: 0 unregs out of 2,051 shots, WSUTComp+: 7 out of 2,046. ~~The tolerance did not apply even once~~ **Correction (late morning):** it applied 7× (`res=TOL` in the server log); `analyze.py` did not count the `TOL` result in the summary, which is why it was missing from the report and from ut-admin. See the balancing set below. Headshots v6 4.6–8.1 % (like v4). |

### What this means for the live server

1. **Ping compensation is essential**: without it (Stock), with a player and jitter, 13–19 % unregs and 68 % of headshots lost.
2. **Tick 120 looks like a cheap improvement** for the body (fewer deferred shots); verify with a longer run and CPU load with 16 players.
3. **Headshots**: TRUnet v4 (verified, 6–12 % loss) or v5 (2–7 %, more trust in the client). The decision on the degree of trust is up to the operator.
4. ~~TRUnet v6 brings no measurable effect~~ (wrong conclusion due to the missing `TOL` in the summary, see below).

## Balancing set (10:58–12:22, 4 parts simultaneously) and summary of all data

Goal: the same amount of data for all netcodes. 31 runs of 600 s each (0 failed): TRUnet v6 and v5 topped up to 2 runs in each of the 7 shared scenarios, the "bad network" and "shooter moving" headshot scenarios to 2 runs for v4, v5, v6 and WSUTComp+. Stock left out (clearly the worst), TRUnet v1–v3 ignored. Total data: night + morning + late morning, 183 runs with bench `TRUNetBench_t16`; summary by the script `tools/netbench/pooled.py`.

### Pooled results (95% interval)

Unreg, 9 scenarios shared by our builds (90 Hz):

| netcode | unreg | shots |
|---|---|---|
| **TRUnet v6** | **0.05 %** [0.02–0.14] | 7,371 |
| TRUnet v4 | 0.33 % [0.23–0.47] | 8,596 |
| TRUnet v5 | 0.35 % [0.24–0.52] | 7,377 |
| WSUTComp+ | 0.38 % [0.29–0.50] | 13,111 |

Headshot lost, 4 headshot scenarios shared by our builds:

| netcode | headshot lost | headshots |
|---|---|---|
| **TRUnet v5** | **4.5 %** [3.8–5.2] | 3,272 |
| TRUnet v6 | 7.9 % [7.0–8.8] | 3,266 |
| TRUnet v4 | 8.2 % [7.4–9.1] | 4,083 |
| WSUTComp+ | 23.6 % [22.4–24.9] | 4,489 |

All 10 netcodes, scenarios that all of them have (unreg 7, headshot 2): unreg v6 0.05 %, TUS Clamp+s 0.31 %, v5 0.33 %, v4 0.37 %, TUS Legacy+s 0.38 %, WSUTComp+ 0.39 %, HexedNET 0.95 %, MiA 1.24 %, TUS Legacy 1.92 %, TUS Clamp 3.11 %. Headshot lost: v5 5.4 %, v6 8.9 %, v4 9.4 %, WSUTComp+ 26.2 %, TUS Clamp(+s) 31.5 %, HexedNET 32.0 %, TUS Legacy 34.3 %, TUS Legacy+s 37.1 %, MiA 46.2 %.

### Why (TRUNET telemetry)

- **Body**: in v6 the 10 uu tolerance saved **22 shots** (`TOL`), 3 unregs remained with nearest misses (`md`) of 13, 141 and 154 uu. v4/v5/WSUTComp+ have 23–48 unregs, all with the first hit into the world (`first=W`), target half on the ground, half in the air. So the tolerance catches most of the remaining unregs; the rest is far away and a larger tolerance would not save it (only 13 uu would be worth considering).
- **Head**: lost headshots in v4 have a median beam distance from the head estimate (`hd`) of 18 uu, half would pass with a tolerance of 2.0 radii, and that is exactly what v5 shows (4.5 % vs 8.2 %). In v5 the remaining losses have a median of 23 uu, 2/3 with the target in the air; enlarging the tolerance further would mean granting the head to a beam that goes past the head, and the abuse risk grows faster than the benefit.
- The head tolerance (v5) and body tolerance (v6) are independent of each other (different code branches, both only for shots the client saw as a hit), so the effects should add up.

### Recommendations

1. **Build TRUnet v7 = v4 + head tolerance 2.0 radii (v5, patch 0006) + body tolerance 10 uu (v6, patch 0007).** Expectation: unreg ~0.05 %, headshots lost ~4.5 % (WSUTComp today 0.4 % and 24 %).
2. **Verify v7 with one set** (~1 h, 4 benches): v7 in 9 scenarios × 2 and WSUTComp+ as the reference at the same time. Go through `TOL` and `hd` in the telemetry.
3. **Before deploying to the live server**: the tolerance trusts the client's claim ("I saw a hit"), a modified client could send it always. The limit is fixed (10 uu from the body, 2 head radii), but on the live server monitor the per-player share of `TOL` and tolerance headshots in ut-admin (bench: `TOL` ~0.3 % of shots); a markedly higher share for one player = suspicion.
4. **Load**: the bench is 1 on 1. Before deployment, a short test with a full server (CPU, tick) and a longer verification of tick 120 (so far only 1 run per scenario, promising for the body, CPU not verified).
5. **Stop**: Stock, MiA, TUS and HexedNET are measured enough (all worse than WSUTComp on headshots, and without the ±time search also on the body); do not test v5 and v6 separately any more, only v7.

## TRUnet v7 verification set (13:21–17:11)

**TRUnet v7** = v6 with a head tolerance of 2.0 radii, i.e. the head tolerance from v5 + the 10 uu body tolerance from v6 (`mod/patches-wip/0008-trunet-v7-head-2.0-body-tolerance.patch`, bench build `TRUUTComp_t35`).

- 88 runs of 600 s each, 0 failed. 11 scenarios (the existing 9 + bad network with the shooter moving, body and head) × 2 new seeds.
- In each round v7, v6, v5 and WSUTComp+ (= the netcode of today's live server) ran **simultaneously**, the netcodes rotated between the bench instances. Per netcode ~9,000 shots, ~4,100 headshots.
- **Damage lost** (new overall metric, also in ut-admin as "overall"): the share of damage the client saw and the server did not award; LG body 70, head 140, an unreg loses the whole shot, a lost headshot half: (unregs + lost headshots) / (seen hits + seen headshots).

| netcode | unreg | headshot lost | damage lost |
|---|---|---|---|
| **TRUnet v7** | **0.17 %** [0.10–0.27] | **4.9 %** [4.3–5.6] | **1.64 %** [1.44–1.87] |
| TRUnet v5 | 0.36 % [0.25–0.50] | 4.2 % [3.6–4.8] | 1.54 % [1.35–1.77] |
| TRUnet v6 | 0.13 % [0.08–0.23] | 6.9 % [6.2–7.7] | 2.24 % [2.00–2.51] |
| WSUTComp+ (live) | 0.48 % [0.35–0.64] | 27.0 % [25.6–28.4] | 8.74 % [8.27–9.24] |

With all of the day's data (271 runs, 9 shared scenarios): unreg v6 0.09 %, v7 0.14 %, v4 0.33 %, v5 0.35 %, WSUTComp+ 0.41 %; headshot lost v5 4.3 %, v7 4.9 %, v6 7.5 %, v4 8.2 %, WSUTComp+ 24.8 %; damage lost v5 1.57 %, v7 1.61 %, v6 2.37 %, v4 2.87 %, WSUTComp+ 7.11 %.

### Conclusion

1. **v7 is the only build in the best group on both metrics**: unregs like v6 (half compared to v5 and WSUTComp+), headshots like v5 (the intervals overlap). In none of the 11 scenarios is it clearly worse than v5, v6 or WSUTComp+.
2. **Compared to today's live server** (WSUTComp+): damage lost **5.3× lower** (1.6 % vs 8.7 %), headshots lost 27 % → 5 %, unregs 0.48 % → 0.17 %.
3. Overall (damage lost), v7 is statistically as good as v5: the metric is driven by headshots, unregs are a small part. On top of that, v7 removes roughly half of the unregs compared to v5 (a whole lost shot, the most frustrating case).
4. v7 headshots come out 0.6–0.7 pp worse than v5, in both data sets, but within noise (z ≈ 1.6). There is no mechanism in the code: the body tolerance is called only when the server found no hit, so it does not affect shots that hit the body instead of the head.
5. Remaining unregs in v7 (11): misses of 10–36 uu (6) and 120–300 uu (5), always with the first trace into the world (`first=W`); a larger body tolerance would add only a few shots and more trust in the client.

### Recommendation for the live server

**Deploy TRUnet v7** (live name `TRUUTComp_v4`, built from the state of today's v3 deployment + patch 0008). Before / with the deployment:

1. **Abuse monitoring**: both tolerances trust the client's claim ("I saw a hit"). The limit is fixed (10 uu from the body, 2 head radii), but a modified client could send the claim always. The live telemetry in ut-admin does not yet count `TOL` or tolerance headshots → add the per-player share of `TOL` and tolerance headshots (bench v7: `TOL` 0.36 % of shots; headshots granted only by the additional check, `hd` ≥ 0, ~24 % of seen headshots) and flag significant deviations.
2. **Load**: the bench is 1 on 1; after deployment monitor the server tick and CPU on a full server (the body tolerance adds ~13 rewinds and distance calculations, no trace, only for shots the server did not find, i.e. < 1 % of shots).
3. **Rollback**: `deploy-fork.sh TRUTAM_v3 TRUUTComp_v3` (same procedure as before).
4. Do not test v4–v6 separately any more; the next benchmark only with a new idea (e.g. tick 120 with a longer run).

### Deployed

23 Oct 2026 17:46: **TRUnet v7 on the live server** as `TRUTAM_v4` + `TRUUTComp_v4` (= v3 + patch 0008). The package was verified beforehand on the bench (0 unregs, 1.5 % headshots lost) and after deployment by connecting a headless client (download from the redirect, no errors). ut-admin: the live LG telemetry has bench TRUnet v7 as reference (and WSUTComp for comparison) and tolerance abuse monitoring (per-player share of `TOL` and tolerance headshots). Rollback: `deploy-fork.sh TRUTAM_v3 TRUUTComp_v3`.
