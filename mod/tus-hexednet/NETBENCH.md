# Choosing a TUS candidate

## Local weapon comparison

Use the movement command below with controller A, setting `SCENARIO=shock-alt`,
`combo`, `head`, `body` or `lie-head`. Use `LIMIT_GROUND_HEAD_HEIGHT=True` to
exercise the optional Lightning Gun rule. `result.json` uses the checkout's
NetBench analyzers. Compare against a separate baseline build via `OUTPUT_DIR`.
Each scenario uses a second game client, not the std2 weapon suite's bot.

For weapon scenarios, set `FAMILY=tru` (default), `hex` or `tus` on both
clients. Check `tusMode` in the server log for the native TAM submode.
Seeds ending in 3 (e.g. 463) add 60 ms in each direction, not just client
egress. `combo.reg_pct` measures target damage for paired beams with a
client core distance below 250 UU. Check server `NBPEND` against `NBSSHOT`
and `NBDMG`: a direct core impact before the beam is not a lost beam, and a
detonation out of range does not damage the target.

### RC1-log4 moving combo check

```sh
TICK_RATE=72 SCENARIO=combo MOVE_SEED=421 RTT_MS=120 PRESERVE_CORE_LEAD=True \
  SECONDS_PER_RUN=67 bash test/movement.sh /path/to/TAMv45_Alpha.u A 483 combo120
python3 test/combo.py combo120
```

Set `UT2004_HOME` as below. Omit `MOVE_SEED` for a stationary shooter.
Seeds ending in 3 accept symmetric `RTT_MS` of 20, 60, 100, 120 or 150
(default 120). The local check compares the client's core position before
pressing fire with the sampled server endpoint on the beam tick. Only use
lossless trials without dropped launches. Require at least 10 pairs, at
least 90% of aimed cores ending on the beam tick, and median separation
below two 72 Hz ticks of travel (32 UU). This is not a damage metric.
`proj.end_div_uu` instead measures where the client stops seeing the projectile,
which can be much farther ahead with lead enabled.

Local DM-NetBench, 72 Hz, moving shooter seed 421, target seed 483, 67 s
per join, one join per setting. Median aim-to-end error (UU) and number of
aimed cores ending on the beam tick:

| Added RTT | RC1-log3 | RC1-log4 with lead |
|---|---|---|
| 60 ms | 66.8 (35/41) | 5.7 (42/42) |
| 120 ms | 140.4 (10/38) | 5.8 (42/42) |
| 150 ms | 180.8 (15/37) | 7.2 (42/42) |

At 120 ms the near-target damage counts were 0/14 vs 19/21. Median
client disappearance to server endpoint distance increased from 11.2 to
154.7 UU. RC2 enables lead by default. Keep checking visible overshoot in play.
This is a local timing regression check, not a public ranking or a claim
about individual shots in the original match.

Candidate versus unmodified port, seeds 431/442/451, 240 s each, three joins
per build per scenario. Two jitter runs and one higher-loss run, 90 Hz. These
are local comparisons, not reference rankings. Intervals on pooled shots are
95% Wilson intervals and do not capture between-join variability.

| Metric | Original port | Candidate |
|---|---|---|
| Shock Core median endpoint difference, UU by seed | 22.8 / 26.8 / 22.0 | 8.2 / 8.1 / 8.1 |
| Core endpoints paired | 1230 | 1229 |
| Client-seen core hits not registered | 5/202 (1.1-5.7%) | 2/187 (0.3-3.8%) |
| Combo registration | 244/249 (95.4-99.1%) | 248/251 (96.6-99.6%) |
| False LG heads on body shots | 77/474 (13.2-19.8%) | 28/474 (4.1-8.4%) |
| Genuine LG heads registered | 462/474 (95.6-98.6%) | 457/474 (94.3-97.8%) |

Only the matched core handoff changed; the endpoint improvement is consistent,
but the registration intervals overlap. The experimental head rule capped vertical
error on non-falling targets (walking in these tests) in both the initial and
rewound fallback checks. The shipped option is restricted to walking targets
and off by default. The genuine-head result does not establish non-inferiority.

