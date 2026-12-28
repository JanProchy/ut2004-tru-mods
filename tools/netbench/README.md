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
- **Duel (`aim=duel`, `duel-wall`, bench t26+)**: both players move and both clients measure the other one, their own corrections and the jumps in their own view.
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
- Audit the current standard suite with `python3 -I tools/netbench/replay.py ~/netbench-results`. It reads logs without rewriting results, reports field paths in JSON and exits nonzero on any difference or missing row. Compare `selection_vs_disk` (the selected summary versus its saved result) separately from `disk_vs_replay` (the saved result versus current analysis). A new field can explain a difference without changing the measurement.
- `python3 -I tools/netbench/analyze.py <dir>` **overwrites** that directory's result. Recompute on a staging copy and review the differences before promoting data.
- `NB_NO_FEED=1 bash tools/netbench/matrix.sh …` keeps a test set local: `status.json` is written to the set dir but not pushed to netcup, so the set does not appear in ut-admin.
- Stop bench server: `ssh ut2004 'sudo bash /tmp/netbench/server-bench.sh stop'`.

## All Weapons (bench t21)

- Scenario files take a 10th column, `weapon` (empty = `lg`): `label mode aim netem seed package move target tick weapon`.
- Profiles: `lg sniper shock shock-alt combo mini mini-alt ar ar-alt link link-alt flak flak-alt rocket rocket-alt bio bio-alt shield trans mine gl avril redeemer`.
- Aims added in t21: `feet` (splash), `self` (own knockback), `block` (shield protection angle), `knock` (knockback from another player, needs a human target).
- `run.sh` picks `TRUNetBench_t21` for weapon runs and the new aims, and `TRUNetBench_t36` for every test on DM-NetBench, except the shield gun rows, which run on `TRUNetBench_t37` (`PB=` overrides). DM-NetBench2 runs on `TRUNetBench_t38`.
- Suite `ride2` (`suite-ride2.txt`) runs on **DM-NetBench3**: the hall of DM-NetBench with a lift on the east side and two jump pads on the west side (`map/build.sh` builds it on Linux). `move-lift` and `move-pad` measure how smoothly a player on a lift or over jump pads is seen; `lift-body` and `lift-head` shoot at a player on the lift. The aims of the hall pick the same spots on both maps. Suite `ride` is the same rows on DM-NetBench2, which had the lift and the pads in sealed rooms of their own: `review-ride-v18` (22 December 2026) ran there, on the file without visible pads (sha256 `19e9082d17d1…`; the current one, `53c6d757c9f6…`, only adds decoration that cannot collide). Geometry never changes once results exist.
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

`--latest` keeps only the newest run of each label, so a re-run after a bench fix replaces the earlier run. After a `wmetrics.py` change, replay the archive and run `analyze.py` on staged copies first, since `result.json` holds the computed metrics.

## Standard suite (published results)

The page compares netcodes on a fixed suite (`suite-std1.txt`: 76 core LG runs + 62 weapon runs + 14 trust runs + 13 network runs + 32 matched Network runs (`net-*`, the cal7 study as suite rows), 240 s each, matched game seeds and independent network draws) over the netcodes of `lineup.json`. `suite.py status` shows each netcode's coverage. `publish.sh` (`ut-netbench-publish.timer`) swaps a netcode to the suite's numbers once its part is complete. A new netcode version: queue it again in ut-admin → **Standard suite**. Details: `docs/netbench/universal-benchmark.md`, "Standard suite".

`lineup.json` prose (`tag`, `desc`, `pros`, `cons`) describes each netcode's mechanism only; the numbers come from the measured data. Check it after editing the lineup (exit 1 lists every hardcoded percentage):

```bash
python3 -I tools/netbench/lint-lineup.py            # or: lint-lineup.py path/to/lineup.json
```

```bash
systemctl --user enable --now ut-netbench-publish.timer   # units: tools/netbench/ut-netbench-publish.{service,timer}
```

