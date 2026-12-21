# Measuring TRUnet v17: one core, two hosts

Status: prepared on 21 December 2026 on branch `tc/benchplan` (on `trunet-core`). Nothing here has run on the
benches. The lead runs every step through ut-admin.


v16 was built on 21 December (`TRUnet_v16`, sha256 `399eccf0…`) and never measured: the owner chose to add the
host interface for looks first (`TruLook`, TAM's career looks for TRUnet players on TUS), so the first measured
core of this kind is v17. The v16 files on the bench host (`/srv/ut-build-trunet16`, `/srv/ut-netbench-tru16`) were
removed unused.

## What is measured

TRUnet v17 is one package, `TRUnet_v17.u` (`mod/trunet`). Two hosts load the same file:

| Row on the page | Key (lineup.json) | Package run by the bench | Shows meanwhile |
|---|---|---|---|
| TRUnet, `v17 (TRUUTComp_v20)` | `TRUUTComp_v20` (variant, base `TRUUTComp_v19`), slug `trunet17` | `TRUUTComp_v20` + `TRUnet_v17` (`netcodes/TRUUTComp_v20.with`) | v15, `TRUUTComp_v19` (`was`) |
| TRUnet in TUS, `v17 (TUSNetSelect, TAMv45 of 19 Nov 2026)` | `TAMv45_Alpha__tru17` (variant), slug `tustru17` | `TAMv45_Alpha.ReTAM__tru17`: TAM + `TUSNetSelect` + `TUSHexedNET` + `TRUnet_v17` (`netcodes/TAMv45_Alpha__tru17.with`, `.ini`) | v15 port RC2, `TAMv45_Alpha__tustru` (`was`) |

Both are new versions of the two existing rows, so no page ever has three TRUnet rows
(`test_host_diff.py` checks at most two per suite):

- **std2** lists `TRUUTComp_v20` and `TAMv45_Alpha__tru17` in place of `TRUUTComp_v19` and `TAMv45_Alpha__tustru`.
- **std1** is unchanged (TRUnet v15 with v14's results, and the RC2 port). Why std1 waits: "std1" below.

The netcode version is the core version: both rows say v17, with the host package in brackets. The package numbers
(`TRUUTComp_v20`, `TRUTAM_v20`) follow the fork's own count.

The goal is one TRUnet row. If the two hosts measure the same (criterion below), the TUS row is dropped and TRUnet
v17 stands for both.

## Files of this change

- `tools/netbench/lineup.json`: the two variants above; `suite-std2.txt`: its `# netcodes:` line.
- `tools/netbench/netcodes/TRUUTComp_v20.with`, `TAMv45_Alpha__tru17.with`, `TAMv45_Alpha__tru17.ini`.
- `tools/netbench/server-bench.sh`: the special case for `tustru` is now a general rule. A variant's packages in
  `/srv/ut-netbench-<variant>/System` win over the newest-build lookup for that variant only. The `tustru` files
  stay where they are. Every run also records the sha256 of each companion package in `server-start.txt`.
- `tools/netbench/runner.py`: a scenario set named `review-<suite>-...` runs on that suite's map, so a review of std2
  rows runs on DM-NetBench (before this change every set not named `<suite>-...` ran on DM-Rankin).
- `tools/netbench/host_diff.py` (+ `test_host_diff.py`): the comparison and the review sets.
- `tools/netbench/scen-review-std2-host-1..4.txt`: the quick host check for v17 (ut-admin set `review-std2-host`).
- `tools/netbench/status.py`, `stream/runner/broadcast.py`: display names for the new packages.
- `mod/build-trunet-release.sh`: builds the core once, then the fork and the TUS bundle on that same file, and
  checks that all outputs hold the identical core. `mod/tus-hexednet/build.sh` no longer builds a missing
  release core (`TRUnet_vN`) itself: a second build of the name would not load next to the first.
  `mod/deploy-fork.sh` takes `BUILD_DIR`, so the measured files are the ones deployed later.

## Steps

### 0. Before merging (runner, read only)

1. ut-admin: the queue is empty and no bench runs (the pinned checkout must not move under a job).
2. In a scratch worktree of the branch on the runner, stage both pages and compare them with the published copies
   (AGENTS.md):
   `bash tools/netbench/publish.sh --stage std2 ~/.local/state/ut-netbench/netbench-showcase.std2.html /tmp/v17.std2.html`,
   and the same for std1 with `netbench-showcase.html`.
   Expected for std2: 15 netcodes. `RAW.src.TRUUTComp_v20.previous = "v15"` and
   `RAW.src.TAMv45_Alpha__tru17.previous = "v15 port (RC2)"`. The WEAPONS, LIE, INGRESS and HIGHPING entries of the
   two keys equal those of `TRUUTComp_v19` and `TAMv45_Alpha__tustru` in the published copy, and every other
   netcode is unchanged. Expected for std1: no change.
   This was checked on 21 December against a local archive built from the 17–21 December summaries, not the
   runner's real archive.
3. `python3 -I tools/netbench/suite.py network-source --suite std1`: write down the answer (see "std1").

### 1. Build on the bench host (once, as root, through the runner: one ssh at a time)

Done on 21 December 2026 from commit `4c77eb9` of branch `trunet-v17`: `release TRUnet_v17 sha256
658164f1a56232927ecc0ee98116f4b3314e0a38cc2cae9948c30f11640bde36`, 0 errors (fork: the 2 old `BS_xPlayer` warnings).
`/srv/ut-netbench-tru17/System/SHA256SUMS` holds the hashes `server-bench.sh` checks. Do not build it again.

From a checkout of the merged code in `mod/`:

```bash
BUILD_DIR=/srv/ut-build-trunet17 TUS_OUT=/srv/ut-netbench-tru17/System \
  bash build-trunet-release.sh TRUnet_v17 TRUTAM_v20 TRUUTComp_v20 /srv/ut-build-thirdparty/System/TAMv45_Alpha.u
```

- `/srv/ut-build-trunet17` is a new directory of its own, because `build-fork.sh` wipes `BUILD_DIR` first. A later
  test build in `/srv/ut-build-mod` must not delete the files under measurement.
- The script ends with `release TRUnet_v17 sha256 <hash>` and lists the core in `mod/trunet/dist`, in
  `/srv/ut-build-trunet17/System` and in `/srv/ut-netbench-tru17/System`, all with that hash. Keep the hash.
- `TUSNetSelect.u` and `TUSHexedNET.u` share their names with the TUSHexedNET row's builds, so they must never go
  to a `/srv/ut-build-*` directory.
- From now on `TRUnet_v17` is final. A fix gets a new core name (`TRUnet_v18`) and a new measurement.

### 2. Merge and roll out (runner)

1. Merge. On the runner: `git -C ~/netbench-releases/<id>/ut2004-tru-mods fetch origin && git -C ... checkout --detach origin/main`.
   The runner reloads its code between jobs.
2. In `tools/netbench`: `UT_ADMIN_URL=<admin url> python3 import-scenarios.py`, then `python3 -I suite.py sync`.
   ut-admin then lists `TRUnet` (v17) and `TRUnet in TUS` under Standard suite → std2, and the set
   `review-std2-host` under Scenario sets.
3. `systemctl --user start ut-netbench-publish.service`. `journalctl --user -u ut-netbench-publish.service -n 20`
   must end with `publish: deployed <time>`. The std2 page now shows both rows with their previous versions,
   marked as such.

### 3. Quick host check (about 50 minutes)

Queue the scenario set `review-std2-host` with a duration of **240 s** (std2's; ut-admin offers 300, and
`host_diff.py` does not count a run of another length as a std2 row) (4 parts, 48 runs: 24 std2 rows × both netcodes, both runs of a row on
the same instance, 12 runs per bench × about 266 s). The rows were chosen where a host can make a difference:
weapons handed out by the host, its player and pawn classes, the Shock Core handoff, head tolerance on the ground,
movement. They also cover the differences RC2 showed against v15: ghost hits on near misses, Shield Gun on a bad
link, Minigun primary, Rocket knockback. The runs are review runs: never on the page, never in coverage.

```bash
python3 -I tools/netbench/host_diff.py compare --set host TRUUTComp_v20 TAMv45_Alpha__tru17 ~/netbench-reviews/<job>/<attempt>
```

`--set host` takes only the set's runs (label tags `rha-`/`rhb-`) and expects all 24 rows with both netcodes, each
pair from one instance. A missing row or a split pair gives INCOMPLETE (exit 4) instead of a verdict; no common
row at all gives EMPTY (exit 2).

A DIFFERENT on a registration metric stops here: fix the core or the adapter, then build a new core name. Anything
else goes on to the suite.

### 4. std2 for both rows (about 7 hours)

ut-admin → Standard suite → std2 → `TRUnet` and `TRUnet in TUS`, missing rows. That is 197 runs per row, 394 in all.

- **Time.** The RC2 port's std2 on four benches ran from 01:57 to 05:30 on 21 December (median 266 s between run
  starts on each bench). That is about 3.6 hours per row, or 7.2 hours for both. The 32 `net-*` rows per row are pinned to their
  instances (column 11) and spread eight per bench, so they do not stretch the queue.
- **Page while incomplete.** The page switches a netcode only when its whole suite is done (`suite.part_runs`: the
  lag stage chooses once, so a composite never mixes packages). Until then each row shows its previous version, marked as previous:
  v15 for TRUnet, RC2 for TRUnet in TUS. When all 197 runs are in, the row switches to v17 in one publish. Checked locally with synthetic
  v17 runs: with half of the rows, both rows still showed the previous version in every block; with all rows, TRUnet
  showed v17 (from the new runs) and the TUS row still showed RC2.
- ut-admin shows the progress per netcode, and the Studies tab shows it under TRUnet (`base`).

### 5. Decide (the criterion below)

```bash
python3 -I tools/netbench/host_diff.py compare TRUUTComp_v20 TAMv45_Alpha__tru17 ~/netbench-results
```

- **SAME**: drop the TUS row (step 6).
- **UNDECIDED**: more data for the open families only. For example:
  `host_diff.py plan TRUUTComp_v20 newnet TAMv45_Alpha.ReTAM__tru17 game --rows net-head,lag-wall,lag-move --name repeat`
  writes four parts. Import them in ut-admin as a set `review-std2-repeat-YYYYMMDD` and run it. Then compare with
  `--all ~/netbench-results`, so that each row's suite run and repeat count together. That example is 56 runs,
  14 per bench, about an hour. Stop after two rounds; whatever is still open is reported as not shown to be equal.
- **DIFFERENT**: keep both rows. The tool names the families and rows. Each difference is either a bug in the
  core or adapter (fix it, new core name, measure again) or a property of the host game type. The second kind goes
  into the TUS row's description.

### 6. Drop the TUS row

1. On a branch: remove `TAMv45_Alpha__tru17` from `lineup.json` `variants` and from `suite-std2.txt`'s `# netcodes:`.
   Change the TRUnet variant's `desc` to say it was measured in both hosts with the same result. Leave the netcodes
   files and `/srv/ut-netbench-tru17` in place: the runs stay in the archive and can be replayed.
2. Dry run (step 0.2). Expected for std2: 14 netcodes, TRUnet unchanged, no `TAMv45_Alpha__tru17` in any block
   (checked locally on 21 December).
3. Merge, then roll out as in step 2.
4. **Deploy guard.** `netcode-guard.py` (ut2004-server `public-web/deploy/deploy.sh`) compares only the main page's
   admin export (`/netcode/admin/netbench.json`, std1). The std2 page is not guarded, so removing the row from std2
   publishes normally. std1 still lists the RC2 port (`TAMv45_Alpha__tustru`). Leave it there unless the owner
   wants it gone too:
   - If `suite.py network-source --suite std1` says `study`, std1 does not show the port at all: an unstudied key
     without `was` waits off the page (`part_runs`). Removing it from std1's list changes nothing on the page and
     the guard has no data for it.
   - If it says `suite`, std1 shows the port and the guard refuses its removal ("missing from the new lineup"). That
     is a deliberate removal: stop `ut-netbench-publish.timer`, roll out, and run
     `ALLOW_NETCODE_SHRINK=1 bash publish.sh --force` once. First read the guard's list: it must name the TUS key
     only. Then check the log for `publish: deployed` and start the timer again.

### std1

v17 is not queued on std1 yet. A TRUnet change there has two traps. The local summaries suggest both apply now.

1. As long as std1 takes Network from the cal7 study (`network-source` = `study`), a key the study never measured
   waits off the page, and so does its `was` predecessor. `TRUUTComp_v20` with `was` = `TRUUTComp_v19` would take
   TRUnet off the main page without any warning: the guard skips `TRUUTComp_v19` because it was replaced. If v19 had
   complete std1 rows, the page would show them as the previous version, and `network_publish.py` would stop the
   main publication ("no paired study for ...", v19 is not in `network-study.json`).
2. std1 switches to its own Network rows only when every netcode the study covers, itself or through `was`, has all
   32 `net-*` runs (`suite.network_source`). The 17–21 December summaries have none for Stock and none for TRUnet:
   no std1 run of TRUUTComp_v19 at all, and v18 (`was`, studied) predates the rows. Every other studied netcode of
   std1 has all 32.

Order when std1 is wanted for v17, which mod/README.md requires before `v20` is released:

1. Fill Stock's missing std1 `net-*` rows: 32 runs, about 36 minutes on four benches.
2. On a branch, put `TRUUTComp_v20` in std1's `# netcodes:` in place of `TRUUTComp_v19`. Neither v20 nor v19 is in
   the study, so TRUnet no longer holds std1 on it. Dry-run std1: `network-source` must now say `suite`. All of
   std1's Network values then come from its own rows (the switch planned in `retest-dm-netbench.md`, step 5). The RC2
   port, measured completely on std1, appears there as a row.
3. Merge and queue std1 for TRUnet. TRUnet disappears from std1 until its 197 runs are in, about 3.6 hours. The
   guard does not report this, because v19 counts as replaced. Tell the owner first.

When std2 becomes the default suite, or v20 is released, move `TRUUTComp_v20` from `variants` to the lineup entry
`TRUnet` (slug `trunet`, `was` `TRUUTComp_v19`) in one change with std1's list.

### Trust test build (owner's decision of 21 December: measured separately, never a row)

The core's two client trust settings (`GroundHeadDrop`, `WalkClaimZone`, default 0 = v15 behaviour) are measured
as a variant of the same `TRUUTComp_v20` package: `TRUUTComp_v20.MutUTComp__trust` with
`netcodes/TRUUTComp_v20__trust.ini` (1.0 and 30, the candidates of `tools/netbench/studies/trust-*`).
`server-bench.sh` copies the ini's `[TRUUTComp_v20.MutUTComp]` section into `BenchServer.ini`, and the run's
`server-start.txt` shows `variant settings: ...`. The variant is in no suite and not in `lineup.json`.

Scenario set `review-std2-trust` (`scen-review-std2-trust-1..4.txt`): 29 std2 rows, each with the defaults (`rta-`)
and with the variant (`rtb-`) on the same instance, 58 runs, about an hour. Rows: the 9 Lightning Gun, Shock and
Classic Sniper lie rows, honest LG head and body rows (jit and bad-move, s1..s4) and the Shock body and Classic
Sniper head weapon rows. Queue it with 240 s like the host check. Compare with
`host_diff.py compare --set trust TRUUTComp_v20 TRUUTComp_v20__trust <the job's review dir>` (the runs' key is
`TRUUTComp_v20__trust`; the package name is accepted too): lie rates should fall (head about 12.6 to 5-8 %, beside 47.8 to about 20 %), honest unreg and lost
headshots must stay within 1 pp. Run it after `review-std2-host`, so both use the same release files.

## The criterion: do the two hosts measure the same?

`host_diff.py` compares two keys row by row on the same suite rows. The rows are matched by seed, so every test is
stratified by row.

**Metrics** (counts from `result.json`):

| Metric | Rows | Kind | Margin |
|---|---|---|---|
| unregistered hits (`hit.unreg_pct`) | body and head rows | share | 1 pp (weapons 2) |
| headshots scored as body (`head_lost`) | head rows | share | 1 pp (weapons 2) |
| ghost hits (`hit.ghost_pct`) | near-miss rows only | share | 1 pp (weapons 2) |
| position snaps (`smooth.snaps` per minute) | move, duel, wall rows | rate | 15 % |
| trust (`lie.*`), projectile (`proj.unreg_pct`, `proj.server_only_pct`), knockback (`kb.*`), block, combo, teleport | their weapon tests | share | 2 pp |
| server hits per client hit (`hit.reg_ratio`) | weapons without an unreg share (Minigun) | rate | 2 % |

**Tests.**

- *Family level*: the rows of one aim are pooled over all conditions and seeds (`family()`: `lag-head` = jit, bad,
  bot, move rows; `net-head`; `w-shield-body`). For shares this is a Mantel-Haenszel risk difference; for rates, a
  Mantel-Haenszel rate ratio with the Greenland-Robins variance. The variance is multiplied by the rows'
  heterogeneity (Q/(rows−1), at least 1), because the shots of one run share one network draw.
- *Row level* (shares only): Fisher's exact test per row. It screens for a difference confined to one row. Snaps
  are not tested per row, because they come in bursts.
- Holm adjustment at 5 % within three tiers:
  - primary: the page's scored Lightning Gun metrics on `lag-body`, `lag-head`, `lag-miss`, `lag-duel`, `lag-wall`,
    `lag-move`, `net-body`, `net-head`;
  - secondary: every other family;
  - rows.

**Verdict.**

- A metric *differs* when its adjusted p is below 0.05 and the estimate is at least the margin from zero.
- **SAME**: nothing differs, and every primary family's 95 % interval lies inside its margin.
- **DIFFERENT**: anything differs.
- **UNDECIDED**: nothing differs, but some primary interval reaches past its margin.

**Why these margins.** 1 pp is about 3 points on the page's 0–100 scale for Damage lost (Stock = 31.2 %, scoring.json)
and 4–5 points for Ghost hits (Stock = 22.3 %). That is below what the page can resolve for one netcode. Snaps get
15 % because the host's own movement code changes them even when the netcode is the same. HexedNET in TAM
(`TAMv45_Alpha__tushex`) against the same HexedNET as a mutator (`MiAHexedNET`), std2, measured snaps ratios of
x1.083 (duel), x1.100 (wall) and x1.070 (move). Source: `host_diff.py compare MiAHexedNET TAMv45_Alpha__tushex
<summaries>`.

**What the existing data says** (`host_diff.py compare TRUUTComp_v19 TAMv45_Alpha__tustru`, the local std2
summaries of 17–21 December, one run per row and host):

- Verdict DIFFERENT, for one reason: Rocket knockback lost on the server (`w-rocket-knock`, `kb.other_srv_lost_pct`).
  v15 lost 0 of 130, RC2 46 of 117: +39.3 pp [+30.4, +48.2]. The other lineup netcodes lose 29–43 % here (F51
  HitReg all); v15 alone keeps it (patch 0009). In TAM the v15 fix did not work. The core must be checked for this in TUS before v17 is
  measured; the quick check includes `w-rocket-knock-bad`.
- Open, not significant:
  - ghost hits on `lag-miss`: 0/1292 vs 8/1284, +0.62 pp [−0.19, +1.44];
  - snaps x1.08 duel, x1.19 wall, x1.14 move;
  - `net-head` head lost +0.67 pp [−0.41, +1.75];
  - Shield Gun unreg +2.5 pp [−0.6, +5.6];
  - Minigun primary hits per client hit x0.963 [0.925, 1.003].
- Shown equal: `lag-body` unreg −0.02 pp [−0.34, +0.29], `lag-head` unreg, `net-body` unreg.

**Expected precision after one std2 run per host**, taken from the same comparison:

| Family | 95 % half-width |
|---|---|
| `lag-body` unreg | ±0.3 pp |
| `lag-head` unreg | ±0.6 pp |
| `lag-head` head lost | ±0.9 pp |
| `lag-miss` ghost | ±0.8 pp |
| `net-head` head lost | ±1.1 pp |
| `net-head` unreg | ±0.75 pp |
| duel snaps | ±7 % |
| wall and move snaps | ±11–13 % |

So SAME after one std2 run needs differences near zero. `net-head` head lost cannot fit inside ±1 pp with one run.
The realistic plan is one std2 per host plus one repeat round of `net-head`, `lag-wall` and `lag-move` (step 5).

## Proposed NetBench measurements

| Measurement | Runs | Time (4 benches) | Decides |
|---|---|---|---|
| `review-std2-host` (both rows) | 48 | ~50 min | whether the TUS host is broken before 7 hours are spent; first look at knockback, ghosts, Shield, Minigun |
| std2, `TRUnet` (v17) | 197 | ~3.6 h | v17 against v15 on the page |
| std2, `TRUnet in TUS` (v17) | 197 | ~3.6 h | the host comparison |
| `review-std2-repeat-YYYYMMDD` (`net-head,lag-wall,lag-move`, both) | 56 | ~1 h | closes the families one run cannot bound |
| std1 Stock `net-*` (missing) | 32 | ~36 min | lets std1 switch to its own Network rows (precondition for std1) |
| std1, `TRUnet` (v17) | 197 | ~3.6 h | std1 page and the release rule in mod/README.md |
