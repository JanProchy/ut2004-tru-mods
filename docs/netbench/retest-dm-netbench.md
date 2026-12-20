# Re-testing on DM-NetBench: complete data and live data

Status: approved by Morte on 17 December 2026, after the check of every std2 test type (bench t36). TRUnet runs as `TRUUTComp_v19` (v15), listed under `variants` in `lineup.json` until std2 replaces std1.

## Why re-test

On DM-Rankin the bench target strafes perpendicular to the shooter without checking for walls. In the 1 December – 16 December runs, the same seeded row shows the target standing still (`tv` < 40) anywhere from 7% to 87% of the time, varying by run and by netcode. Move rows are hit hardest. A netcode can win or lose a row because its target got stuck, not because of its netcode.

DM-NetBench (`tools/netbench/map/`, built by `make_t3d.py`) is one flat 8192 × 6144 uu hall. NBMut.PickSpots lands on known node pairs:

- the main line at 700–1600 uu for the normal aims;
- a target node 300 uu from the north wall for the move test, which asks for a wall beside the target for wall dodges;
- a freestanding wall with nodes 400 uu on either side for lie-wall.

The map depends only on Engine and ArenaTex.

## Two kinds of data

**Complete data** is what the ranking means today: every netcode measured on the same rows, map, bench and Network study, compared against Stock references from the same set. It changes rarely and every number on the page belongs to one consistent snapshot.

**Live data** is the re-test while it runs: results as they arrive, useful for spotting a broken run or a surprising netcode early. Live data are never mixed into the complete ranking.

The page shows both, with a switch next to the tabs:

```
Data:  [ Complete · std1, DM-Rankin, 16 Dec ]   [ Live · std2, DM-NetBench, 41% ]
```

- *Complete* is the default and is the only view the article, `netbench.json`, `netbench.md` and the AI-agent docs describe.
- *Live* renders the same tabs from the std2 runs. Every view carries a "provisional, n of 165 rows" banner.
- Live shows no tiers. It compares only the rows every netcode already has ("common rows"), so partial data stay fair. It shows Network only once the new map's matched Network study exists. Until then the Network column reads "pending".

## Run order makes live data fair

Today ut-admin queues one netcode's whole suite after another, so a half-finished re-test has complete netcodes next to empty ones. For the re-test, queue **row-major**:

1. Take every std2 row in turn.
2. Run that row for all lineup netcodes, spreading them across the four bench instances, before moving to the next row.

At any moment all netcodes then have the same rows, apart from at most one row in flight. That is what makes the live comparison meaningful.

Implementation: `suite.py files all --suite std2` writes the rows in that order, in blocks of 10 rows with four part files each. The instance moves on by one with every row, so no netcode always runs on the same machine. `retest.sh std2` runs the blocks one after another from a frozen copy of the bench; started again, it continues where it stopped.

Cost: 13 netcodes × 165 rows × ~4.5 min ÷ 4 instances ≈ 40 hours of bench time. Coarse live comparisons become possible after about a quarter of it.

## Steps

1. **Pilot, about 2 hours.** Use Stock, TRUnet and TUS Legacy, one run per aim (body, head, miss, move, feet, self, block, knock, the lie tests, two weapons).
   - Check the NBSPOT picks in the server log, client FPS, tick and resets.
   - Check target stillness with `stuck-analyze.py`. The target should be still less than 5% of the time on non-move rows.
   - Decide from the move rows whether the wall-dodge wall still causes stillness. If it does, move the move-test node further from the wall, or drop the wall bonus for this map and keep the dodge test separate.
2. **Distribute the map.** Copy `DM-NetBench.ut2` to the bench host's server `Maps`, the four runner clients and the stream client. Record its SHA-256 in `network.sha256`-style pins.
3. **Suite std2** (done 17 December, `suite-std2.txt`). The rows and seeds of std1 plus `# map: DM-NetBench`, with a new movement part of the same size (26 runs):
   - `duel` is the main movement test (14 runs): both players move and both clients measure. `duel-wall` (6 runs) keeps wall dodges apart from open floor. `move` (6 runs) stays as the reference;
   - `matrix.sh` and `runner.py` pass the map to `run.sh` (`NB_MAP`), the status feed records it;
   - `suite.py` and ut-admin count a run only for the suite of its map, and ut-admin keeps other maps out of the pooled references;
   - ut-admin imports std2 as a study, so it shows under Studies with coverage and never enters the ranking.
   - Before queueing TUS rows, `netcodes/TAMv45_Alpha.with` must name `TRUNetBenchTusProbe4` (rounds that start within one tick on this map).
