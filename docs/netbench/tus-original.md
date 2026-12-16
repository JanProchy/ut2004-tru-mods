# TUS original-package study at 90 Hz, 15 December 2026

This protocol precedes data collection. The [plan](../../tools/netbench/tus-plan.csv) has SHA-256 `910aff8d39648092aa357a0d56ce6abaebbf525ffb222277814a58343ae493dd`. Run it once from the merged commit. Archive the commit ID, plan, scripts and every attempt.

## Question

NetBench's four TUS rows are formula rebuilds on WSUTComp V34 (packages TRUUTComp_t30, t32, t91, t92). They copy TUS's buffer formulas but use WSUTComp's timestamp transport, pawn history and trace, and the Softmax rebuild used a 10 ms floor where TUS's settings give 20 ms. This study measures TUS's own package under the [cal7 Network workload](network-cal7.md) and compares each original mode with its rebuild and with the other cal7 packages.

## Design

Run the four TUS netcode modes (Legacy, Softmax, Clamp, Clamp Ultra) in TUS's game type `TAMv45_Alpha.ReTAM` (`server-bench.sh` mode `game`, see [netcodes/README.md](../../tools/netbench/netcodes/README.md)). The package is TAMv45_Alpha.u of 19 November 2026, SHA-256 `1583dbc8…`, identical to the file the TUS admins sent. NewNetSettings.ini holds the values the TUS admins supplied on 15 December. The camping check is off. The client's `[TAMv45_Alpha.RePlayer] NetcodeMode` selects the mode, and the diagnostic mutator TRUNetBenchTusProbe logs the server's `RePRI.NetCodeMode` for every player every 2 seconds.

Cross the four modes with body and head aim, the four cal7 profiles and four draws: 128 connections in 32 waves of four, about 2.4 hours. Each wave runs four different modes on four different instances. Every connection copies the four directional netem seeds and the bench instance of the cal7 connection with the same profile, aim and draw, so each original mode is paired with its rebuild and with every cal7 package on the same shaping seeds. Matching seeds do not imply matching packet histories, and the original connections run later than their cal7 twins.

Use TRUNetBench_cal7 with the cal7 settings: DM-Rankin, 90 Hz, live target seed 431, moving shooter seed 887, probe 3, a two-game-second minimum press interval, a 240-game-second input window, 120 FPS requested and netspeed 25000. Use the [TUS pins](../../tools/netbench/tus.sha256): the Network pins plus TAMv45_Alpha.u, TRUNetBenchTusProbe.u and NewNetSettings.ini.

Two pilots on 15 December, kept out of the study: the PR #38 pilots with TRUNetBench_t19 confirmed that ReTAM runs with the human target and that the server reads modes 1, 0, 2 and 3. A one-wave pilot through this exact launcher (archive `tus5pilot.WQ2ZLYSf`) passed every validation check below.

## Validation and stopping

Apply the cal7 checks in repeatability.inspect_join to every planned connection, unchanged, with these game-type replacements: the server must start `?game=TAMv45_Alpha.ReTAM?mutator=TRUNetBenchTusProbe.NBTusProbe,TRUNetBench_cal7.NBMut?`, the server pins cover NewNetSettings.ini instead of a variant ini, and the mode check must pass. The mode check requires the variant's `NetcodeMode` in the client's settings and, from the first server reading that matches it, at least 60 readings for the shooter, all equal to that mode. That first matching reading must come no later than the first shot the server observed.

Require 245–255 measured client FPS, 88–92 Hz and no resets. A failed launch stops subsequent waves. Preserve the partial archive and keep missing, duplicate and flagged rows visible. A flagged or incomplete design blocks the report pending a documented decision. Never retry based on a rate or a favorable result.

## Reading rule

Pool counts within each mode, profile and aim, exactly as the cal7 reading rule: body loss is misses divided by attempts, head loss is the mean of the miss fraction and the fraction of attempts without a registered headshot, and Network points use scoring 1.6.0 with equal cell weights. Report the four connection rates per cell, pooled Wilson 95% limits, and the finite-count Network range.

Resample with the cal7 procedure: 20,000 samples, Python random.Random seed 20261215, for each sample and each profile in order sym, asym, 100, 150 draw four indices with randrange(4), shared across all 17 packages (13 cal7 packages and four original modes) and both aims. Report the empirical 2.5th and 97.5th percentiles by nearest rank of each package's Network points and of the paired differences: each original mode against its rebuild, and against TRUnet, MiAHexedNET and WSUTComp. The cal7 ledger is pinned by SHA-256 `97e1c56b…` and must reproduce its published Network points. These ranges are exploratory, without multiplicity adjustment. Do not infer equivalence from overlap.

`python3 -I tus_study.py --results <tus archive> <cal7 archive>` computes all of this.

## Publication

Write a report with per-cell rates, Network points, paired differences, flags and limitations in ut2004-server. This study measures only the Network workload. The NetBench rankings keep the rebuild rows, because the other four components were measured only on the rebuilds. Mixing an original-package Network score with rebuild Damage, Ghost, Snaps and Trust would describe neither. Replacing the TUS rows needs a separate decision and a full-suite measurement of the original package. Update the TRUnet article's TUS caveat with the result.

**Update 16 December.** The rebuild rows are replaced. The full standard suite ran on the original package (240 s rows, all four modes), and the lineup now carries TUS's own package. Its Network score comes from this study (`network-study.json`, see [network-publication.md](network-publication.md)).

## Limitations

* **Tick rate.** The TUS main server ticks at about 71.6 Hz; this study runs at 90 Hz to pair with cal7.
* **Player settings.** Which mode TUS players use is unknown. A new player's config starts in Legacy (mode 0).
* **Legacy evidence.** Legacy is mode 0, which is also the server's default, so the mode check cannot tell a received Legacy setting from one that never arrived. Both mean Legacy.
* **Game context.** ReTAM differs from DeathMatch beyond netcode (spawning, rounds, inventory). The bench match has two players and one target script.
* **Server settings.** Only NewNetSettings.ini came from the TUS admins. Other ReTAM settings are defaults, apart from the camping check.

## Isolated execution

Confirm the admin queue and four bench units are idle. On the bench host, confirm that the newest `TAMv45_Alpha.u` under `/srv/ut-build-*/System` (the copy server-bench.sh installs) has the pinned SHA-256; an older copy exists in `/srv/ut-build-citest`. Pause the idle ut-netbench-runner service for collection and restart it when collection exits, including failure. From the repository root on the runner, with REV set to the merged commit:

```bash
root=$(mktemp -d "$HOME/netbench-reviews/tus5.XXXXXXXX")
mkdir "$root/scripts"
git archive "$REV:tools/netbench" | tar -x -C "$root/scripts"
git rev-parse "$REV" > "$root/commit"
cd "$root/scripts"
cp tus.sha256 timing.sha256
echo "910aff8d39648092aa357a0d56ce6abaebbf525ffb222277814a58343ae493dd  tus-plan.csv" | sha256sum -c -
python3 -I tus_study.py | cmp - tus-plan.csv
python3 -I tus_study.py --launch "$root"
python3 -I tus_study.py --audit "$root" > "$root/ledger.csv"
```

The launch runs inside a transient user unit whose stop hook starts ut-netbench-runner again.
