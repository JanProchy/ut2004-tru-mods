# NetBench: Automated UT2004 Netcode Benchmark

Repeatable benchmark measuring hit registration, movement smoothness, all 22 weapon fire modes, and lying-client server validation across 13 UT2004 netcodes (Stock, WSUTComp V34, UTComp v20, UTComp 1.8b, HexedNET, NetcodePlus, F51 HitReg, MiA NewNet, TUS modes, and TRUnet). Live results: [therealunreal.net/netcode/](https://therealunreal.net/netcode/).

Bench t21 extends it to every weapon and fire mode (hit registration, projectile sync, knockback, shield angle, translocator); see [All Weapons](#all-weapons-bench-t21) and the design doc [`docs/netbench/universal-benchmark.md`](../../docs/netbench/universal-benchmark.md).

## How It Works

Game version: server (`/opt/ut2004-bench*`) and clients (`~/ut2004-client*`) run **OldUnreal 3374 Preview 23** (md5 of `Engine.so`/`UCC` matches the `Linux-094b94dc` release asset). The public servers (`/opt/ut2004`) are on 3374 RC3; the bench copy was made earlier and was not upgraded, so results stay comparable.

- **Server** (netcup, isolated `/opt/ut2004-bench`, port `7807/udp`, unlisted): DeathMatch with `TRUNetBench_tN.NBMut`, optionally with `TRUUTComp_tN.MutUTComp` (NewNet lag compensation).
  - Finds a clear line-of-sight pair of spots (`NBSPOT`) and spawns the shooter and a seeded scripted target (`NBTarget`) that strafes, dodges, and jumps reproducibly.
  - Damage is zeroed (`NBRules`); every server hit is logged as `NBHIT`.
- **Client** (Docker `ut2004-netbench`, null renderer, optional outbound `tc netem`): `NBClient` aims at the target's body or animated head bone each frame and fires only when its own trace hits (`NBSHOT`).
- **Metrics**: `unreg` = client-seen hits minus server-registered hits; `head_lost` = client-seen headshots minus server headshots (95% Wilson CI). With NewNet, fork telemetry (`TRUNET`) logs the exact reason for every shot.
- **Shooter movement (`MOVE=<seed>`)**: `NBMoveInteraction` drives `aStrafe` with dodges through normal client prediction and `ServerMove`.
- **Movement smoothness (`aim=move`, bench t20+)**: a second client (`BenchTarget`) runs through all TAM movement maneuvers while an observer (`Bench`) measures position snaps (`>= 10 uu`, `NBSmooth` → `snaps_min`).
- **Lying client (`aim=lie-*`, bench t22+)**: a run counts for a test only when its bench (`run.txt` `pb=`) is at least `LIE_MIN_BENCH` in `suite.py` (lie-body t24+ holds aim until server acknowledgement and shuffles both sides of each gap in blocks of 12, lie-high t23+: under t22 the target could jump). Older runs are never pooled or shown; the page marks such a cell "re-run pending" (`showcase-lie.py`, `pending` field). The Client trust table and the trust score pool Lightning Gun runs only; the shock and classic-sniper lies (std1 rows `lie-*-shock-s*`, `lie-*-sniper-s*`) go to `LIE.weapons` (the tab's Other weapons table) and `showcase-lie.py --dry` / `--weapons-json`. `scen-lie-rerun.txt` re-runs the t22 lie-high cells.

## Usage

```bash
docker build -t ut2004-client-shots tools/client-shots      # once
docker build -t ut2004-netbench tools/netbench               # once
ssh ut2004 'sudo bash /tmp/netbench/build.sh TRUNetBench_t7' # after editing Classes
bash tools/netbench/run.sh newnet-body newnet body 300 "delay 25ms 8ms distribution normal loss 0.5%" 3
bash tools/netbench/matrix.sh 300                            # all scenarios from scenarios.txt
```

- `run.sh <label> <newnet|stock> <body|head|miss|move|feet|self|block|knock> <seconds> ["netem"] [seed] [tick] [map]`; `WEAPON=<id>` picks the weapon profile (default `lg`).
- Output: `~/netbench-results/<ts>-<label>/` (`client.log`, `server.log`, `result.txt`, `result.json`, `run.txt`, `netem.txt`, `client-net.txt` with the client's interface byte counters).
- Re-analyze a run: `python3 -I tools/netbench/analyze.py <dir>`.
- `NB_NO_FEED=1 bash tools/netbench/matrix.sh …` keeps a test set local: `status.json` is written to the set dir but not pushed to netcup, so the set does not appear in ut-admin.
- Stop bench server: `ssh ut2004 'sudo bash /tmp/netbench/server-bench.sh stop'`.

## All Weapons (bench t21)

- Scenario files take a 10th column, `weapon` (empty = `lg`): `label mode aim netem seed package move target tick weapon`.
- Profiles: `lg sniper shock shock-alt combo mini mini-alt ar ar-alt link link-alt flak flak-alt rocket rocket-alt bio bio-alt shield trans mine gl avril redeemer`.
- Aims added in t21: `feet` (splash), `self` (own knockback), `block` (shield protection angle), `knock` (knockback from another player, needs a human target).
- `run.sh` picks `TRUNetBench_t21` for weapon runs and the new aims (`PB=` overrides).
- Sets: `scen-weapons-smoke-{1..4}.txt` (clean network, one file per bench instance and netcode) and `scen-weapons-{1..4}.txt` (jitter and bad network).
- `result.json` of t21 runs has `schema: 2`, `scenario_id`, `cond`, `cond_fp` and `w` (profile, metrics with 95 % intervals, warnings); `analyze.py` prints them. Older runs are analysed as before.
- Export and compare across runs, sets and netcodes:

```bash
python3 -I tools/netbench/export.py rows --csv all.csv ~/netbench-results             # one row per run x metric
python3 -I tools/netbench/export.py compare --anchor stock ~/netbench-results/sets/<set>  # pooled per condition, diff to the anchor
```

- The "All Weapons" tab of `docs/netbench-showcase.html` (public: /netcode/) gets its data from `showcase-weapons.py`. It pools the schema-2 runs per scenario and netcode and rewrites the line between the `WEAPONS` markers:

```bash
python3 -I tools/netbench/showcase-weapons.py --since 20261130-2201 --latest ~/netbench-results   # --bench TRUNetBench_t21, --dry
```

`--latest` keeps only the newest run of each label, so a re-run after a bench fix replaces the earlier run. After a `wmetrics.py` change, re-run `analyze.py` on the runs first; `result.json` holds the computed metrics.

## Standard suite (published results)

The page compares netcodes on a fixed suite (`suite-std1.txt`: 76 core LG runs + 62 weapon runs + 14 trust runs + 13 network runs, 240 s each, matched game seeds and independent network draws) over the netcodes of `lineup.json`. `suite.py status` shows each netcode's coverage. `publish.sh` (`ut-netbench-publish.timer`) swaps a netcode to the suite's numbers once its part is complete. A new netcode version: queue it again in ut-admin → **Standard suite**. Details: `docs/netbench/universal-benchmark.md`, "Standard suite".

`lineup.json` prose (`tag`, `desc`, `pros`, `cons`) describes each netcode's mechanism only; the numbers come from the measured data. Check it after editing the lineup (exit 1 lists every hardcoded percentage):

```bash
python3 -I tools/netbench/lint-lineup.py            # or: lint-lineup.py path/to/lineup.json
```

```bash
systemctl --user enable --now ut-netbench-publish.timer   # units: tools/netbench/ut-netbench-publish.{service,timer}
```

## Server profiles (netcode config variants)

A *profile* is a set of server settings of one netcode, run as a config variant `Package.Class__<profile>` with
`netcodes/<Package>__<profile>.ini` (see `netcodes/README.md`); the ini is installed on the bench server only.
`UTCompv20__nn` is the bench default (MaxHitscanRewind 0.125); `UTCompv20__fleet` has the rewind cap of production
UTComp v20 2.1.1 servers (MaxHitscanRewind 0.200). Classic Sniper, Minigun, Link, Assault Rifle, Super Shock and Shield
read the cap. Lightning Gun and Shock primary retain the K4 time search with 350 ms of pawn history.
In [2.1.1](https://github.com/viperozza/utcomp20-server/releases/tag/v2.1.1), `UTCompv20_StrictShockBeamFire`
passes the claim and rewind time through to `NewNet_ShockBeamFire`. The similarly named Super Shock wrapper
clears the claim and clamps the rewind. Treat Shock primary as a control for run variation when comparing caps.
Use Classic Sniper to measure sensitivity to the cap. The fleet's `MaxSavedMoves=1500` is left out: it is a
client-side move-buffer setting (`ModernPlayer`, read in `GetFreeMoveEx`/`ReplicateMove`, never replicated) that a
server ini cannot set and that does not affect hit registration. The historical 52-row file omitted the second profile's 16 LG runs. The completed 68-row study is inconclusive. The two profiles ran on different instances for every cap comparison and even the Shock control diverged. Use the paired plan below.

Profiles never pool: every result is keyed by netcode = package plus variant (`UTCompv20__nn` vs `UTCompv20__fleet`,
`export.py` netcode column, `suite.py`, `showcase-*.py`). `wmetrics.conditions()` / `cond_fp` deliberately leaves the
netcode out (it says which runs of *different* netcodes compare); it includes bench, tick, fps and netspeed, so the 100 Hz
runs also never share a `cond_fp` with the 90 Hz suite. The fleet file's labels end in `-t100`, so `suite.py` (label + tick)
and `showcase-highping.py` (label suffix `-lag-*-100-s1`) never take them for the published 90 Hz suite.

## Ghost hits against miss distance (`ghost-curve.py`)

The miss aim shoots a uniform 2–30 uu past the collision cylinder, so the published ghost % is an average over that ramp.
`ghost-curve.py` bins the client-missed shots by gap (2–5, 5–10, 10–15, 15–20, 20–30 uu) per netcode and tick with Wilson
intervals, and adds a half-normal re-weighted ghost % (`--sigma`, default 8 uu, an assumed aim-error spread) next to the
uniform average. It needs the per-shot server log of bench t21+ (`NBSSHOT`/`NBDMG`); the LG lag-test miss runs of std1 run
on t19 and are skipped. `python3 -I ghost-curve.py --self-test` checks it on synthetic data.

```bash
python3 -I tools/netbench/ghost-curve.py ~/netbench-results --weapon lg --json ghost.json --md ghost.md
```

## Running from `ut-admin` (Runner)

`ut-admin` → **Benchmark → Start a session** queues scenario sets or single runs. `runner.py` (`ut-netbench-runner.service`) polls `POST $UT_ADMIN_URL/api/runner/next` every 30 s, runs `matrix.sh` / `run.sh`, pushes live progress via `status.py` to netcup (`/var/lib/ut-netbench/status.json`), and reports completion to `POST /api/runner/done`. While a bench run started by hand is going, the runner takes no job; it sends those runs to `POST /api/runner/ping` once a minute, so the ut-admin queue shows them as running. A standard-suite job (`std1-<slug>…`) of a netcode that is no longer in `lineup.json` is reported failed without running.

`reports-sync.py` (called by `publish.sh`) moves the "newer version" reports of the page's Netcodes tab from the web server to ut-admin (`--dry` prints them).

## `TRUNET` Shot Telemetry (`mod/patches/wsutcomp/0002-shot-telemetry.patch`)

One server log line per NewNet LG shot:

| Field | Meaning |
|---|---|
| `bel`, `belh` | Client believed hit / client believed headshot |
| `res` | `HIT`, `FIX` (matched via time search), `UNREG`, `GHOST`, `REV`, `MISS` |
| `head` | Server registered headshot |
| `first` | First trace hit (`B` target, `P` other pawn, `W` world, `N` none) |
| `fix` | Time-search offset in ms |
| `pdt`, `adt` | Rewind time in ms, average server tick in ms |
| `dly`, `dlyms` | Refire-timer delay wait in ms |
| `rep`, `err` | Server used client eye/aim; distance between client and server eye in uu (`-1` if delayed) |
| `ping`, `sv`, `sph`, `vv`, `vph`, `dist` | Shooter ping, shooter/victim speed and physics, distance |

## Isolated verification batches

Run `python3 -I tools/netbench/reruns.py ~/netbench-staged` on the runner to write a new plan from current coverage. The destination must be new and outside the results and scripts directories. Generation never starts a match. Review the counts and manifest before starting. The batches are independent.

- `fleet` schedules all 34 profiles under both caps on each of four instances, 272 joins. Each scenario gets two AB and two BA pairs. Compare paired differences by instance and game seed. Examine Shock primary and Lightning Gun controls before interpreting Classic Sniper. Treat divergent controls as inconclusive.
- `network` repeats the eight scored network entries for each current package on every instance. Show per-join results and spread. Keep the existing standard ranking until a scoring revision specifies how to aggregate repeats.
- `pilot` fills the eight original 120 Hz scenarios on the current lineup. `core` fills the rest of the 76 hitreg and movement rows. `weapons` covers the separate 62 weapon rows. These three batches are disjoint. Regenerate after lineup changes. The study excludes trust and network.
- The Netcodes tab and both exports summarize 90 and 120 Hz separately. Within each sample, require every pair on the current package with matching game seeds, conditions and bench version. Each nominal tick must be within 5% of its measured rate. Shot cells require 30 attempts and movement cells a minute of exposure per run. Pilot observations have no ranking or significance verdict.

The first two batches match the requested netem seed across packages within each instance and scenario. Each direction has its own seed. Actual packet timings can still differ. The plan makes no loaded-server prediction.

For Fleet and Network reruns, use ut-admin scenario sets named `review-fleet-YYYYMMDD` or `review-network-YYYYMMDD`. Import the four generated parts in order and queue at 240 seconds. The normal runner keeps Live, Sessions and the queue updated. It saves the exact plan and results in `~/netbench-reviews/<job-id>/` and runs the same checks before reporting success. This keeps the public archive separate. Never also launch the same batch manually.

For a deliberately offline test without admin visibility, first ensure the normal queue runner is inactive and no bench jobs are running. From the same checkout use `bash tools/netbench/run-staged.sh ~/netbench-staged fleet` (or `network`, `pilot`, `core`, `weapons`). The launcher checks plan hashes, reserves a separate output directory, sets `NB_NO_FEED=1` and runs the four parts. Never run two batches concurrently. Keep the normal runner inactive until the batch finishes.

`check-staged.py` checks planned joins, recorded network seeds and the installed v20 cap. Movement requires a nonnegative snap count and at least 60 seconds of observation. Weapon trials require client and server shots and a reported outcome for the selected weapon and aim. It flags average server tick drift above 5% for review, then writes per-join `results-<batch>/joins.csv`. A partial CSV can accompany a nonzero exit. Inspect failures before interpreting results. Recheck with `python3 -I tools/netbench/check-staged.py ~/netbench-staged fleet`. Publication and promotion are separate decisions. No staged run replaces a public row.