Separate packaged-build checks (one join per scenario and setting): seed 461
gave 21/158 false heads with the option off and 11/158 on, with 154/158 and
158/158 genuine heads respectively. Seed 462 gave a median core endpoint
difference of 8.1 UU (408 pairs) and 83/84 registered combos. These checks
verify the packaged paths; they are not pooled with the candidate runs.

## Local TUS-TRUnet movement comparison

Run from this directory in the source checkout on Linux with user/network namespaces,
`ip`, `tc` and the Preview 23 game install. Use a new output directory per run:

```sh
UT2004_HOME=/path/to/game bash test/movement.sh /path/to/TAMv45_Alpha.u A 410 results-A410
```

Repeat with B and seeds 410/420 (clean), 411/421 (jitter), 412/422 (loss).
A uses ChoicePlayer; B substitutes TAM's AMPlayer for diagnostics only, losing the
per-move knockback hook. Both keep ChoicePawn and TRUnet weapons. The move test
does not fire. Use the last cumulative `role=obs` line in each client.log,
not the sum of snapshots or the target's longer `role=self` recording.

DM-NetBench, 90 Hz, ~250 FPS, 25k netspeed, 240 s per join, 252 measured game
seconds per observer. A: 991 snaps / 25.2 min (39.3/min); B: 1033 / 25.2 min
(41.0/min). In seed order 410, 411, 412, 420, 421, 422 the counts were
205/177/147/166/175/121 and 163/145/179/170/173/203. Mean paired A minus B:
-1.7/min (approximate 95% paired t interval -13.0 to +9.7, six pairs).
No resets or teleports. Dodge variants accounted for 81% of A's snaps in 51%
of frames and 80% of B's in 52%. No consistent controller effect; keep A.
This is not a published std2 score: local NetBench sources, one shared seeded
egress queue per pair of clients, and only two joins per profile. Matching
seeds do not guarantee identical trajectories or packet loss.

### C: prioritize fast airborne movement (test only)

Repeat the command above with `A` and `C` for each seed. Both use ChoicePlayer.
In C the server probe makes ChoicePawn eligible for replication every tick while
falling with horizontal speed above GroundSpeed. This includes more than dodges.
`NBFAST` counts qualifying ticks and how often NetUpdateTime was not yet past
before the override, not packets delivered. No change to physics or hit handling.

Fresh paired runs, same seed order and exposure as above. Observer counts:
A 189/194/180/134/211/157, C 143/173/177/133/185/149. No resets or teleports.
Totals: 1065 vs 960 (42.3 vs 38.1/min). Paired C minus A: -4.17/min
(approximate 95% paired t interval -8.45 to +0.12, six pairs). Dodge variants:
843/173680 vs 770/183788 observer frames (48.5 vs 41.9 snaps per 10000 frames).

Keep C experimental. All six pairs improved on the 10 UU threshold, but frames
with 2-5 UU residuals increased from 61786 to 83214. The moving client's own
snap counts did not improve overall (363 vs 381, longer recording).

### Holdout: C on new movement seeds and network cost

Set `MEASURE_NET=1` on the same command with `A` and `C` and seeds
430/431/432/440/441/442. This requires `nft` inside the disposable network
namespace. `traffic` counts IPv4 bytes including IP/UDP headers at local output
before netem loss, by game port and direction from each client's perspective.
The nominal window is seconds 20 through 238 of the observer process (218 s).
The server probe identifies the two loopback ports; no packet payload is saved.

| Metric | A | C | Paired C minus A (approx. 95% t interval) |
|---|---:|---:|---:|
| Observer snaps/min | 43.77 | 39.01 | -4.76 (-13.89 to +4.36) |
| Dodge snaps/10000 dodge frames, mean of runs | 49.28 | 41.55 | -7.74 (-19.60 to +4.13) |
| Observer frames with 2-5 UU residuals | 17.93% | 23.77% | +5.83 pp (+2.57 to +9.10) |
| Moving player snaps/min | 13.17 | 13.82 | +0.65 (-2.54 to +3.84) |
| Observer receive B/s | 4134 | 4365 | +231 (+129 to +334) |
| Observer send B/s | 6520 | 6543 | +23 (+15 to +31) |
| Moving player receive B/s | 3389 | 3391 | +2 (-58 to +62) |
| Moving player send B/s | 7193 | 7224 | +31 (-66 to +129) |