### One netcode in two hosts (`host_diff.py`)

The TRUnet core runs in our UTComp fork (`TRUUTComp_vN`) and in TUS TAM (`TAMv45_Alpha__truNN`). `host_diff.py compare
A B <archive>...` says whether two keys measured on the same suite rows register hits the same way: SAME, DIFFERENT or
UNDECIDED (more runs needed), with the families and rows behind it. Method, metrics and margins: the module docstring
and `docs/netbench/trunet-v17-measurement.md`. `host_diff.py plan` writes a review set of suite rows for both
netcodes (`scen-review-std2-host-*.txt` = ut-admin set `review-std2-host`, about 50 minutes on four benches): a quick
check of a candidate before the whole suite. Review sets stay off the page and out of coverage; `--all` pools them
with the suite runs.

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

## Compare with the previous version (`showcase-versions.py`)

`publish.sh` fills the page's `VERSIONS` block last: for every lineup netcode with a predecessor (`"was"`, per suite in
`"suites"`) the metrics and main weapon values that predecessor measured on the same suite. The page's own builders and
`scoring.py` compute them, so both versions follow the same rules. The page shows them behind "Compare with previous
version" (Netcodes tab, opened row in Results; direct link `#compare=<lineup key>`), `netbench.json` as
`previous_versions`. The block is rebuilt on every publish and never carried over.

A netcode has no comparison while the page still shows its previous version, when the predecessor lacks part of the
suite's lag rows, or with `"compare": false` in `lineup.json` (`"was"` is not an earlier version of the same netcode:
the TAMv45 modes, whose predecessors are rebuilds on WSUTComp). Parts the predecessor never ran show as not measured.

## Ghost hits against miss distance (`ghost-curve.py`)

The miss aim shoots a uniform 2–30 uu past the collision cylinder, so the published ghost % is an average over that ramp.
`ghost-curve.py` bins the client-missed shots by gap (2–5, 5–10, 10–15, 15–20, 20–30 uu) per netcode and tick with Wilson
intervals, and adds a half-normal re-weighted ghost % (`--sigma`, default 8 uu, an assumed aim-error spread) next to the
uniform average. It needs the per-shot server log of bench t21+ (`NBSSHOT`/`NBDMG`); the LG lag-test miss runs of std1 run
on t19 and are skipped. `python3 -I ghost-curve.py --self-test` checks it on synthetic data.

```bash
python3 -I tools/netbench/ghost-curve.py ~/netbench-results --weapon lg --json ghost.json --md ghost.md
```

## Lift study (`lift-study.sh`, bench t25)

Aims `lift-body`, `lift-head` and `lift-miss` (2–130 uu above the head): the bot target rides and jumps on the map's
first lift (a LiftCenter with a MyLift), the shooter stands at the spot that sees most of the lift travel. Shot lines
carry the target's lift state (`onlift=`, `lz=`).

```
LIFT_OUT=~/netbench-reviews/lift-20261216-r2 bash tools/netbench/lift-study.sh      # PLAN=lift-plan.txt by default
python3 -I tools/netbench/lift-analyze.py ~/netbench-reviews/lift-20261216-r2 --label lift- --md out.md
```

`lift-plan.txt` holds the 24 runs (4 netcodes × 3 aims × clean/jitter) over bench instances 2–4. `lift-study.sh` starts
one `lift-queue.sh` per instance, 40 s apart, and a `lift-status.py` beside each so the stream feed follows the set.
`lift-analyze.py` splits unregistered hits, lost headshots and ghost hits by target state (in the air, lift moving,
lift still) and, for ghosts, by miss gap. Results of 2026-12-16 (two rounds): `~/netbench-reviews/lift-20261216{,-r2}`
on the runner.

## Running from `ut-admin` (Runner)

