# TUS against UTComp: does the host change how TRUnet registers hits?

Compares TRUnet v15 in UTComp (`trunet19-`, package `TRUUTComp_v19`) with the TUS port on TAM
(`tustru-`, `TAMv45_Alpha` + ReTAM `tustru`) over the 197 std2 rows both have. The study is read-only and stdlib only.

    python3 -I study.py --results ~/netbench-results --summaries ~/netbench-summaries [section ...]

Sections: `runs metrics telemetry client weapons push host minigun detect` (all if none given). `--summaries`
is needed by `host` and `minigun` (all netcodes of the period). `stats.py` holds the tests: Fisher exact, Wilson,
exact two-Poisson, Mann-Whitney, Wilcoxon signed-rank, exact permutation, Holm and Benjamini-Hochberg.

The numbers below come from the run of 2026-12-21: v15 runs from 2026-12-17..20, TUS runs from 2026-12-21, all on
`TRUNetBench_t36` (4 TUS rows on `t37`). Only 45 of the 197 rows ran on the same bench instance on both sides.

## Host effects with a cause in the code

1. **Rocket knockback on a moving target was lost on TUS (adapter bug, fixed).** `push`: v15 keeps 49/49 pushes
   that land during the target's own move, TUS loses 46/46 (Fisher p=3.2e-28). Pushes on the server tick are kept
   on both (81/0, 71/0). TAM's clients do not send `ServerMove`: with `UseNetUpdateRate` (default on)
   `RePlayer.PlayerMove` sends `UTComp_ServerMove`, which calls `MoveAutonomous` itself. The RC2 `ChoicePlayer`
   bracketed only `ServerMove` with `BeginOwnMove`/`EndOwnMove`, so v15's push restoration never ran. This is
   the whole `w-rocket-knock-*` `kb.other_srv_lost_pct` difference (0/130 against 46/117). It was in the RC2 port,
   not in TAM itself. Fix: `ChoicePlayer.UTComp_ServerMove` with the same bracketing; `test/menu.sh` with
   `PROBE_MOVEMENT=1` now fails without it (`F7MOVE client path`).
2. **Shield Gun auto-release rate (host setting, not a bug).** `ShieldFire.AutoFireTestFreq` is 0.15 in stock and
   TAM; UTComp sets 0.05 when its netcode is on. The server's timer then releases a charged shield as soon as its
   trace touches the target, so a hit is certain. Unpaired server shots (auto-release) per netcode: UTComp lineage
   9.9-19.5 %, TAM and stock 0.6-1.7 %. Unregistered shield shots: v15 1.18 %, TUS 3.76 % (w-shield-body-*,
   p=0.0045). On `w-shield-body-bad` with the target at full speed, no damage in v15 1/120 against TUS 18/162
   (p=4.3e-4). v15's `shot.lost_pct`/`phantom_pct` of 15-24 % on the shield rows is the same mechanism seen by the
   pairing: the server fires before the client releases. New setting `TruShieldAutoFireTestFreq` in
   `MutTUSChoice` (default 0 = keep TAM's 0.15; recommended 0.05 = UTComp).
3. **Duel snaps (host, not TRUnet).** The bench sees more correction snaps on every TAM netcode and on stock
   (46.4-50.0 per minute in lag-duel/wall) than on the UTComp lineage (42.3-43.2). Pooled v15 43.20 against TUS
   47.70 per minute, p=1.4e-9. Candidate cause: `UTComp_xPawn` sets `bAlwaysRelevant`, TAM's pawn does not
   (relevancy and update priority of the target). Not verified.
4. **Minigun, lag-compensated netcodes.** DM host (hexed, miahexed, ws, trunet19, utc18b, utc20) mean reg_ratio
   0.978 over 24 runs, TAM host (tushex, tustru, tamlegacy, tamsoftmax) 0.964 over 16 runs, Mann-Whitney p=0.0021.
   A small host shift of about 1.5 points. v15 against TUS alone is not significant (0.982 against 0.961, exact
   permutation p=0.171; with ws p=0.087). `NewNet_MiniGun` takes the rewind once per hold and each std2 Minigun
   run is a single 240 s hold, so one run is one draw of the rewind; that is why the per-run spread is large.
   Cause of the host shift not found.

## Differences that are not registration

- **Ping on the scoreboard**: TUS shows lower ping (LG rows median 40 against 44) and `pdt - ping` is about 6 ms
  higher. UTComp's `OnFootPingFix` changes the displayed ping only. The rewind itself matches: pdt minus the
  client's ack median v15 6.0 ms, TUS 4.8 ms. TRUnet uses `PRI.Ping` only for logs and the menu.
- **Tick**: 89.8 against 89.9 Hz median, equal. **rx kbps**: about +10 on every TAM netcode (TAM's own traffic).
- **Shock core `direct_pct`** (v15 10.0 %, TUS 0.6 %) and core end divergence come from the RC2 core-lead changes,
  which the current single core also has. Expected, not host.
- **NBRules damage events doubled on TUS**: TAM asks the game rules twice per hit; the study counts shots with
  damage, not events.
- **net-head-sym-d1 `shot.lost_pct` 43.3 % in v15**: client 157 and server 157 shots, so the pairing window, not
  lost shots.

## Small differences without a proven cause

- **LG ghost hits on the miss rows**: TUS 9/1596, v15 0/1607 (p=0.0019, BH only after correction). 7 of 9 have
  `bel=1`: TRUnet's client trace hit too and the server agreed (HIT/FIX), so the bench client's own trace and the
  weapon trace differ by a frame or a few units (gap 2-4 uu). 2 are `GHOST` with `bel=0` on slow targets.
- **Head rows**: bench head hit but the netcode client believed a miss, 12/6302 v15 against 52/6309 TUS
  (p=4.3e-7); `trust.head_tol` 13.9 % against 18.6 %. Server-side head loss is close (2.7 % against 3.4 %, p=0.072).
  Head bone height seen by the bench is the same (median 27.6 uu both). Hypothesis: frame ordering between the
  bench sample and the weapon trace on TAM's move path; RePawn also has its own eye height update. Not verified.
- The RC2 port (commit 0e34de1, `port.py`) differs from the core only in packaging (no team colours or stats,
  NewNet forced on, third-person aim from the pawn rotation). No difference in hit registration was found there.

## Rows that see a host difference

`detect` gives the runs per netcode needed for 80 % power at the rates measured here:

| rows | metric | runs needed |
|---|---|---|
| w-rocket-knock-* | kb.other_srv_lost_pct | 0.2 |
| w-shock-alt-body-* | proj.direct_pct | 0.2 |
| lag-head-bad-move-s* | trust.head_tol | 1.3 |
| w-shield-body-* | hit.unreg_pct | 1.7 |
| lag-miss-* (10) | ghost hits | 8.7 |
| net-* and in-* | tel.MISS | 15.8 |
| w-mini-alt-body-* | unreg | 37 |

Best host detectors: `w-rocket-knock-*` (move path), `w-shield-body-*` (shield rate), `lag-head-bad-move-s*`
and lag-duel/wall snaps (relevancy). Minigun rows need many runs; use them only with repeats.

Of 2724 per-row tests 114 are below p=0.05 where chance alone gives about 136, and 15 survive Holm. 13 of
them are explained above. The other two are projectile hand-off rates (`w-bio-body-jit` 60.1 % against 43.7 %,
`w-link-body-bad` 77.0 % against 84.5 %), in opposite directions; cause not looked into.
