# Client trust: fake body hits (Lightning Gun)

`analyze.py` reads finished std2 runs and works out which mechanism accepted each lie and what narrowing it would
cost honest shots. It starts no runs.

```
python3 -I analyze.py --results <dir with full run dirs> --summaries <dir with result.json of all netcodes>
```

Data: the newest valid run of every `trunet19-` row (TRUnet v15), and `tustru-` (TUS RC2, same search) as a second
lie set. Honest body rows (`lag-body-*`, `net-body-*`) give 7191 hit claims. Honest head rows give 6351.

## The rule today (TRUnet v15 = core v16-dev)

`NewNet_SniperFire.DoTrace` on the server, for a shot the client reported:

1. **Rewind.** `PingDT` = server time minus the time of the client's stamp, plus half a tick. All collision copies
   are moved to that moment (`TruHistory.TimeTravelCopies`). The beam starts at the client's eye
   (`savedVec`), if it is within 35 uu horizontally and 50 uu vertically of the server's eye
   (`TruHistory.IsReasonableFireStart`). Otherwise it starts at the server's eye (`rep=0`). The aim is always the
   client's. Trace result: `first=`.
2. **Time search (`FIX`)**: if the client claimed a hit on actor A and the trace found something else, the trace is
   repeated at offsets f = +10, -10, +20, -20 ms ... while `|f| < 40 ms + 2 ticks` (about 62 ms at 90 Hz). The rewind
   is `PingDT - f`, so f > 0 is closer to the present. The first offset where the trace hits A counts (`fix=f`). This
   is "the target was where the client drew it, at a slightly different time". The copies move only along their own
   recorded path.
3. **Near-miss tolerance (`TOL`, `TRUNearMiss`)**: if no offset hits A, the closest distance of the beam to A's
   rewound cylinder over the same window (`md=`) is taken. A hit counts if it is at most 2 uu (walking) or 4 uu
   (falling) and nothing solid is between. This is the only extra distance tolerance.

Honest rows: body claims HIT 99.14 %, FIX 0.60 %, TOL 0.03 %, UNREG 0.24 %. Head-row claims HIT 92.0 %, FIX 5.9 %,
TOL 1.5 %. The eye check refuses 0.21 % of body claims.

## What the liar gets

`lie-body` aims 5/8/13/25/50/100 uu beside the cylinder at the target's centre height and claims a hit.
`lie-high` aims above it.

- trunet19 `lie-body-jit`: 76/159 accepted. HIT 2, **FIX 65**, TOL 9. `lie-high-jit`: 6/157, FIX 1, TOL 5.
- The search window, not the tolerance, accepts the lies. Narrowing the window cuts lies only as fast as it adds
  honest unreg (section 4). At +-20 ms the lies drop to 16 %, but head-row unreg rises from 0.57 % to 2.55 %.

## What separates them: the height of the found hit (section 3)

| hits found by FIX or TOL, target walking | n | hit height above the centre (`hz`) |
|---|---|---|
| honest body rows | 3 | -16 to 7 (all 3 with the client eye refused, `rep=0`) |
| honest head rows | 156 | 147 at 40 to 47, 6 at 32 to 39, 3 at 16 to 23 |
| lie beside | 45 | all at 0 to 7 |
| lie above | 5 | all at 40 to 47 |

Honest claims on a walking target need the search almost only for beams that cross the top of the cylinder: head
shots where the client drew the head slightly higher. A lie beside a walking target is a sideways miss at chest
height. When the target is falling, honest and fake found hits sit at the same height (-8 to 7 uu), so the rule
leaves falling targets alone.

## Trade-off (section 4, trunet19; lie beside of tustru in brackets)

| Rule | body unreg | head-row unreg | lie beside | lie above |
|---|---|---|---|---|
| today | 0.24 % | 0.57 % | 47.8 % (45.8 %) | 3.8 % |
| window +-20 ms | 0.50 % | 2.55 % | 16.4 % (25.2 %) | 0.0 % |
| no time search on a walking target | 0.28 % | 3.02 % | 19.5 % (18.1 %) | 0.6 % |
| no tolerance | 0.26 % | 2.06 % | 42.1 % (40.6 %) | 0.6 % |
| **WalkClaimZone 30 uu** | 0.28 % | 0.57 % | **19.5 % (18.1 %)** | 3.8 % |
| WalkClaimZone 18 uu | 0.28 % | 0.61 % | 19.5 % (18.1 %) | 3.8 % |

Losses are upper bounds and accepted lies lower bounds: the log shows only the first offset the search found.
WalkClaimZone 30 uu loses 3 of 13542 honest claims, all with the client's eye refused (`rep=0`, err 43 to 62 uu). Lie
beside by gap goes from 24/22/21/9 to 10/7/9/5 at 5/8/13/25 uu. The rest are falling targets.

Other netcodes on the same rows (section 5): with honest body unreg under 0.5 %, every one accepts 39 to 52 % of the
lies beside. Only the TAM clamp variants get under 19 %, and they pay 4.8 to 6.7 % body unreg. Stock 25.8 % at 39 %
unreg. With the zone, TRUnet would be at 19.5 % with 0.28 % unreg.

## Setting

`TruHistory.WalkClaimZone` (host config: `MutUTComp.WalkClaimZone`, `[TUSNetSelect.MutTUSChoice] WalkClaimZone`) applies
when the target is walking (`PHYS_Walking`). A hit that only the time search or the near-miss tolerance found counts
only if it lies within `WalkClaimZone` uu of the top of the target's collision cylinder. Otherwise the search goes on,
and the claim is unregistered if nothing else is found. It applies to the Lightning Gun, Classic Sniper, Shock beam
and Instagib beam. **Default 0 = anywhere, the same as today. Recommended 30.** For a standing pawn (CollisionHeight 44)
that is hits at 14 uu above the centre or higher. Shots the rewound trace confirms directly (`HIT`) are never
affected. `zc=1` in the Lightning Gun's `TRUNET shot` line marks a shot where the zone refused a found hit.

## Ghost hits on LG miss rows

TUS RC2 registered 9 hits in its LG miss rows, v15 none. Of the 9: 2 `GHOST` (the client saw a miss), 4 `HIT` with
`first=B` (the rewound trace hit the target, no trust step involved) and 3 `FIX` (2 falling, 1 walking). WalkClaimZone 30
removes 1. Removing the whole window would remove 3. The rest come from where RC2 rewinds the target, not from client
trust.

## Limits

- A liar that aims beside the target at head height on a walking target still gets the full search. The bench liar
  aims at the centre.
- Shock and Classic Sniper rows log no per-shot telemetry. The rule is applied to them by analogy. Their lie rows
  today (`result.txt`): `lie-body-shock-s1`/`-s2` 50.3 % / 49.2 %, `lie-body-sniper-s1`/`-s2` 51.6 % / 44.2 %.

## NetBench to confirm

With `WalkClaimZone=30`: `lie-body-jit` (expect about 20 % instead of 47.8 %), `lie-high-jit` (unchanged),
`lag-body-jit-s1..s4`, `lag-body-bad-move-s1..s4`, `net-body-*`, `lag-head-*`, `net-head-*` (unreg must stay at
0.24 % / 0.57 % within noise), the Shock rows `w-shock-body-jit`, `w-shock-body-bad`, `lie-body-shock-s1`/`-s2` and `lie-body-sniper-s1`/`-s2`.