`ut-admin` → **Benchmark → Start a session** queues scenario sets or single runs. `runner.py` (`ut-netbench-runner.service`) polls `POST $UT_ADMIN_URL/api/runner/next` every 30 s, runs `matrix.sh` / `run.sh`, pushes live progress via `status.py` to netcup (`/var/lib/ut-netbench/status.json`), and reports completion to `POST /api/runner/done`. While a bench run started by hand is going, the runner takes no job; it sends those runs to `POST /api/runner/ping` once a minute, so the ut-admin queue shows them as running. A standard-suite job (`std1-<slug>…`) of a netcode that is no longer in `lineup.json` is reported failed without running.

`reports-sync.py` (called by `publish.sh`) moves the "newer version" reports of the page's Netcodes tab from the web server to ut-admin (`--dry` prints them).

## `TRUNET` Shot Telemetry (`mod/patches/wsutcomp/0002-trunet.patch`)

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

### Timing pilot

The dated `review-timing-YYYYMMDD` set uses two parts on instances 2 and 3. Both run Stock, TRUnet v12, TRUnet v13 and UTComp v20 with both original 100 ms network draws, twice per draw. Each directional seed is fixed. Packet timing can still vary. Generate the parts from `timing.design()` in order, retaining the fields in `runner.FIELDS` and converting empty movement to null for the admin API. The runner compares the serialized rows with the design before launch. The package pins in `timing.sha256` apply to this study only. Use existing bench ports and dedicated client directories. The timing path skips firewall and shared redirect updates. Deploy the admin review exclusion before using the live feed.

Validate with `python3 -I tools/netbench/timing.py ~/netbench-reviews/<job-id>`. A complete design produces one CSV row per connection. The validator checks package evidence, all four shaped directions, the game seed and settings, observed rates, shot continuity and the result recomputed from logs. A missing join or unexplained mismatch stops the export. Keep the failed records for inspection.

Early and late windows are the first and last 30 server shot events. Excess is the median of each event's rewind estimate minus reported ping. Elapsed shift compares the change in median server-minus-client event time between windows, pairing events in order. Absolute clocks can have different origins. This diagnostic assumes one event per shot. It cannot separate server scheduling delays from clock drift. The 350 ms columns use TRUnet's default history length as a reference. Blank timing values mean the package lacks this telemetry. Keep this study separate from scoring.

### Reviewing motion and hit counts

Run `python3 -I tools/netbench/movement_audit.py ~/netbench-results` to print per-connection CSV for standard t19 body, head and deliberate miss runs with a second client. The shooter logs target speed at shot time. The target samples its own horizontal speed less frequently. A value of zero means the logged integer speed is zero. A missing sample is unknown.

The exploratory flag marks runs with zero target speed on at least half the shots. This threshold was chosen after observing idle targets. It does not filter the ranking or establish why motion stopped. Inspect both views before attributing differences to netcode. Keep every attempt and predefine movement criteria before collecting a replacement suite.

For t19 Lightning Gun profiles the analyzer counts the two observed Lightning Gun damage classes. It reports unrelated rocket events separately. Unknown damage classes and more accepted hits than recorded client shots require investigation. Do not repair those runs by clamping the count or overwriting the original logs.

### Isolated movement and timing calibration

This diagnostic uses the pinned TRUUTComp_v16 package on DM-Rankin. It never feeds the scoring suite. The first experimental build (`TRUNetBench_cal1`) compared tracking the shooter (`NBProbe=1`) with fixed yaw (`2`). The first lane correction (`TRUNetBench_cal2`) used forward input and failed the depth check. The steering experiment (`TRUNetBench_cal3`) still allowed a jump during a dodge. Starting with `TRUNetBench_cal4`, the target in the third mode steers with yaw and strafe input alone, turns earlier, limits outward dodge and jump starts, and issues jumps only while walking. These changes alter the movement distribution. Keep every attempt and analyze these builds separately from t19. The binary pins identify the actual test builds. Recompiling under the same name does not guarantee byte identity.