Six new pairs, 25.2 observer minutes per variant. Observer counts in seed order:
A 195/215/157/169/191/176, C 126/172/154/127/210/194. No resets or teleports.
Clean runs account for 111 of the 120 net fewer snaps. Jitter saved 24 and
the higher-loss profile added 15; two pairs per profile are descriptive only.
The increase in small residuals is not itself proof of visible stutter. Keep
C test-only: the holdout cannot establish an overall benefit and observer
traffic rose 5.6%. This two-client test does not measure a populated server.

### D: event-triggered replication (test only)

With `MEASURE_NET=1`, compare `A` and `D` using the holdout commands above.
Both probes track BenchTarget. D advances a pending update only on first exceeding
GroundSpeed horizontally while falling, a heading change of at least 60 degrees
from the last fast event while still above that speed, or returning to walking
after such a flight. These are motion cues, not exact dodge inputs. `NBFLIGHT`
counts events and scheduling overrides, not actual packet delivery.

Fresh A/D pairs on 430/431/432/440/441/442, 25.2 observer minutes per variant.
Observer counts: A 143/178/183/154/169/168, D 158/184/131/154/149/173.
D won two, tied one and lost three. Do not compare absolute rates against C
from a different set of joins. Intervals below are paired t estimates (95%).

| Metric | A | D | D minus A |
|---|---:|---:|---:|
| Observer snaps/min | 39.48 | 37.66 | -1.83 (-7.98 to +4.33) |
| Dodge snaps/10000 dodge frames, mean of runs | 42.23 | 40.61 | -1.62 (-6.51 to +3.26) |
| Observer frames with 2-5 UU residuals | 18.18% | 18.30% | +0.12 pp (-0.32 to +0.56) |
| Moving player snaps/min | 15.23 | 13.36 | -1.87 (-5.36 to +1.62) |
| Observer receive B/s | 4133 | 4148 | +15 (+2 to +27) |

Seed 432 alone saved 52 snaps, more than the net 46. Retested higher loss
separately on 452/462/472/482/492 (five new pairs, 21 observer minutes each
variant). A 149/153/161/180/156 vs D 164/147/126/157/150: 38.05 vs 35.43/min,
difference -2.62 (-8.24 to +3.00). Observer receive cost +4.7 B/s (-14.0 to
+23.5). Keep A: D costs little here, but neither sample establishes smoother
motion. The higher-loss follow-up is not part of the balanced profile average.

The TRUnet results below are for the reference mod, not this TUS port. On DM-Rankin,
the local two-client probe exercised separate recovered and current moves. A controlled
TRUnet rocket contact during physics changed horizontal velocity from 430.00 to 430.01
before correction and 570.01 after correction (140 UU/s impulse). The probe supplies
known impulses; a separate ordinary rocket checks damage. These are functional checks,
not a comparison of hit rates, latency or knockback against TRUUTComp_v19.

