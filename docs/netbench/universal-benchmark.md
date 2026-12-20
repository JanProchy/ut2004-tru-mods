# NetBench: Universal Weapon Benchmark (bench t21+)

NetBench started as a Lightning Gun hit-registration benchmark (`tools/netbench/README.md`). Bench `TRUNetBench_t21` extends it to every UT2004 weapon and fire mode. Each netcode runs through the same scenarios, and the results are comparable across runs, sets, netcodes and bench versions.

The checklist is the set of claims in the UTComp F51 release notes ("F51 HitReg", `UTCompv51.UTCompv20_MutUTComp__hr5`): client, hybrid and server hit registration, projectile sync, client-side knockback, the shield angle, spread parity and translocator prediction. The same tests also run against stock netcode, WSUTComp and TRUnet.

## Contents

- [Design](#design)
- [Weapon profiles](#weapon-profiles)
- [Tests (aims)](#tests-aims)
- [Scenario files](#scenario-files)
- [Log lines](#log-lines)
- [Metric catalogue](#metric-catalogue)
- [F51 claim coverage](#f51-claim-coverage)
- [Comparing results](#comparing-results)
- [Standard suite](#standard-suite)
- [Limitations and phase 2](#limitations-and-phase-2)

## Design

The design keeps the existing LG bench and adds a weapon dimension:

- **Server** (`NBMut`): gives the shooter the weapon of the profile (`?NBWeapon=<id>` on the URL) with unlimited ammo, and logs every server-side fire (`NBSSHOT`). It also logs every damage event (`NBDMG`), and the spawn and end of every server projectile (`NBPROJ`, `NBPEND`). Damage is zeroed in `NBRules` after logging. Momentum stays only where a test measures knockback.
- **Shooter client** (`NBClient`): aims at the target according to the aim. Projectiles lead the target, and falling projectiles use a ballistic solution. The client fires according to the weapon's style:

  | Style | Fire mode |
  |---|---|
  | 0 | single shot on a clear trace |
  | 1 | held trigger |
  | 2 | charge and release |
  | 3 | fire, then detonate (Grenade Launcher): at the grenade's closest approach to the target within the blast radius (+60 uu), when it sticks or rests, or after 2.5 s |
  | 4 | core, then beam (shock combo) |
  | 5 | throw, then teleport (Translocator) |

  Every client-side fire is logged (`NBSHOT`), with the hit chance as the shooter sees it (`p`) and the expected damage (`edmg`). The client also logs its own copies of the projectiles (`NBPROJ`, `NBPEND`), knockback (`NBKB`), the server confirmation (`NBACK`) and teleports (`NBTELE`).
- **Target**: by default a seeded scripted bot (`NBTarget`). In the `knock` test the target is a second human client, which logs the knockback it receives (`NBKNOCK`, `NBKBT`). In the `block` test the bot holds the Shield Gun's shield and sweeps its view ±110°. The server logs with each shot whether the shield was up (`sh=1`).
- **Analysis** (`analyze.py` → `wmetrics.extend`): pairs client and server shots in time, attributes each damage event to a server shot, and computes the metrics below. Every metric has a 95 % interval. The result goes into `result.json` (`schema: 2`) next to the older LG fields.

### Shot pairing

Client and server clocks are unrelated. `align()` finds the offset from a histogram of client-to-server time differences of the first 40 shots, then pairs the shots greedily and monotonically within a window of `min(250 ms, 0.45 × median shot gap)`. The offset follows slow drift as a median of the last 15 pairs.

Client shots without a server pair count as **lost**. Server shots without a client pair count as **phantom**. The spread of the residuals is the fire-command jitter.

### Damage attribution

- **Projectile weapons**: a damage event belongs to the server shot whose projectile was alive at that moment, or ended within 350 ms before it. If several qualify, the shot whose projectile ended nearest in time wins.
- **Instant weapons**: a damage event belongs to the latest server shot at or before it. The slack is `min(40 ms, 0.3 × median gap)`, because the mutator may notice the fire one tick after the damage. The shot must be no more than `max(0.6 s, 2 × median gap)` old.
- Damage counts with its **effective** value, the damage left after the netcode's own game rules (`dmg`, else `odmg`). Events the shield absorbed completely, and duplicate reports a hybrid registration zeroes, don't count as registered. F51's Minigun is an example: both the client report and the server collision reach `TakeDamage`, and the second one arrives with 0. These events are counted in `hit.zeroed_events`.

### Server shots without a fire event

A server fire is normally detected when the weapon's fire mode moves its next-fire time. F51's Bio Rifle fires through an RPC (`HR_ServerGlob`) and never moves it. When no fire was ever detected that way in a run, a new projectile of the measured class counts as a server shot (`NBSSHOT … src=proj`) if:

- the mode is a projectile or translocator fire,
- the projectile is within `200 + 0.3·|v|` uu of the shooter's eye, which leaves out split globs and chunks,
- no shot was counted in the last `min(0.5 × time dilation, 0.5 × fire rate)` seconds.

### Client projectiles and their shots

The client logs each of its own projectiles (`NBPROJ`) with the shot it belongs to. The netcodes spawn them at different moments:

- **Stock**: the replicated projectile arrives after a round trip.
- **NewNet** (WSUTComp, TRUnet): a local fake `NewNet_Fake_*` is spawned, sometimes before the fire is counted. The fake is destroyed when the replicated projectile arrives, and the arrival is logged as a handoff successor (`ho=1`).
- **F51**: a local `HR_Fake_*` is spawned. F51 moves the fire timer by slots, so the fake can appear after the fire was counted. Its projectiles end hidden (`hid=1`) where they explode, without a successor; the owner never sees the real projectile. A hidden end therefore counts as an impact for `end_ms` (`NBKB`) and `pend_ms` (`NBACK`) unless a handoff successor follows.

A projectile goes to the pending shot (`ShotPending`): the fire timer moved, but no projectile shot was counted in the last half fire interval. The second condition matters for F51, which moves the timer once more right after the shot, so its fake would otherwise go to the next shot. Older logs with that shift are renumbered by `wmetrics.fix_early_shots`: a client copy that appears more than half a fire interval before the shot it names goes back to the shot just fired. On a net client, a projectile spawned locally (`Role == ROLE_Authority`) goes to the coming shot (`ShotDue`) if no shot of a projectile mode was counted in the last half fire interval. `Fake_` is stripped from class names, so fakes pair with the server's classes. Flak chunks are only tracked when the chunk is the measured projectile; the shell's chunks are not.

A client end is **replaced** when a handoff successor of the same class appears within 0.25 s after it. Every client-side measure of where a projectile ended (did it hit on the shooter's screen, end divergence, corrections) uses the **terminal** end, the last copy that was not replaced.

### Edge splashes

UT2004's `HurtRadius` traces from the explosion to the target's center. At the edge of the radius the trace often fails, while the client's prediction (`distance < radius + collision radius`) still gives a few HP. A shot the client saw hit only by splash for under `EDGE_DMG = 10` HP is a graze. Grazes are left out of `proj.unreg_pct`, `proj.server_only_pct` and `proj.agree_pct`, and counted in `proj.edge_pct`. With this rule, stock rocket splash went from 21 % to 0 % unreg in the smoke runs.

## Weapon profiles

The profile id is the 10th scenario column (or `WEAPON=` for `run.sh`); `lg` is the default. `dist` is the min–max shooter-target distance in uu.

| id | Class | Mode | Style | dist | F51 claim |
|---|---|---|---|---|---|
| `lg` | XWeapons.SniperRifle | 0 | single | default | client |
| `sniper` | UTClassic.ClassicSniperRifle | 0 | single | 900–3500 | client |
| `shock` | XWeapons.ShockRifle | 0 | single | 900–3500 | client |
| `shock-alt` | XWeapons.ShockRifle | 1 | single (core) | 600–1600 | client |
| `combo` | XWeapons.ShockRifle | 1+0 | combo | 600–1600 | client |
| `mini` | XWeapons.Minigun | 0 | held | 500–1300 | client |
| `mini-alt` | XWeapons.Minigun | 1 | held | 500–1300 | client |
| `ar` | XWeapons.AssaultRifle | 0 | held | 500–1300 | client |
| `ar-alt` | XWeapons.AssaultRifle | 1 | charge 0.25 s | 600–1400 | hybrid |
| `link` | XWeapons.LinkGun | 0 (plasma) | held | 500–1300 | hybrid |
| `link-alt` | XWeapons.LinkGun | 1 (beam) | held | 400–1000 | client |
| `flak` | XWeapons.FlakCannon | 0 | single | 400–1100 | hybrid |
| `flak-alt` | XWeapons.FlakCannon | 1 | single | 600–1400 | hybrid |
| `rocket` | XWeapons.RocketLauncher | 0 | single | 600–1600 | hybrid |
| `rocket-alt` | XWeapons.RocketLauncher | 1 | charge 1.0 s | 600–1600 | hybrid |
| `bio` | XWeapons.BioRifle | 0 | single | 500–1300 | client |
| `bio-alt` | XWeapons.BioRifle | 1 | charge 1.0 s | 500–1300 | client |
| `shield` | XWeapons.ShieldGun | 0 | charge 0.6 s, melee | 400–1600, leash 60 | client |
| `trans` | XWeapons.TransLauncher | 0+1 | throw/teleport | 600–1600 | predicted |
| `mine` | Onslaught.ONSMineLayer | 0 | single | 400–1100 | client |
| `gl` | Onslaught.ONSGrenadeLauncher | 0+1 | fire/detonate | 500–1300 | client |
| `avril` | Onslaught.ONSAVRiL | 0 | single | 600–1600 | client |
| `redeemer` | XWeapons.Redeemer | 0 | single | 1200–3500 | client |

Netcodes replace weapon classes, for example with `NewNet_*` subclasses. The bench finds the weapon the shooter actually holds by `IsA()`, and logs the real class in `NBCFG weapon` and `NBCCFG`.

The Assault Rifle is always a single rifle. UTComp warmup hands out the weapons with `Weapon.Loaded()`, which makes the rifle dual; F51 then also gives it the dual fire rate (×0.55, 88 ms) on the server and the shooter's client, while the other mods keep 160 ms. `NBMut.SingleRifle` clears `bDualMode` and restores the default fire rate and spread, and logs `NBCFG single rifle`. Runs before t21 build `3932efbe` compare F51 at the dual rate against the others at 160 ms.

## Tests (aims)

| Aim | Target | What it measures |
|---|---|---|
| `body` | the body, leading for projectiles | hit registration, projectile sync, confirmation latency |
| `head` | the animated head bone | headshot registration (instant weapons) |
| `miss` | beside the body (a random gap) | ghost hits: damage the shooter didn't see |
| `feet` | the floor in front of the target | splash registration |
| `self` | the floor next to the shooter (Shield Gun: straight down) | own knockback: delay, rate, correction snaps |
| `block` | the body of a bot that holds the shield and sweeps ±110° | shield protection angle on client and server |
| `knock` | the body of a second human client | knockback from another player: client prediction, corrections |
| `move` | (t20 smoothness test, unchanged) | position snaps of a moving player seen by one that stands still |
| `duel` | both players move on open floor (t26) | position snaps seen by both, own corrections, jumps in the own view |
| `duel-wall` | the same beside a wall, the target only does wall dodges (t26) | the same at wall contact |

The `self` test fires only while the shooter stands still on the floor, with one knockback at a time. A charged fire (Shield Gun) is pressed again only half a second after its release was seen, so the next charge doesn't start in the air. `knock` needs a human target (`TARGET=` netem, or `none` for a clean network).

### Duel (both players move)

`duel` and `duel-wall` need a second client (`TARGET=`) and a movement seed for each player (`seed` for the target, `MOVE=` for the shooter). Nobody fires. Both run the maneuvers of `move`; `duel` leaves out the wall ones, in `duel-wall` the target does nothing else. Maneuvers that launch a player head back to the spot, so resets stay rare (`move` on DM-NetBench had 11 to 17 in four minutes).

Both clients measure, from the moment both players move:

- `NBSMOOTH role=obs`: position snaps of the opponent (10 uu and more). **Headline** `snaps_min`, both directions pooled, so one 240 s run holds 480 s of observation.
- `NBSMOOTH role=self`: corrections of the own pawn (`smooth_self`).
- `NBANGLE`: jumps of the direction to the opponent, 0.35 degrees and more (`duel.view`). Both players' corrections count here by what they do on screen. The own aim is not part of it.

`NBDUEL` on the server checks the test itself: how often each player stood still on the ground (`duel.still_pct`) and the distance range (`duel.dist_uu`). A run without both clients' logs has no result.

The snap rates of `duel` and `move` are different quantities. Compare netcodes within one aim only.

## Scenario files

Scenario files (`matrix.sh`) gain a 10th column, `weapon` (empty = `lg`). Rows with fewer columns keep their meaning.

```
# label  mode  aim  netem  seed  package  move  target  tick  weapon
utc51-w-rocket-knock-jit  newnet  knock  'delay 25ms 8ms distribution normal loss 0.5%'  124  UTCompv51.UTCompv20_MutUTComp__hr5  ""  'delay 25ms 8ms distribution normal loss 0.5%'  90  rocket
```

`run.sh` picks the bench package. Non-trust weapon runs (weapon set and not `lg`) and the aims `feet`, `self`, `block` and `knock` use `TRUNetBench_t21`, `move` uses t20, `duel` and `duel-wall` use t26, `lie-body` uses t24, other lying-client tests use t23, and remaining LG tests use t19. Set `PB=` to override.

On DM-NetBench (suite std2) every test runs on `TRUNetBench_t36`; the shield gun rows run on `TRUNetBench_t37` since 20 December 2026. t37 is t36 plus one thing: when `GetWeapon` leaves no pending weapon, the bench client switches to the bench weapon directly. Under NetcodePlus on WSUTComp `GetWeapon` did nothing for the stock shield gun, the shooter kept its Assault Rifle and the four shield rows had no shot. Netcodes where `GetWeapon` works never take that path (WSUTComp checked). In std1 (DM-Rankin, shield rows on t21) only NetcodePlus runs its four shield rows on t37; the other netcodes keep their t21 results, so NetcodePlus's shield numbers there come from a newer bench build than the rest of the row. It differs from the older builds in what an open map and small samples showed (17 December review):

- A live target may go 1000 uu from its spot before it is put back (650 uu before). Moving players also hold their distance with the forward and back keys. Strafing while facing the other player drifts backwards, and without walls that took the target out of bounds 7-22 times per run.
- `knock`: the target strafes without dodges or jumps and walks back to its line after every push. TUS's game type turns pushing enemies off (`EnemyBoost=0`), so its earlier runs measured nothing; the bench now sets it to 1. Pushes the engine drops on the server are counted apart (`kb.other_srv_lost_pct`); before t36 they counted as never seen, and the share depended on how often the target happened to run towards the rocket.
- `ar-alt`, `bio-alt`, `gl`, `avril`, `redeemer`: the bot target strafes 2.5-4.0 s in one direction, up to 900 uu from its spot, without dodges or jumps. Only 1-14 shots per run counted towards the headline before. The aim now follows the AVRiL's growing acceleration, measures the real pull on falling projectiles (about half of the zone's gravity, so grenades passed 180 uu above the target) and ignores the small blobs of a charged bio shot. `ar-alt` is held to full speed at 700 uu. The AVRiL's recoil is off, because it carried the still shooter away.
- `block`: the target does not dodge. It dodged along its swept view and off its line.
- The shooter waits 20 ms after the weapon is ready before it presses again. Pressing at once made its fire interval a few ms shorter than the server's, which fires on the next tick. Shots queued up, and after 4 minutes the server fired up to 1 s after the client (rockets). The walls of DM-Rankin broke the queue from time to time, an open map never does.
- `trans`: the shooter keeps its aim until the teleport. It turned back to the target on the press, a frame before the beacon left, so every beacon flew at the target and now and then the teleport telefragged it, which ended the measurement. A run on this map with no shot for 30 s is now invalid.
- Every run also measures the line between the runner and the bench host (`link.txt`, one TCP connect every 0.25 s outside the game). A stall of the line makes the run invalid, and `retest.sh` repeats it: probes slower than the run's median + 100 ms in a row, 1 s or more of them in a run. One slow probe between normal ones is a single lost packet and counts nothing (since 19 December; before, every slow probe counted in full and three lost packets threw a run away).
- `redeemer`: the weapon ignores `SuperMaxOutAmmo`, so the bench fired it once per run. It now gets a new round after every shot and waits until the last explosion is over.

Ready-made sets:

- `scen-weapons-smoke-{1..4}.txt` (one per bench instance): stock, WSUTComp, TRUnet and F51. 34 rows each (every profile and its main tests), clean network.
- `scen-weapons-{1..4}.txt`: the same 34 rows at two network qualities. `jit` is `delay 25ms 8ms normal, loss 0.5 %`; `bad` is `delay 30ms 15ms pareto, loss 1 % 25 %`.

Label scheme: `<netcode>-w-<weapon>-<aim>-<net>`.

Each run also records the client's interface byte counters for the measured part of the run (`client-net.txt`, `target-net.txt`: `rx0 tx0 rx1 tx1 secs=`).

## Log lines

All lines are `key=value`. Times `t` are the logging side's `Level.TimeSeconds`.

| Tag | Side | Fields |
|---|---|---|
| `NBCFG weapon` | server | `id class loaded mode style hold aimkind melee leash dist td` |
| `NBCCFG` | client | `weapon class loaded mode style hold` |
| `NBSHOT` | client | `n mode w p edmg proj body head aimhead dist tv ph miss gap sv`, `bang` (block), `combo cd` (combo) |
| `NBSSHOT` | server | `mode n bang tv sh`, `src=proj` (`sh=1`: the target's shield was up; `src=proj`: counted from a new projectile, see below) |
| `NBDMG` | server | `odmg dmg type head who(t/s/o) by mz keep hz hd tv bang` |
| `NBPROJ` | server | `id cls shot hid x y z v dx dy dz` (direction ×1000) |
| `NBPROJ` | client | `id cls shot ms d0 v ho jump dx dy dz` (`ho=1`: a handoff successor) |
| `NBPEND` | server | `id age x y z td hit hdmg shot` |
| `NBPEND` | client | `id age x y z direct sdmg td corr corrmax hid shot` (`hid=1`: hidden, not destroyed: a NewNet handoff or an F51 impact) |
| `NBACK` | client | `st odmg n shot_ms pend_ms` (server confirmation of a hit) |
| `NBKB` | client | `shot_ms end_ms dv [pre]` (own knockback, `dv=0` = none within 3 s; `pre=1`: applied in the release frame before the shot was counted, F51 shield) |
| `NBKNOCK`, `NBKBT` | target | `n sn mz ago_ms`; `sn ms dv` (push from the shooter: seen before or after the server's notice; `sn` = the `n` of `NBPUSH`) |
| `NBPUSH` | server | `n pre push moved phys stamp ticked v0..v3`: the target's speed along the push before it, and speed/physics right after, at 50, 200 and 500 ms. `moved` > 0: the hit came inside the target's own move |
| `NBKSMOOTH` | client, target | snap summary after knockback (`role=kb` own pawn, `kbobs` the shooter's view of the target) |
| `NBCOMBO`, `NBCOMBOV` | client | lost cores; `ms` from the combo beam to the visible explosion |
| `NBTELE`, `NBSTELE` | client, server | `n ms jump`; `jump` |
| `NBDET` | client | `n fly_ms gd gph` (Grenade Launcher detonation; distance to the target and physics when detonate was pressed) |
| `NBCW` | client | per-weapon fire and confirmation counters |
| `NBSTAT`, `NBCSTAT` | server, client | `tick ping`; `fps` |

## Metric catalogue

Every metric is `{v, lo, hi, n, unit}` in `result.json` → `w.metrics`. The confidence intervals are 95 %:

- rates: Wilson
- counts per minute: Poisson
- ratios against an expected count: delta method
- means: normal
- medians and percentiles: seeded bootstrap with 400 resamples, so re-analysing a run reproduces the numbers

### Shots: the input path

| Metric | Definition |
|---|---|
| `shot.client`, `shot.server` | fires of the measured mode on each side |
| `shot.parity` | server ÷ client fires |
| `shot.lost_pct` | client fires the server never executed |
| `shot.phantom_pct` | server fires without a client fire |
| `shot.cmd_jitter_ms` | interquartile range of the client→server fire delay |
| `shot.rof_client`, `shot.rof_server` | nominal ÷ median fire interval (1.0 = stock rate; for example the dual-AR warmup rate bug, or refire timer drift) |

### Hits: instant weapons (lg, sniper, shock, mini, ar, link-alt, shield)

| Metric | Definition |
|---|---|
| `hit.unreg_pct` | shots with `p ≥ 0.99` (a sure hit on the shooter's screen) that the server didn't register |
| `hit.ghost_pct` | shots with `p ≤ 0.01` (a sure miss) that the server registered |
| `hit.reg_ratio` | server-hit shots ÷ Σp. For spread weapons `p` is the share of 48 rays of the engine's spread cone that hit the target, as the client sees it; 1.0 = registration matches what the shooter saw |
| `hit.brier` | mean (p − registered)²: calibration of the shooter's view against the server (0 = perfect) |
| `hit.dmg_ratio` | server damage ÷ expected damage on the client |
| `hit.server_events` | damage events on the target |
| `hit.zeroed_events` | damage events with damage before rules but 0 after (a suppressed duplicate report, or fully absorbed) |
| `hit.unattributed` | damage events not tied to any shot (should be 0) |

### Hits: projectiles (shock-alt, flak, flak-alt, rocket, rocket-alt, bio, bio-alt, link, ar-alt, mine, gl, avril, redeemer)

The client tracks its own copy of each projectile to the end: did it hit the target on the shooter's screen (`sdmg > 0`), and was it a direct hit?

| Metric | Definition |
|---|---|
| `proj.seen_hit_pct`, `proj.direct_pct` | shots that hit on the shooter's screen (splash or direct) |
| `proj.unreg_pct` | hits on the shooter's screen without server damage |
| `proj.server_only_pct` | misses on the shooter's screen with server damage (hybrid registration, fly-through) |
| `proj.agree_pct` | shots where client and server agree (hit/hit or miss/miss) |
| `proj.edge_pct` | shots the client saw only graze (splash, not direct, under 10 HP). Left out of the three rows above |
| `proj.dmg_ratio` | server damage ÷ damage the client expected |

### Projectile sync

| Metric | Definition |
|---|---|
| `proj.spawn_ms`, `proj.spawn_p95_ms` | client fire → its projectile visible |
| `proj.copies` | client tracks ÷ server projectiles (above 1 = duplicates) |
| `proj.handoff_pct`, `proj.handoff_jump_uu` | shots whose client projectile was replaced (fake → replicated), and the visible jump |
| `proj.corr_pct`, `proj.corrmax_p95_uu` | client projectiles corrected in flight, largest correction |
| `proj.dir_err_deg`, `proj.dir_err_p95_deg` | angle between the client's and the server's initial direction of the same projectile (spread pattern parity, flak chunks) |
| `proj.end_div_uu`, `proj.end_div_p95_uu` | distance between where the client's copy ended (following handoffs) and where the server's ended |
| `proj.life_diff_ms` | client lifetime − server lifetime (fuse and bounce sync) |

### Confirmation and knockback

| Metric | Definition |
|---|---|
| `ack.ms`, `ack.minus_ping_ms` | fire (instant, combo: the beam) or the end of the client's projectile → server hit confirmation on the client. For projectiles the confirmation can come before the client's copy ends, so the value can be negative. Minus ping = server-side overhead. Skipped for rapid fire (< 0.5 s) |
| `kb.self_rate_pct`, `kb.self_ms`, `kb.self_p95_ms` | own knockback (`self`): share of the client's self shots that pushed the shooter, delay from fire (instant) or impact (projectile). Client-side knockback shows `≪ ping`. F51 pushes the shield jump in the release frame, before the bench counts the shot; it is logged with `pre=1` and 0 ms. Logs from builds before that fix show the landing instead (≈ 800 ms). For projectiles, wmetrics measures from the end (NBPEND) of the shot's own projectile nearest to the knock, not from the bench's `end_ms`: after a handoff (ws, TRUnet) that points at the previous shot's end, and the knock arrives in the explosion frame, a tick before the bench notices the projectile gone (clamped to 0) |
| `kb.self_shot_ms` | projectiles: fire → own knockback, flight included. An explosion the server draws carries its knock with it, so `kb.self_ms` is 0 there too; this one shows the round trip under latency |
| `kb.self_dv`, `kb.self_server_mz` | velocity change on the client, momentum on the server |
| `kb.self_snaps_min`, `kb.self_snap_uu` | position corrections ≥ 10 uu within 1.5 s after an own knockback |
| `kb.other_pre_pct`, `kb.other_pre_ms` | (`knock`) pushes the target client applied before the server's notice, and by how much earlier |
| `kb.other_after_ms`, `kb.other_none_pct` | pushes applied only after the notice; pushes the target client never saw. Since t36 only pushes that the server itself kept count |
| `kb.other_srv_lost_pct` | (t36) pushes the server's own copy of the target did not take. The engine moves a player inside its own move packet; when that move runs into the projectile, the engine sets the velocity from the move and the push is gone. It happens with every netcode, only to targets running towards the shot (about half of those hits), so it says nothing about the netcode |
| `kb.view_snaps_min`, `kb.view_snap_uu` | snaps of the target in the shooter's view after a confirmed hit |

### Weapon-specific

| Metric | Definition |
|---|---|
| `block.leak_pct` | shots registered within 0–59° of the shield's axis (server angle) |
| `block.false_pct` | shots blocked at ≥ 80° |
| `block.edge_deg` | angle where half of the shots get through, interpolated between 10° bins. Stock ≈ 68°; F51 claims a restored 68°. `w.block_bins` has the raw bins |
| `block.angle_err_deg` | client vs server shield angle of the same shot |
| `combo.tried`, `combo.reg_pct` | combo beams fired; near combos (core < 250 uu from the target at the beam, as the shooter saw it) that damaged the target within 350 ms of the server's beam |
| `combo.geo_miss_pct`, `combo.hit_pct` | combos whose core was ≥ 300 uu from the target (a miss by geometry, not by the netcode); combos that damaged the target, all tries |
| `combo.seen_pct`, `combo.vis_ms` | combo explosion visible on the shooter's client, delay from the beam |
| `combo.lost_cores` | cores that vanished before the beam |
| `tele.ok_pct`, `tele.ms`, `tele.p95_ms` | teleports done on the client, delay from the teleport command |
| `tele.server`, `tele.parity` | teleports on the server, server ÷ client |
| `det.count`, `det.gd_uu`, `det.stuck_pct` | Grenade Launcher detonations, distance to the target, grenades stuck to a pawn |

### Cost and run health

| Metric | Definition |
|---|---|
| `net.client_rx_kbps`, `net.client_tx_kbps` | client bandwidth (interface counters) |
| `net.ping_ms` | median scoreboard ping |
| `srv.tick_p5` | 5th percentile of the server tick rate |
| `cli.fps_p5` | 5th percentile of the client fps |

`w.warnings` lists health problems:

- server tick or client fps p5 below 80 % of nominal
- fewer than 90 % of the shots paired
- fewer than 20 shots
- more than 5 % of the damage events unattributed

The metrics stay, but such runs shouldn't be compared without a look.

### Headline fields

For non-LG weapons and the aims `self` and `block`, `result.json` overrides the LG headline fields, so the existing set views show one number per run:

- `shots` and `hits` in the weapon's own terms.
- `unreg_pct` and `unreg_ci`:
  - instant weapons: `hit.unreg_pct` with at least 20 sure shots, otherwise 1 − `hit.reg_ratio`
  - projectiles: `proj.unreg_pct`
  - combo: 1 − `combo.reg_pct`
  - `self`, `block`, `trans`: `None`
- `ghost_pct` for `miss`.

### Metrics added beyond the original LG benchmark

The F51 notes don't mention these, but they catch problems a hit counter cannot see:

- **Fire-command loss, phantom fire and command jitter**: the input path itself. A netcode can register every shot it receives and still lose fires under packet loss.
- **Rate-of-fire parity** on both sides: refire timer drift, and bugs like the dual-AR warmup rate.
- **Brier score and the spread-aware registration ratio**: a valid registration rate for spread and held-trigger weapons, where "the shooter saw a hit" is a probability.
- **Damage parity**: registered damage against the damage the shooter expected, which catches wrong falloff and charge on the server.
- **Projectile duplicates, handoff jumps, in-flight corrections, end divergence and lifetime difference**: what the shooter sees against where the server applied damage.
- **Confirmation latency minus ping**: hit-sound delay beyond the network.
- **Block angle error**: the shield's angle on the client against the server.
- **Bandwidth and run health**: the cost of a netcode, and a guard against comparing broken runs.

## F51 claim coverage

Every testable claim in the release notes maps to a test and a metric. "visual" means the claim is about rendering only; "–" means no test yet (see [phase 2](#limitations-and-phase-2)).

| Weapon | Claim | Test (weapon/aim) | Metrics |
|---|---|---|---|
| Shield Gun | primary uses client registration | shield/body | `hit.unreg_pct`, `hit.reg_ratio`, `hit.dmg_ratio` |
| | no desync between charge and shield dome | shield/body | `shot.parity`, `shot.lost_pct`, `hit.dmg_ratio` |
| | protection threshold back to ≈ 68° | lg/block | `block.edge_deg`, `block.leak_pct`, `block.false_pct`, `block.angle_err_deg` |
| | shield jump knockback on the client | shield/self | `kb.self_ms` (≪ ping), `kb.self_rate_pct`, `kb.self_snaps_min` |
| | meshes, sparks, animations, ammo bar | – | visual |
| Assault Rifle | bullets client, grenades hybrid | ar/body, ar-alt/body | `hit.reg_ratio`, `hit.brier`; `proj.unreg_pct`, `proj.server_only_pct` |
| | grenades no longer fly through on a server hit | ar-alt/body | `proj.end_div_uu`, `proj.server_only_pct` |
| | grenade visible immediately, one synced copy | ar-alt/body | `proj.spawn_ms`, `proj.copies`, `proj.corr_pct`, `proj.end_div_uu` |
| | charge computed on the client | ar-alt/body | `proj.dir_err_deg`, `proj.end_div_uu` (indirect) |
| | own grenade knockback on the client | – | ar-alt/self is possible, not in the default set |
| | point-blank fuse, dual AR warmup rate | – | `shot.rof_*` would show the rate in warmup (not run) |
| Bio Rifle | glob hits client | bio/body, bio-alt/body | `proj.unreg_pct`, `proj.agree_pct` |
| | globs no longer shift after sticking at high ping | bio/body (bad net) | `proj.end_div_uu`, `proj.corr_pct`, `proj.corrmax_p95_uu` |
| | lift, animation | – | map-specific / visual |
| Shock Rifle | beam, core and combo client | shock/body, shock-alt/body, combo/body | `hit.unreg_pct`, `proj.unreg_pct`, `combo.reg_pct` |
| | a miss on the shooter's screen doesn't count | shock/miss | `hit.ghost_pct` |
| | combo explosion immediate | combo/body | `combo.vis_ms`, `combo.seen_pct`, `combo.lost_cores` |
| | own core and combo knockback on the client | – | shock-alt/self is possible |
| Link Gun | beam client, plasma hybrid | link-alt/body, link/body | `hit.reg_ratio`, `hit.dmg_ratio`; `proj.*` |
| | beam rendering, colors | – | visual |
| Minigun | both modes client | mini/body, mini-alt/body | `hit.reg_ratio`, `hit.brier`, `hit.dmg_ratio` |
| | direction updates immediately | mini/body | `hit.brier` (indirect), otherwise visual |
| Flak Cannon | chunks and shells hybrid | flak/body, flak-alt/body | `proj.unreg_pct`, `proj.server_only_pct`, `proj.agree_pct` |
| | same spread pattern on client and server | flak/body | `proj.dir_err_deg` (≈ 0 with a shared seed) |
| | same shell trajectory | flak-alt/body, flak-alt/feet | `proj.end_div_uu`, `proj.life_diff_ms` |
| | own shell knockback on the client | flak-alt/self | `kb.self_*` |
| Rocket Launcher | rockets hybrid, no fly-through | rocket/body, rocket-alt/body, rocket/feet | `proj.*`, `proj.end_div_uu` |
| | own rocket knockback on the client | rocket/self | `kb.self_*` |
| Lightning Gun | main beam client | lg/body, lg/head | `unreg_pct`, `head_lost_pct`, `hit.*` |
| | a miss on the shooter's screen doesn't count | lg/miss | `ghost_pct` |
| | headshots from the side | lg/head | `head_lost_pct` (the bot doesn't crouch) |
| | secondary arcs on the server, zoom, models | – | not isolated / visual |
| Sniper Rifle | bullets client, no server-only hits, headshots | sniper/head, sniper/miss | `head_lost_pct`, `hit.unreg_pct`, `hit.ghost_pct` |
| Translocator | throws and teleports predicted | trans/body | `tele.ok_pct`, `tele.ms` (≪ ping), `tele.parity`, `shot.parity` |
| | telefrags confirmed by the server | – | phase 2 |
| Mine Layer | mine explosion hits client | mine/body | `proj.unreg_pct` (approximate: spider mines) |
| Grenade Launcher | explosion hits client | gl/body | `proj.unreg_pct`, `det.*` |
| | grenade visible immediately, bounce sync | gl/body | `proj.spawn_ms`, `proj.end_div_uu`, `det.gd_uu` |
| | grenades stick to the player's skeleton | gl/body | `det.stuck_pct` |
| AVRiL | rocket hits client | avril/body | `proj.unreg_pct` |
| Redeemer | warhead impact client, explosion server | redeemer/body | `proj.unreg_pct` (few shots per run) |
| Movement | own knockback immediate | */self | `kb.self_ms`, `kb.self_shot_ms` (projectiles, under latency) |
| | knockback from others computed on the client | rocket/knock | `kb.other_pre_pct`, `kb.other_after_ms`, `kb.self_snaps_min`, `kb.view_snaps_min` |
| | movement continues through packet loss | move (t20) | `snaps_min` on the bad network |
| | player collisions, teleporters, jump pads, lifts | – | phase 2 |

## Comparing results

### Conditions and scenario id

`wmetrics.conditions()` describes a run by everything except the netcode:

```
bench weapon aim net tick map fps netspeed shooter target secs   (+ seed, move_seed)
```

- `net` is a slug of the netem string (`clean`, `d25j8l0.5`, `d30j15l1`).
- `shooter` is `still` or `moving`.
- `target` is `bot` or `h-<net>` (a human target with its netem).

The **scenario id** `weapon.aim.net.shooter.target.tick` names the test. The **condition fingerprint** `cond_fp` (10 hex characters) hashes the conditions without the seeds. Runs with the same `cond_fp` are repeats of the same measurement and can be pooled. Runs that differ only in the netcode are directly comparable.

Rules:

1. Compare netcodes only within the same `cond_fp`.
2. Repeats use different seeds (`seed`, `MOVE`). Pool them, never pick one.
3. Different bench versions, for example t19 against t21 for LG, compare only after a validation run shows equal results. Then use `--ignore bench`.
4. A run with `w.warnings` needs a look before it is compared.

### `export.py`

```bash
# long format: one row per run × metric (JSON lines, or CSV for spreadsheets and other benchmarks)
python3 -I tools/netbench/export.py rows --csv all.csv ~/netbench-results
# compare netcodes per condition against an anchor (default stock), all metrics or a prefix
python3 -I tools/netbench/export.py compare --anchor stock ~/netbench-results/sets/<set>...
python3 -I tools/netbench/export.py compare --anchor WSUTComp_V30 --metric proj. --json <paths>
```

Columns of `rows`: `run set label netcode netcode_name scenario_id cond_fp weapon aim net shooter target tick bench seed move_seed secs metric v lo hi n unit`. The `rows` mode also reads runs older than t21, whose LG headline fields come out as `base.*` metrics, so old and new sets land in one table.

`compare` pools each netcode's repeats of the same condition:

- rates (`%` with `n`): pooled k/n with a Wilson interval
- other metrics: mean over the runs with a t interval; a single run keeps its own interval

The difference to the anchor gets a normal-approximation interval, `d ± 1.96·√(se² + se_anchor²)` with `se = (hi − lo) / 3.92`. `*` marks a difference whose interval excludes 0.

`showcase-weapons.py` pools the same way per scenario and netcode and writes the result into the "All Weapons" tab of `docs/netbench-showcase.html`. Each test shows a headline metric: unreg for hits, ghost hits for `miss`, the block edge for `block`, the own knockback delay for `self`, combo registration and teleport delay. A netcode is marked best only when its 95 % interval doesn't overlap any other netcode's. A cell of a ranked metric takes part in marks, verdicts and the "Tests won" tally only with n ≥ `min_n.weapons.min_n` of `scoring.json` (30 samples) and a 95 % range; per-minute (`/min`) cells, whose n is the event count (so 0 events is a result, not missing data), need `min_n.weapons.min_minutes` (1 minute) observed instead, taken from the cell's exposure minutes or inverted from its Poisson range. Below the minimum the page greys the value as insufficient data; a cell with enough data but no range shows "no 95% range" and gets no mark; descriptive metrics are never gated; n = 0 shows no value. With fewer than 2 netcodes passing, a test shows "insufficient data" / "no 95% range" instead of a verdict. "Tests won" counts, per netcode, the tests with a winner in which that netcode passes. `--since` leaves out runs of older bench builds.

The ranking of the lag test (Results tab, computed in the page from `RAW`):

- **Pooling.** Each metric (damage lost, ghost hits, smoothness) is pooled over the scenarios every netcode has, and each scenario weighs the same.
- **95 % range.** The range is Wilson (rates) or Poisson (snaps per minute), widened by the overdispersion `φ = max(1, between-run variance / variance of the count model)`. Snaps come in bursts (`φ ≈ 2`), so without it noise looked like a real difference. "Tied" = the range overlaps the best one's.
- **Score.** `tools/netbench/scoring.json` is the one definition of the score: the weight presets (Editorial v1, an opinion, and Equal), the fixed per-metric anchors (Stock's value = 0 points, nothing lost = 100; smoothness on an absolute snaps/min scale), client trust from all four lying-client tests as the excess over Stock, the min-n rules, the score's heuristic sensitivity range and the tiers (`=2` = the range overlaps the tier leader's). A netcode missing a weighted metric is unranked, never scored on fewer metrics. `scoring.py` implements it for `showcase-export.py`; the page embeds a copy (`scoring.py sync-html docs/netbench-showcase.html`; `--check` fails when the copy is stale) and repeats the functions in its SCORE-LIB block. The Hitreg & Move tab scores its own three metrics with the default preset's weights on the same scales.

The Fingerprint radar shows the score's points (edge = 100, centre = 0) on the axes damage, inbound jitter and high ping (Network's two components), client trust and ghost hits, plus smoothness while the Results ranking's active weights include it; its centre shows that ranking's score.

To compare with another benchmark, map its numbers into the long format, using the same `metric` names where the definition matches. The scenario id gives the join key.

## Standard suite

The public page (/netcode/) compares netcodes on the **standard suite**: matched scenarios and game seeds for every netcode. When a netcode releases a new version, the suite is run again for it and its new numbers replace the old ones.

Files in `tools/netbench`:

| File | What it holds |
|---|---|
| `suite-std1.txt` | The rows: `id aim netem seed move target tick weapon`. The header holds `# name:` and `# secs:` (the run length). |
| `lineup.json` | The netcodes: `key` (results key: package without the mutator class, or `stock`), `package` and `mode` (what a run gets), `slug` (run label prefix), `name`, `short`, `color`, `tag`, `desc`, `author`, `version` (the measured build), and optionally `source` (URL), `since`, and `was` / `was_version` (the previous package, see below). The one source of names and colours: the page and ut-admin both take them from here. |
| `suite.py` | Coverage per netcode (`status`) and scenario files for `matrix.sh` (`files`). |
| `showcase-lag.py`, `showcase-weapons.py --suite std1` | Write the suite runs into the page (`RAW`, `WEAPONS`). |
| `publish.sh` | Rebuilds the page and deploys it when it changed (`ut-netbench-publish.timer`, every 30 min). |
| `scoring.json`, `scoring.py` | The score's spec (weights, anchors, trust, min-n, ranges, tiers) and its Python implementation. `scoring.py sync-html PAGE [--check]` copies the spec into the page's `SCORING` block. |
| `showcase-export.py` | `/netcode/netbench.md` and `netbench.json`: every number of the page as text and JSON (for AI assistants and scripts), written by the site build. Scores with `scoring.py`; `netbench.json` (`schema_version` 2) carries both preset rankings with tiers, the client trust (LIE) data, the bench conditions and the git revisions. It repeats the page's pooling and best / behind rules: change both together. |

### std1: 165 runs of 4 min per netcode

| Part | Rows | What it measures |
|---|---:|---|
| `lag` | 84 | Eight symmetric high-ping tests plus LG hit registration: 13 scenarios × 4 seeds (body, head, near miss; clean, jitter, bad network; standing and dodging shooter; human and bot target). Smoothness: clean, jitter and bad network × 8 seeds. |
| `weapons` | 62 | Every weapon profile and test (aim) on jitter and bad networks, mostly with a bot target. LG body, head and miss are in the lag part. |
| `trust` | 14 | Four Lightning Gun tests plus ten Shock and classic sniper runs. |
| `inbound` | 5 | Inbound jitter and asymmetric delay. |

`suite-std2.txt` is std1 on DM-NetBench (`# map:`) with 14 `duel`, 6 `duel-wall` and 6 `move` runs in place of std1's 26 `move` runs. It is a study until it replaces std1, see [retest-dm-netbench.md](retest-dm-netbench.md). It also holds 32 `net-*` runs, the Network study as part of the suite (four matched connections per scored cell, `network_rows.py`, see [the re-test plan](retest-dm-netbench.md)): 197 runs per netcode.

All runs are 240 s at 90 Hz. Cost: about 4.5 min per run with setup, so 165 runs take about 3.1 hours on four instances.

Why many short runs instead of a few long ones:

- Runs differ more from each other (seed, spawn spot, timing) than the counting error within one run. 4 runs × 4 min give a better estimate than 1 run × 16 min.
- Movement seeds match across netcodes. Standard runs draw network jitter and loss independently. Timing and actual target paths can differ.
- Smoothness counts are noisier than hit counts, so its scenarios get 8 seeds.

### Which runs count

A run counts for a row when all of these hold:

- It is done and has a result.
- Its label ends with `-<row id>`.
- Its netcode equals the lineup `key`.
- Its aim, netem, target, tick, weapon, move seed and seconds equal the row's. The game seed must match. Older sets recover it from the run record.

The newest run of each row wins, so a rerun replaces the earlier run. A netcode's part (`lag`, `weapons`) is complete when every row has a run. The page swaps a netcode to the suite's numbers per part, only once that part is complete. Until then it keeps what it showed before and marks the row "older data".

Scoring 1.4.0 fixes the Results cohort to the core std1 manifest. Each scenario weighs the same. High ping contributes to Network and 120 Hz stays available for exploration. Damage counts one trial per shot, with half loss for a headshot downgraded to a body hit. The range uses effective exposure for equal scenario weights and run dispersion. Score and trust ranges are sensitivity estimates.

Trust and network builders require matching disk records including seed, duration, target and both inbound profiles. A trust cell uses paired outcomes only. Local trace verification is measured over client attempts and cannot verify claim delivery. Lateral trials use t24 or newer. Each complete shuffled block covers both sides at all six gaps. The client waits for server confirmation before changing aim. Check coverage before deploying. An empty or failed required builder stops publication.

### A new netcode version

- **Same key** (same package name, e.g. a rebuilt `.u` file):
  1. Set `"since": "<YYYYMMDD-HHMM>"` in its lineup entry. Runs older than that no longer count for it. Remove `"was"` and `"was_version"` from the entry: with both, the page would label the previous set with the older package's version and take weapons from that package.
  2. Queue the whole suite.
  3. Until the new runs are complete, the page keeps the previous complete set, marked "previous version". Lag selects the older runs until every standard row has arrived; weapons, trust, inbound and high ping follow it.
- **New package, same netcode** (e.g. `WSUTComp_V30` → `WSUTComp_V34`):
  1. Change the entry's `key`, `package` and `version`, and set `"was": "<old key>"` and `"was_version": "<old version>"`. Keep the `slug`.
  2. Queue the whole suite for it. Remove queued jobs of the old package, since the runner would still measure it.
  3. Until the new runs are complete, the page shows the old package's complete set under the new entry, marked "outdated: <was_version>". Lag selects the previous package until every standard row has arrived. Weapons, trust, inbound and high ping use that same package snapshot. Coverage counts the incoming version.
  4. Give the old key an "(old)" name in ut-admin (`netcodes.ts` `KNOWN`, `status.py`), so its runs don't merge with the new ones.
- **New netcode**:
  1. Add a new lineup entry and queue the whole suite for it. The page shows the entry once it has runs.
  2. To drop a netcode, delete its entry. The page and ut-admin drop it, and the runner skips suite jobs of a netcode that is no longer in the lineup (it reports them failed with a note).

A third-party package that needs another package (HexedNET needs HexedSRC) gets that dependency by hand:
- `<dep>.u` and `.int` into `/opt/ut2004-bench{,2,3,4}/System/` on the server.
- `<dep>.u.uz2` into `/var/www/ut2004-redirect/`.
- `<dep>.u` and `.int` into `~/ut2004-client/System` on the bench machine, hard-linked into `~/ut2004-client-*/System`.

The netcode package itself goes to `/srv/ut-build-thirdparty/System/` (`.u`, `.ucl`, `.u.uz2`); `server-bench.sh` and `run.sh` copy it from there.

After you edit `lineup.json` or the suite file, commit and run `import-scenarios.py`, so ut-admin knows the change.

The page's **Netcodes** tab lists the lineup with author, measured version, suite coverage and whether the netcode is in the results yet. Its form lets anyone report a newer version; the reports land in ut-admin → **Netcode benchmark → Netcodes** (`public-web/report` of ut2004-server, synced by `reports-sync.py` in `publish.sh`). Mark one done there after the lineup is updated.

Queueing: ut-admin → **Netcode benchmark → Standard suite**. Tick the netcodes, then choose what to measure: missing runs, the whole suite, lag only, or weapons only. Each netcode becomes one scenario set (`std1-<slug>[-<what>]`), with its rows split round robin over the 4 benches, plus one job. Lag and weapons of one netcode can wait in the queue side by side; "missing" leaves out a part that is already queued. The runner waits while a bench run started by hand (`matrix.sh`, `run.sh`) is going.

Without ut-admin:

```bash
python3 tools/netbench/suite.py status                                   # coverage per netcode
python3 tools/netbench/suite.py files utc51 --only missing --out /tmp    # std1-utc51-1.txt … -4.txt
for k in 1 2 3 4; do BENCH_INSTANCE=$k bash tools/netbench/matrix.sh 240 /tmp/std1-utc51-$k.txt & sleep 15; done
tools/netbench/publish.sh                                                # page, when anything changed
```

### Studies

Every `suite-<name>.txt` other than `std1` is a **study**: extra runs outside the standard suite (the 138 core and weapon rows at 120 Hz,
UTComp v20 under the settings of the reviewed v20 servers). They never feed the ranking. The page's Netcodes tab shows
each one as an amber bar under **Studies** per netcode, a "studies in progress" line in the status column, and a
**Studies** card with what is still missing. `netbench.json` carries them as `studies` (`open_measurements` in exports
of 2026-12-13). ut-admin lists them next to `std1` (Standard suite) and can queue their missing runs.

Client trust with the Shock Rifle and the classic Sniper Rifle (`lie-*-shock-s*`, `lie-*-sniper-s*`, 10 rows) was a
study and is now part of `std1` (Trust: 4 Lightning Gun rows + 10). The page shows it in the Client trust tab's Other
weapons table and `netbench.json` as `client_trust.other_weapons`; the trust score stays Lightning Gun only.

Header lines: `# short:` (bar label), `# title:`, `# why:` (one sentence: what the published numbers leave out), and
optionally `# netcodes:` (space-separated keys; default every lineup netcode). A key can be a lineup.json `variants`
entry: a lineup netcode's package under other server settings (`netcodes/<key>.ini`, e.g. `UTCompv20__fleet`), counted
towards its `base` netcode on the page and never published as a netcode of its own.

```bash
python3 tools/netbench/suite.py studies                                  # coverage of every study
python3 -I tools/netbench/reruns.py ~/netbench-staged
```

### Publishing safety

The /netcode/ data lives only in the page `publish.sh` last deployed (`~/.local/state/ut-netbench/netbench-showcase.html`
on the runner), not in git: the git copy of `docs/netbench-showcase.html` carries page code and old data. Guards:

- `publish.sh` stops (nothing deployed) when the page code has no slot for a data block of the published page.
- ut2004-server `public-web/deploy/deploy.sh` builds /netcode/ from the published page by default and runs
  `netcode-guard.py`: a deploy whose /netcode/ has less data than the live one (lag runs, weapon tests, client-trust
  tests, network per netcode still in the lineup) is refused, whoever runs it. `ALLOW_NETCODE_SHRINK=1` for a deliberate
  reset.
- `deploy.sh` writes `/netcode/admin/deploy.json` (sha256 of the page it was built from); when the live page was not
  built from the last published page, the next `publish.sh` run (at most 30 min) redeploys it.
- History: the last 60 published pages in `~/.local/state/ut-netbench/history/*.html.gz` (runner) and the last 10
  replaced sites in `/srv/therealunreal/site-history/` (web server).

Restore a published page: `gunzip -c history/netbench-showcase.<stamp>.html.gz > netbench-showcase.html` in the state
dir, then `publish.sh --force`. `publish.sh` still adds the runs in `~/netbench-results` on top of it, and when the
restored page has less data than live, `netcode-guard.py` refuses it: `ALLOW_NETCODE_SHRINK=1 publish.sh --force`.

Restore the whole site at once: on the web server,
`cd /srv/therealunreal && mv site site.bad && cp -a site-history/<stamp> site`. Its `deploy.json` names an older page,
so the next `publish.sh` run (at most 30 min) redeploys the current published page over /netcode/: first stop
`ut-netbench-publish.timer` on the runner, or put the matching page from `history/` back as the published page.

### Live run notice

While a batch runs, `/netcode/` shows an amber "Benchmark running" badge and, once per batch for each visitor, a dialog
with the progress and the estimated finish: the numbers still move until the batch is done. Source:
`tools/netbench/live-status.py` (timer `ut-netbench-live.timer`, every minute) reads the running sets' status feeds
(`~/netbench-results/sets/*/status.json`) and writes `/srv/therealunreal/live/netbench.json` on the web server, served
as `https://therealunreal.net/live/netbench.json` (`{running, updated, started, eta, runs_done, runs_total, benches}`;
counts and times only, no labels or netcodes). ETA = the bench instance that finishes last, from its mean wall-clock
time per run so far; it covers the running batch, not jobs still queued in ut-admin. A feed older than 15 minutes counts
as unknown on the page.

```bash
cp tools/netbench/ut-netbench-live.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now ut-netbench-live.timer
python3 tools/netbench/live-status.py --dry        # what it would publish
```

## Limitations and phase 2

Limitations:

- The bot target doesn't crouch. Headshot claims for crouching targets aren't tested.
- Spider mines, the Redeemer and AVRiL lock-on are approximate. The Redeemer fires too rarely for narrow intervals in a short run.
- Shot pairing is greedy. Very rapid fire with heavy jitter can mis-pair, which shows as a `w.warnings` entry about pairing.
- Projectile views of third parties aren't measured: the shooter logs its own copies, the target only the knockback it receives.
- `kb.*` needs `MutUTComp`-style client knockback to show `kb.self_ms ≪ ping`. On stock it equals about one round trip.

Phase 2 candidates:

- `self` for ar-alt, shock-alt, bio and gl.
- An observer client logging projectile copies (the "separate copies" claim).
- Map-feature tests: teleporters, jump pads, lifts.
- Telefrag tests.
- A crouching target mode.
- A pickup-state test after packet loss.