The body-only validation build is `TRUNetBench_cal6`. In mode 3, the shooter measures strafe and depth from the server spawn point along fixed map axes. Aim still tracks the target. A held forward/back input corrects depth past 40 units, releases inside 10 units or on a strafe release, and waits half a real second before re-engaging. The existing 450-unit leash stays active. The shooter avoids starting an outward dodge beyond 35 units. These changes first appeared in cal5.

Cal6 opens a 240-game-second input window at the first eligible press. A moving trial must first reach 100 units/s horizontally. After opening, pauses are part of the workload. The process runs for 240 wall seconds at the current 1.10 game speed. It stays connected for at least two game seconds after the cutoff to let pending events finish. Missing or inconsistent window evidence fails verification.

On the isolated benchmark host, with all four instances reserved and idle, run one connection per instance using the same new block label. Each invocation uses the instance's own client tree and stops its benchmark service on exit. The two profiles each include maximum-rate and paced input. A paced press requires at least two game seconds since the previous press and still waits for readiness and aim.

```bash
for instance in 1 2 3 4; do
    bash calibrate.sh "$instance" example
done
python3 -I calibration.py --validate "$HOME"/netbench-reviews/calibration-example/20*
```

Without `--validate`, pass individual result directories to inspect controls. The verifier checks package evidence, applied network settings, replay, client shot order, fresh server reports and trace coverage. It prints a review column for each complete connection. Validation additionally requires all four planned conditions and exits nonzero on any review flag. Never substitute repeated attempts for failed ones.

- `NBINPUT` samples target input intent, yaw, offsets, horizontal speed and a short wall trace. An intended direction may include the release portion of a dodge. The trace is a proximity check.
- `NBLANE` samples authoritative displacement from the spawn point about every 0.1 game seconds. Motion checks use the interval from first to last server execution. Target-side summaries include warmup.
- `NBPRESS` records each press, including retries during initial selection. `NBCLOCK` reads the existing server-side TRULastReport timestamp. Pair it with a fresh `TRUNET shot` execution. Clock shifts compare medians of the first and last 20 events. The client and server clocks have different origins. Receipt shift includes network variation. The execution timestamp has 10 ms resolution.

- `NBSLANE` records server shooter displacement, horizontal speed, uninterrupted hidden time, leash and reset count. Cal5 and cal6 mode 3 require no resets across the entire connection and a measured radius below 400 units during measurement. Visibility interruptions must stay below one game second. Moving trials require median horizontal speed of at least 300 units/s, no more than 20% nearly still intervals, no continuous still period of one second or more and nonzero horizontal speed at 75% or more of client events. Stationary controls stay within five units.
- `NBWINDOW` records the opening time, cutoff and shooter speed. `NBDRAIN` records the final count once at least two game seconds have elapsed after cutoff. The verifier still requires each client event to have a fresh matching server report.

### Independent repeatability study

`repeatability.py` runs the pinned cal6 moving profile in four waves. Each package (TRUnet v12, TRUnet v13, UTComp v20 and Stock) uses all four instances. Each of two seed sets is shared across packages and repeated on a different instance. This is a paced, unscored DM-Rankin diagnostic. One connection uses a 240-game-second input window with the usual movement and drain checks. All four instances must be idle and reserved for the study.

```bash
root=$(mktemp -d "$HOME/netbench-reviews/repeat.XXXXXXXX")
python3 -I repeatability.py --launch "$root"
python3 -I repeatability.py "$root"
python3 -I repeatability.py --pairs "$root"
```

The launch writes the plan once, locks all four calibration slots and refuses to reuse a results directory. The two read-only reports return nonzero for invalid connections or flagged pairs. Each pair compares the same package and seed set. A gap above 10 percentage points in registration, two events in volume or five percentage points in either nearly still fraction triggers review. These are exploratory thresholds. A clean pair cannot establish equivalence.

The Stock launch pins the inert package on disk and verifies the absence of a netcode mutator in its URL. UTComp v20 also pins the server settings file. Stock and v20 use numbered server observations (`NBSSHOT`) and damage evidence. They lack TRUnet's receipt timestamps, so server wait fields are blank. The same-time hit count is an extra check on damage attribution. Two seconds is the minimum press interval. Aim and readiness can extend it.

