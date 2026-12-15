# Network study at 90 Hz, 15 December 2026

This protocol precedes data collection. The [plan](../../tools/netbench/network-plan.csv) has SHA-256 `93bf89fd527b93b5bfd8d12d0d931ad0614876d1f47e342b1f5634dac4e9d859`. It replaces no historical observations. Run it once from the merged commit, outside the standard suite. Archive the commit ID, plan, scripts, public baseline export and every attempt. Never resume the old t19 batch.

## Design

Cross all 13 current packages with body and head aim and the four std1 Network profiles (symmetric inbound, asymmetric inbound, nominal 100 and 150 ms). Each cell has four fresh connections on four different instances. Each of the 104 waves runs four distinct packages. The 416 connections take about 7.8 hours at 270 seconds per wave before interruptions.

The [generator](../../tools/netbench/network_study.py) derives order and directional seeds from SHA-256. Shuffle the lineup for each draw, offset package positions across profiles and aims, and rotate instances across draws. A profile and draw share four directional seeds and one instance across packages and both aims. This pairs the comparison but confounds draw with instance within a profile. Different packages launch at different times. Matching seeds does not imply matching packet histories.

Use TRUNetBench_cal7 on DM-Rankin, live target seed 431, moving shooter seed 887, probe 3, a two-game-second minimum press interval and a 240-game-second input window. Request 120 FPS and netspeed 25000. The online client measured about 250 FPS in both calibration studies despite the requested cap, so validation checks the observed rate. Use the [Network hashes](../../tools/netbench/network.sha256) for this private copy only. TRUnet is v14, MiAHexedNET is v2_final.v1.1(1) from 97f5a435. The older timing hashes remain necessary for historical replay.

## Validation and stopping

Run the existing cal7 validation in repeatability.inspect_join on every planned connection. Require matching manifests, package and variant evidence, seeded shaping in four directions, correct mutators and aim, complete input and motion traces, valid cadence, numbered client and server events, replay agreement, unique damage timestamps and matching classifications. Require 245–255 measured client FPS, 88–92 Hz and no resets. Apply calibration.review unchanged. No paired receipt-timing claim is made.

A failed launch stops subsequent waves. Preserve the partial archive. Keep missing, duplicate and flagged rows visible. A flagged or incomplete design blocks publication pending a documented decision. Never retry based on a rate, a pair gap or a favorable result. Keep the 50-point cutoff. Report below-cutoff records and distinct any-damage timestamps separately and exclude both supplemental measures from scoring.

## Reading rule

Pool counts within each package, profile and aim. Body loss is misses divided by attempts. Head loss is the mean of the miss fraction and the fraction of attempts without a registered headshot. Use unrounded percentages and scoring 1.6.0 Network scales, equal cell weights within each component and equal weights for the two components. Keep the other four metrics and both presets fixed at the pre-study export. This is a mixed-workload comparison. Identify the historical motion and attribution limitations alongside it.

Use 20,000 deterministic bootstrap samples (Python random.Random seed 20261215). For each sample and each profile in order sym, asym, 100, 150, draw four indices with replacement using randrange(4). Share the indices across packages and aims. Recompute pooled counts, Network points, both composite scores, paired score differences and places (one plus the number strictly ahead). Report empirical 2.5th and 97.5th percentiles by nearest rank and the share in first place including ties. These ranges condition on the historical components. They do not measure other maps, player scripts, tick rates, populated servers or total score uncertainty.

Show the four connection rates per cell. With four draws bootstrap tails are coarse and a constant result can have zero bootstrap spread. Also show pooled Wilson 95% limits for misses and for lost headshots per attempt as a finite-count sensitivity check. Propagate their endpoints through the scales separately. Keep the existing scoring rule for composite display ranges and tiers, using the outer envelope of the bootstrap and finite-count Network ranges as the Network input. Label the composite ranges as sensitivity estimates. Pairwise intervals are exploratory without multiplicity adjustment. Do not infer equivalence from overlap.

## Isolated execution

Confirm the admin queue and four bench units are idle. Check that no selected package has an unpinned extra-ini file. Pause the idle ut-netbench-runner service for collection and arrange automatic restart on exit, including failure. The runner does not share the review locks. Leave the publisher running.

From the repository root on the runner, set REV to the merged commit and use an empty private directory. Only the extracted copy receives the Network pins. Leave the runner and publisher checkouts unchanged.

```bash
root=$(mktemp -d "$HOME/netbench-reviews/net4.XXXXXXXX")
mkdir "$root/scripts"
git archive "$REV:tools/netbench" | tar -x -C "$root/scripts"
git rev-parse "$REV" > "$root/commit"
cd "$root/scripts"
cp network.sha256 timing.sha256
echo "93bf89fd527b93b5bfd8d12d0d931ad0614876d1f47e342b1f5634dac4e9d859  network-plan.csv" | sha256sum -c -
python3 -I network_study.py | cmp - network-plan.csv
python3 -I network_study.py --launch "$root"
python3 -I network_study.py --audit "$root" > "$root/ledger.csv"
```

The launcher acquires the four review locks and checks that each bench unit is idle. No standard result directory, public status feed or redirect is updated by this study.
