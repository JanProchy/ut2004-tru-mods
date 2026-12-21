# Client trust: fake headshots (Lightning Gun, Classic Sniper)

`analyze.py` replays headshot rules on the logged shots of finished std2 runs. It starts no runs.

```
python3 -I analyze.py <dir with full run dirs> [--prefix trunet19-] [--csv curve.csv]
```

Data: the newest valid `trunet19-` run of every honest head row (`lag-head-*`, `net-head-*`: 40 runs, 6315
registered shots the client saw as headshots) and both `trunet19-lie-head-jit` runs (318 lies). The Classic Sniper
rows (`w-sniper-head-*`) log no `TRUNET shot` line and cannot be replayed.

## The rule today (TRUnet v15 = core v16-dev)

`NewNet_SniperFire.TRUIsHeadShot`, for the first arc when the trace (after the body time search) hit pawn P:

1. **Stock check.** `P.IsHeadShot(hit, ray, 1.0)`: the beam passes within one head radius (`HeadRadius*HeadScale`,
   9 uu) of the head bone in the server's current pose, with the hit moved from the rewound copy onto the pawn. A yes
   is a headshot, unless the client's own fresh report called this shot a body hit on P (`hgate=1`).
2. **Distance tolerance**, only if the client claimed a headshot (`belh=1`): `hd` = distance from the head centre to
   the beam. Headshot if `hd < 1.45 R` (13 uu) for a victim that is not falling, `hd < 1.90 R` (17 uu) for a
   falling one (`hfix=0`).
3. **Head time search**: offsets of 10, -10, 20, -20 ms ... while `|F| < 40 ms + 2 ticks`. The head is moved by the
   collision copy's displacement at that rewind time. The bone pose is not rewound. The first offset with a
   distance under the same limit is a headshot (`hfix=F`).

`NewNet_ClassicSniperFire.TRUIsHeadShot` applies steps 1 to 3 without the `hgate` veto and without telemetry.

How the 6315 honest headshot claims pass today (section 1): stock 79.3 %, tolerance 14.8 %, head time search 4.1 %,
body only 1.8 %. A victim on the ground needs the tolerance for 7.1 %, a falling one for 41.2 %.

## What the liar does

`lie-head` aims at the body a gap of 12/18/24/32/42 uu straight below the head that its own client draws, and claims a
headshot. Today 31/64 lies at 12 uu are accepted, 5/64 at 18 uu and 2/64 at 24 uu (both runs). The newest run,
which the page shows, has 20/159 (12.6 %).

## Trade-off (sections 4 to 9)

A plain distance limit cannot separate honest from fake claims. Every 1 uu below today's 13 uu costs a few hundred
honest headshots. At 12 uu it loses 97 (1.6 %) and still accepts 24/64 lies at the 12 uu gap. A falling victim's
limit protects little (most accepted lies are on the ground).

The lie is vertical: the beam passes **below** the head. The stock headshots on walking victims hit 26 to 44 uu above
the pawn centre, so the server's head centre sits at about 35 uu. Accepted lies at 12 uu hit 22 to 25 uu, which is 10
to 13 uu below the head centre. Most honest tolerance headshots on the ground pass higher, at 31 to 45 uu.

| Rule (walking victim) | Honest headshots lost | Fake headshots accepted, 12 uu | All gaps |
|---|---|---|---|
| today | 0 | 31/64 | 38/318 (11.9 %) |
| beam less than 9 uu (1.0 R) below the head centre | 46 (0.7 %) | 13/64 | 20/318 (6.3 %) |
| beam less than 11 uu below | 23 (0.4 %) | 17/64 | 24/318 (7.5 %) |
| `bLimitGroundHeadHeight` (9 uu above and below) | 112 (1.8 %) | 13/64 | 20/318 (6.3 %) |
| plain ground limit 12 uu | 97 (1.6 %) | 24/64 | 31/318 (9.7 %) |
| tolerance only above 100 uu/s | 57 (0.9 %) | 25/64 | 32/318 (10.1 %) |
| no head time search | 261 (4.2 %) | 29/64 | 32/318 (10.1 %) |

Lost headshots still count as body hits. They lose the double damage and are not unregistered. The 4 accepted lies at
12 uu that remain on the ground are stock headshots (step 1). In the server's pose the liar's beam was inside the
head sphere, and no tolerance setting changes that. The remaining 9 at 12 uu are falling victims. The height of a
falling victim's head is not fixed (stock hits at 33 to 47 uu), so this data cannot test a limit for them.

The newest lie run alone: 20/159 (12.6 %) today, 8/159 (5.0 %) with the limit (section 10b).

## Setting

`TruHistory.GroundHeadDrop` (host config: `MutUTComp.GroundHeadDrop`, `[TUSNetSelect.MutTUSChoice] GroundHeadDrop`)
applies to a walking victim (`PHYS_Walking`). In steps 2 and 3, the beam may pass at most `GroundHeadDrop` head radii
below the head centre of the server's skeleton. **Default 0 = no limit, the same as today. Recommended 1.0** (the
bottom of the head sphere). It changes nothing above or beside the head, for falling victims, or for stock headshots.

New telemetry: `hdz=` in the `TRUNET shot` line gives the head centre minus the beam height at the step 2 check, in uu
(> 0 = beam below the head). A run with it measures the limit on the skeleton itself. This study measures it from the
hit height of `NBDMG hz=` and a fixed head centre of 35 uu, which is an approximation.

## Limits

- A liar that claims a headshot for a beam **beside** the head at head height is not affected. The bench liar aims
  only below the head.
- The 46 honest headshots lost at 22 to 26 uu are claims where the client drew the head about 10 uu lower than the
  server. The logs do not show why.
- The Classic Sniper gets the same limit by analogy. It has no shot telemetry. Its own lie rows accept 16.3 % and
  16.2 % (`lie-head-sniper-s1`/`-s2`, `result.txt`), but they are not part of the trust score.

## NetBench to confirm

With `GroundHeadDrop=1.0`: `lie-head-jit` (expect about 5 to 8 % instead of 12.6 %) and the honest head rows
`lag-head-jit-s1..s4`, `lag-head-bad-move-s1..s4`, `net-head-*` (lost headshots, `hdz=`). `w-sniper-head-jit` and
`w-sniper-head-bad` and `lie-head-sniper-s1`/`-s2` for the Classic Sniper.