### Full-lineup validation

The isolated cal7 package extends cal6 mode 3 to head aim. Run `python3 -I wide.py` to print the 104-row plan. On the isolated host with four idle reserved instances, create a new directory with `mktemp -d "$HOME/netbench-reviews/wide.XXXXXXXX"` and pass that path to `python3 -I wide.py --launch`. The launcher pins packages, companion dependencies and variant files, disables the feed and preserves every connection. It takes about two hours.

`focus.py` follows up the two wide-study exceptions, HexedNET head and Stock body under the asymmetric profile. Each cell has 32 connections: four fresh network draws crossed with the four instances, every combination twice. Run `python3 -I focus.py` to print the 64-row plan, launch into `mktemp -d "$HOME/netbench-reviews/focus.XXXXXXXX"` with `--launch` (about 75 minutes), then read `--audit` and `--summary`. The summary compares the spread between connections with binomial sampling noise (Pearson chi-square, 5% level) and, when the spread is larger, tests network draw and instance against the remaining spread (F test, 5% level). Waves 9 to 16 repeat waves 1 to 8, so a repeat pair is about 37 minutes apart and includes any slow drift. Connections with a review flag are left out and never rerun; a cell with fewer than 28 valid connections has no reading. Events within a connection share one network draw, so the test is a screen, not proof of independence.

Use `python3 -I wide.py --audit <directory>` and `python3 -I wide.py --pairs <directory>` for read-only CSV output. Both exit nonzero if any pair needs review. Head rates use all head-aim attempts as the denominator. The head difference limit is ten percentage points in addition to the prior repeatability checks. The secondary sensitivity column counts distinct server event timestamps with any matching damage, including records below the primary 50-point cutoff. It does not affect the review flags.

### Registered attempts (v2, off by default)

`UT_BENCH_DISPATCH=1` selects v2 **instead of** legacy `/next` polling on the
runner and disables legacy grants on the admin backend. Both ends must agree;
there is no fallback. Registration has its own `UT_BENCH_REGISTER` gate. Do not
change modes while work is active. A running legacy job, a fresh busy report or
an unresolved v2 allocation blocks dispatch. Check locally for external work as
well: an unregistered `matrix.sh` or `run.sh` means **unknown author and plan**,
not a registered job. Wait for it to drain; never infer run IDs from labels.

The runner posts `{}` to `/api/runner/v2/claim` with its normal runner identity.
A grant contains `id`, `attempt`, `allocation` (bench numbers) and frozen `runs`.
Only local validated matrix commands run, not commands supplied by the API.
Each part receives the frozen map and an ordinal ID manifest, including repeated
labels. Status queues events in `~/.local/state/ut-netbench/events.db`; the runner
replays unacknowledged events before claiming more work. Its heartbeat runs
independently of launches and process waits. A rejected heartbeat or 180 seconds
without confirmed renewal fences the attempt locally: active rows can finish but
new ones cannot start. Each part checks the shared outbox's Linux `CLOCK_BOOTTIME`
deadline, which includes suspend time and works even when transport is blocked.
A delayed reply cannot revive an expired grant. The first upgrade fences all
older monotonic-clock leases for reconciliation rather than mixing time bases.
Use `Client.unresolved()` to inspect retained rejected events (including possible
duplicates) and fenced outcomes after flushing. Compare them with server state
and local evidence; do not treat them as verified results. Legacy specialized
review jobs retain their existing validators and are not v2 suite submissions.

**External script contract** (one trusted script identity, separate from the
runner and registration service):

1. Supply `job_client.Client(post, spool_path)` with a private durable SQLite
   path per script and a transport `post(path, body, headers=None)` returning
   decoded JSON, raising on HTTP/transport errors. Use the dedicated
   `UT_BENCH_SCRIPT_TOKEN` bearer, never a browser cookie. Preview the selection
   at `/api/netbench/v2/preview` with this identity.