[NetBench export](https://therealunreal.net/netcode/netbench.json), 2026-12-19 00:28 UTC, schema 2, scoring 1.7.0. The tables of this section describe the reference packages. The first rows of TUSHexedNET itself are at the end.

The 90 Hz std1 core ran on DM-Rankin at 248–250 observed client FPS. TUS used the original TAMv45_Alpha game type on Dec 16. MiAHexedNET and TRUnet ran Dec 15 in the benchmark game, 84 standard lag rows per package. The separate cal7 Network work used four connections per cell. The [TUS study](../../docs/netbench/tus-original.md) supersedes the earlier WSUTComp formula comparisons. The full 13-package export and the archived cell counts agree for the retained Network profiles.

| Reference | Damage lost, % (95% range, attempts) | Ghost hits, % (95% range, attempts) | Lightning body misses, nominal 150 ms, % (95% range, attempts) |
|---|---|---|---|
| TUS Legacy | 7.71 (7.05–8.43, 7031) | 3.46 (2.57–4.63, 1237) | 38.75 (34.50–43.18, 480) |
| TUS Softmax | 7.37 (6.78–8.00, 7030) | 2.37 (1.26–4.40, 1257) | 45.42 (41.02–49.89, 480) |
| MiAHexedNET | 4.95 (4.47–5.49, 7054) | 0.30 (0.11–0.79, 1264) | 0.64 (0.22–1.85, 472) |
| TRUnet | 0.91 (0.72–1.16, 7121) | 0.15 (0.04–0.56, 1253) | 0.62 (0.21–1.82, 480) |

At nominal 100 ms Legacy and MiA overlap. At 150 ms, 20 of Legacy's 186 misses had partial damage records below the 50-point cutoff. The other 166 dealt no damage. TUS's 100 ms history is a plausible contributor. The comparison does not isolate its effect. Both Clamp modes also show substantially more ghost hits. Avoid carrying over the TUS buffer formulas.

## Trade-offs

- Use the timing-fixed standalone HexedNET as the reference. It bounds compensation after delayed fire, rejects stale ping replies and maintains its own history. Keep projectile compensation separate. HexedNET v10 and MiA overlap on core damage and ghost rates. The comparison cannot isolate the 200 Hz collision setting from upstream changes.
- Limit how much a client claim can influence the result. In the scripted body-claim test MiA registered 38.9% (31.6–46.7, 157 pairs), Legacy 14.2% (9.6–20.6, 155), Stock 17.2% (12.1–23.9, 157). Moving targets cause hits even on Stock. These are synthetic outcomes, separate from honest ghost hits. TRUnet has a clear damage advantage, but its head-claim rate is 13.7% (9.2–19.8, 161) versus MiA's 1.9% (0.6–5.4, 158). Avoid importing head tolerances or F51 client hit acceptance without independent validation.
- A 20 ms spike tolerance was tried in a smoke test only. It narrows the search in ReconTrace and could lose hits with jitter. Only 45 ms has MiA data, so 45 is the default.
- Movement correction intervals overlap. Keep the TUS controller. The weapons study flags Shock near misses, Flak projectile divergence, Link secondary and self-knockback among MiA's weaker cases. Recheck these separately from Lightning. Shield has no HexedNET replacement.
- The December timing audits found stalls and shooter resets. Prefer the calibrated, repeated Network cells over single joins. The [DM-NetBench retest](../../docs/netbench/retest-dm-netbench.md) was incomplete at export (MiA 122/165, Legacy 128/165). The 120 Hz pilot and v20 fleet study cannot establish behavior on a populated TUS server.

## Before choosing a live profile

Compare Legacy, Softmax and TUSHexedNET on the same TAM binary, map and network draws. Use the [cal7 checks](../../docs/netbench/network-cal7.md) for movement, pacing, ping, loss and resets. Verify active package and fire classes rather than the old player mode for the external module. Repeat at 90 Hz and the actual server tick separately. Retain all connections and partial damage records. Check honest body/head losses, ghost hits, false client claims, projectiles, round resets and server tick under load. No production change follows from a smoke test.

## TUSHexedNET, first rows

Bench 4, 19 Dec 2026: std2 rows with a Lightning Gun, both players moving, both on the same impaired link, 240 s,
90 Hz, DM-NetBench, one run per row. Link "jit" is 25 ms ± 8 ms with 0.5 % loss, "bad" is 30 ms ± 15 ms with 1 % loss
(added one way, measured ping about 40 ms). The other packages are the same rows from the 17 Dec re-test.

| Row (seed 1) | TUSHexedNET | MiAHexedNET | HexedNET v10 | TUS Legacy | TUS Softmax |
|---|---|---|---|---|---|
| body, jit: unregistered % | 0.0 (0/160) | – | – | 0.6 | – |
| body, bad: unregistered % | 0.6 (1/160) | 0.0 | 0.0 | 0.0 | 1.2 |
| head, jit: unregistered % | 1.2 | 0.6 | 1.3 | 9.3 | 6.2 |
| head, jit: headshots lost % | 28.1 | 19.2 | 18.4 | 21.7 | 24.2 |
| head, bad: unregistered % | 0.6 | 1.3 | 0.0 | 6.9 | 6.2 |
| head, bad: headshots lost % | 24.4 | 20.0 | 27.1 | 34.4 | 22.5 |

One run of about 160 shots has a 95 % range of roughly ± 7 points on the headshot rows, so these only show that
TUSHexedNET behaves like the other HexedNET builds. They do not rank it.

The one unregistered body hit on the bad link was shot 1, in two runs out of two. It was the upstream first-shot bug
fixed by `patches/first-shot-client.patch`. These rows were measured before that patch.