4. **Live view.** `publish.sh` builds a second data set from std2 (same showcase scripts with `--suite std2`) into a `LIVE` block. The page switch picks which data the tabs render.
   - Built on 19 December as a page of its own instead of a `LIVE` block: `publish.sh` stages `netbench-showcase.std2.html` from the same page code with std2's runs only, and `public-web/build.py` serves it as `/netcode/admin/std2/` with a suite switch above the tabs. It becomes the public `/netcode/std2/` once `std2.public` exists in the publisher's state directory.
   - A netcode shows once its part of the suite is complete, so every shown netcode has the same rows. Network has no inputs (`network_publish.py --pending`) and nothing is ranked until cal8.
   - TUSHexedNET (`TAMv45_Alpha__tushex`, a variant without `base`) is measured in std2 only and shows on this page only.
5. **Network study on the new map (cal8).** This repeats the cal7 protocol with four draws per cell for every lineup package and TUS's own package, about 8 hours. It is the only Network source the complete ranking accepts (`network_publish.py`).
   - Decided 19 December: the study is part of the suite instead of a separate launch, so a netcode added later gets its Network score from the same runs as everything else. `suite-std2.txt` holds 32 `net-*` rows per netcode (`network_rows.py std2`): body and head aim under the four Network profiles, four draws each. A draw is one connection with its own tc netem seeds for the four shaped directions, the same for both aims and every netcode. Target seed 431 and shooter movement seed 887 are cal7's.
   - Instances as in cal7: a profile's draw always runs on the same bench instance, whatever the netcode and aim, and the four draws of a cell on four different ones (column 11 of the row, ut-admin's `bench`). A run of such a row on another instance does not count (`suite.direct_runs`): it is missing and gets measured again.
   - Queue the rows one draw at a time for all netcodes, four jobs (`net-*-d1` … `net-*-d4`), each using all four instances. Every netcode is then measured in every part of the session, so a change of the host or the route during it does not land on one netcode. Queued netcode by netcode, one netcode's 32 runs would share 36 minutes.
   - What differs from cal7: the rows run on the suite's bench (t36) under the suite's validity rules, without cal7's probe build and trace replay. Within a draw the netcodes run in lineup order, where cal7 shuffled the order per draw. They count under the `inbound` part, which is the only Network part ut-admin knows.
   - Cost: 32 rows × 14 netcodes × ~4.5 min ÷ 4 instances ≈ 8.4 hours.
   - Publication: `network_publish.py --suite std2` (the std2 stage of `publish.sh`) gives every netcode with all 32 runs its Network inputs, resampling ranges and place, like the cal7 overlay does for std1. A netcode without them keeps no scored Network entry and is not ranked; the suite's single-connection rows never stand in. The scales are still anchored to Stock on DM-Rankin (step 6).
   - std1 has the same 32 rows since 20 December 2026, with the seeds and instances of the cal7 plan (`network_rows.py std1`). Its page stays on the cal7 study until every netcode of the page has all 32 runs, then switches to the rows (`network_publish.py --suite std1 --study-until-complete`), so the two sources never share a ranking.
6. **Switch.** When std2 is complete for every lineup netcode and cal8 is validated:
   - re-anchor the Stock references in a new scoring version, because the map moves Stock's numbers too;
   - score smoothness from the `duel` rows (`lag_metrics.py` counts `move` only, which is what std1 has) with a Stock reference measured on them;
   - make std2 the default suite and publish it as the new complete snapshot.

   std1 stays available as an archived snapshot ("DM-Rankin, December 2026") for comparison. It is not merged with std2.

## Decisions needed from Morte

- Should the live view be public, or admin-only until the switch? The recommendation is public: the banner says it is provisional.
- Decided 17 December: wall dodges get their own test (`duel-wall`), the main movement test runs on open floor with both players moving.
- Should the DM-Rankin snapshot stay linked from the page after the switch? The recommendation is yes, read-only.