2. Call `wait_for_grant(request, key, busy=local_busy)` with `selection`,
   `revision`, `purpose`, `start: ready` and a unique stable registration key.
   The client registers once per call and polls only for that receipt's ID while
   idle. Never start on registration alone, an ambiguous response or timeout.
3. Run only the granted rows on the allocated benches. Call `heartbeat(grant)`
   every 60 seconds and `report(grant, run_id, seq, state)` with increasing
   positive integers per run: `running`, then `done`, `failed`, `skipped` or
   `cancelled`. Send the last terminal outcome only after all processes exit.
   Retry `flush()` after connection failure; duplicates are safe. Stop starting
   work on loss of ownership. Never resubmit an uncertain job under a new key.
4. After backend restart or 180 seconds without contact the allocation requires
   reconciliation. Check processes and evidence first. An authenticated admin
   with CSRF protection can inspect `/api/netbench/v2/jobs/{id}` and POST a JSON
   object mapping **every** run ID to a verified terminal outcome to
   `/api/netbench/v2/attempts/{attempt}/reconcile`. Prior outcomes cannot change.
   No timeout, mode switch or late event releases a reconciling allocation.

### Dispatcher handoff rehearsal (offline)

Use a separate checkout, never the one watched by `reload_if_changed`. Run
`TMPDIR=$PWD python -m unittest test_job_client test_study_export test_showcase`
with fixtures only. Check v2 `executor_protocol` (attempt IDs, boundaries,
heartbeat fencing and durable replay) separately from admin `registry`,
`reference_revisions` and builder `publication`. No sync, polling or reload.

A denied row boundary (exit 10) ends the local set and final feed as `aborted`.
Unstarted rows stay pending without skip events; the supervisor confirms the
drain to the registry after all parts exit. Publication requires fresh admin
visibility even for suite-only updates. A failed fetch leaves prior publication
inputs untouched and stops deployment; cached lists never authorize a build.

For a future operator-approved handoff follow the admin README. Freeze claims
first, prohibit manual starts and drain the current executor with its existing
gates. Match every claimed/completed ID to local evidence and the outbox,
including rejected events and `Client.unresolved()`. A stale heartbeat, missing
response or empty discovery list does not prove idle. Independently verify
process exit on every bench and provide a fresh idle report. Compare maps,
lineup, defaults and parts against copied legacy jobs; drain specialized work
on the original executor. Do not change modes until operator sign-off.

Enable `UT_BENCH_DISPATCH=1` only for the registry owner; never run a second
poller or translate v2 attempts into legacy `/done`. For rollback freeze and
drain again; disable v2 only after reconciliation. Resume one legacy poller
only after admin verifies the unclaimed export and commits legacy ownership.
Otherwise stay frozen. Keep the spool and archives; never replay old queue JSON.

**One-shot idle evidence (future maintenance only).** After admin has run
`python3 -m ut_admin.bench_maintenance freeze`, drain active work, stop all
pollers and independently verify idle processes, scripts and outbox. As the
runner user in `tools/netbench`, with the service's `UT_ADMIN_URL` and
`RUNNER_TOKEN_FILE` (defaults to `~/.config/ut-netbench/runner_token`), run:

```sh
python3 runner.py --report-idle
```

This command does not enter the dispatch/reload loop. Only a no-match process
probe plus explicit authenticated admin confirmation succeeds. Nonzero exit,
unknown or busy means **no-go**. The server stores the observation in SQLite;
failed probes, ordinary pings, another freeze, a switch or 180 seconds invalidate it.
Maintenance reports never send an empty busy list. Require the updated admin
first: it rejects both positive and negative maintenance reports outside a freeze. Repeat
this check for rollback or after any delay, and have admin compare inventory
again. Never send an empty ordinary ping as proof of idle. The local probe
cannot rule out work on other hosts or processes outside its visibility.
