# TRUnet core

The one source of TRUnet. `build.sh` compiles `Classes/` into a package that depends on stock UT2004 only
(`TRUnet.u`, test builds `TRUnet_tN`, releases `TRUnet_vN`). Game types use it through a thin adapter:

| Adapter | Host |
|---|---|
| `../tus-hexednet` (`TUSNetSelect`) | TUS TAM (`TAMv45_Alpha`), per-player choice in the F7 menu |
| `../patches/wsutcomp/0010-trunet-core.patch`, `0011-trunet-core-host-assets.patch` (`MutUTComp`) | our fork `TRUUTComp` and, through it, `TRUTAM` and `TRUiTAM` |

Fix netcode here and nowhere else. An adapter holds only what its host needs: which weapons a player gets,
the player and pawn subclasses for the knockback correction, statistics and menus.

## Build

```bash
export UT2004_HOME=/path/to/UT2004
./build.sh              # dist/TRUnet.u
./build.sh TRUnet_v18   # a release
```

Every build gives the package a new identity. Build a release once and put that same file into every bundle.

The build strips the script source from the package (`ucc editor.stripsource`): clients need the bytecode only,
and the source was most of the file. The source archive next to the package has it.

## Test

```bash
export UT2004_HOME=/path/to/UT2004
unshare -Urn bash -c 'ip link set lo up; test/host.sh <System dir with the packages> <game URL> <core> <host package>...'
```

`test/host.sh` starts the host game type with two headless clients and checks the weapons, the shot verdicts,
the host's statistics and the console command. `SERVER_PACKAGES=0` leaves the packages out of `ServerPackages`,
to prove that the host puts itself and the core in the package map.

`test/lg-arcs.sh <dir with TRUnet.u>` needs no client: it forces Lightning Gun near misses and checks what the side arcs do
(see [below](#side-arcs-of-the-lightning-gun)).

Players type `trunet` in the console for the version and their own hit registration.

Versions: release N is the package `TRUnet_vN` and is shown to players as 1.N (`TruHistory.Version`), from
`TRUnet_v18` = 1.8 on. Every release of a host (our fork, the TUS bundle) carries the version of its core.

## What a host can set

A host sets the cost of a Shock Combo with `UTComp_ShockProjectile.SetComboCost(N)` on the server at map start
(stock shock cores included; 0 = stock 3). Class defaults outlive a map change: a host that sets it sets it every map.

The core runs alone with stock looks and no statistics. A host changes that through four classes:

| Class | Where | What |
|---|---|---|
| `TruHistory` | server and clients | rewind settings, client trust (`GroundHeadDrop`, `WalkClaimZone`, both off by default: `tools/netbench/studies/trust-*`), players on lifts (`bLiftRiders`); callbacks for shot statistics (`OnShotStat`, `OnWeaponFired`, `OnShockCombo`), awards (`OnAward`, by name: `AirRocket`, `Torpedo`, `AirSnot`, `Shredded`, `EagleEye`, `Bullseye`, `Impressive`, `MostImpressive`; the host plays the sound), third person aim and the muzzle tip |
| `TruServerInfo` | replicated | `bAllowColorWeapons`, ping interval, Link Gun heal bonus |
| `TruSettings` | each client | `bEnableEnhancedNetCode`, team colours of projectiles and beams, and the white materials they tint (`ShockBeamSkin` ... `FlakShellSkin`) |
| `TruLook` | server and clients | looks of the weapons: a subclass set in `TruHistory.Look` on the server, replicated with the history. `Swap` picks the class of a purely visual actor (third person attachment of the Shock Rifle, Lightning Gun and Bio Rifle; the shock combo explosion), `Dress` skins an actor that carries netcode (those weapons in first person, shock cores, bio globs, lightning bolts, the client-side predicted ones included), `Tint` colours the shock beam and its coil. The default changes nothing |

`TruLook` is visual only: a host's look must not change what a shot hits or how a projectile moves. The client-side
copies the core spawns for the shooter (fake cores and globs, own beams and bolts) are dressed like the replicated
ones, so the shooter sees what everybody else sees.

The core carries no UTComp assets. Team colours need the white materials from the host (our fork takes them
from UTComp's `TeamColorTex.utx`); without them an effect keeps its stock look. The only texture of its own is
UTComp's rocket flare (`Textures/RocketFlare.dds`), which every host's rockets show.

## Age of the map

The rewind clock (`TruHistory.ClientTimeStamp`) is a float. Up to 1.10 it ran for as long as the map did: at 120 ticks a
second its rate was off by up to 15 % from 32768 s, it ran 70 % fast from 131072 s (33 hours at game speed 1.1) and it
stood still from 262144 s (66 hours), where no shot is rewound any more. A map stays that long on an empty server. The
clock now goes back by 1024 s whenever it reaches 2048 s, together with every time taken from it (`RebaseClock`, `Since`);
the step is exact, so no difference between two times changes.

The engine's own clock, `Level.TimeSeconds`, cannot be put back. From 131072 s it holds one value over several ticks (31 ms
steps from 262144 s), and a shot that starts now is due only when it moves. The client's stop follows the start at once
and ended such a shot first: the shooter saw the beam, the server never fired. `TruHistory.ShotDue` makes such a
shot due one step earlier. On a clock that moves every tick it changes nothing.

## Players on a lift

The engine sends the position of another player every tick, but only every 0.09 s of game time while the player stands
on a mover (`APawn::GetOptimizedRepList`). Stock UT2004 has this too: at running speed the others see the player jump
by about 40 uu, ten times a second. `TruLiftRider` (new in 1.9) sends additional updates in between, about as often as
on the floor. Server movement, speed, jumps, the player's own view and everything off a lift stay stock.

What does change is where a client has *other* players on a lift, and the client's hit claims follow what it shows, as
on the floor. A host can turn it off with
`TruHistory.bLiftRiders` on the server (on by default); since 1.10 both hosts have `bLiftRiders` in their ini (`[TRUUTComp_vN.MutUTComp]`, `TUSHexedNET.ini`).

Measured in NetBench on 22 December 2026 (set `review-ride2-v19`, 80 runs, 1.8 against the 1.9 code built as
`TRUnet_t62`): position jumps on the lift x0.30 [0.21, 0.42], jump pads unchanged. Lost body hits -1.2 pp and lost
headshots -0.2 pp are within noise. With 16 players a rider costs as much bandwidth as a player on the floor. Not
tested: rotating movers.

UTComp V35 does not replace it. Its movement fix is about a player's own movement at high FPS (client to server); this is
about what the others receive. Checked on 22 December 2026 on a workstation (`move-lift`, 60 s, 25 ms each way), position
jumps on the lift: V34 without `TruLiftRider` 353, V35 without 420, V34 with it 29, 31 and 26, V35 with it 71, 22 and 31
(the 71 has one lift blocked by the jumping player).

NetBench confirms it (set `review-ride2-v20lift`, 28 runs on 22 December 2026, 1.10 test build with `bLiftRiders` off
against on): position jumps on the lift x0.27 [0.20, 0.36], better in each of the 6 pairs. Lost body hits -0.3 pp
[-3.4, +2.8] and lost headshots -0.3 pp [-3.5, +2.9]: no difference seen.

## Side arcs of the Lightning Gun

A bolt sends out three side arcs from where it ends, in random directions, each 35 damage to the player it hits. The player
the bolt itself hit is left out. In stock UT2004 nothing stops all three from hitting one player: a bolt that ends beside
someone's feet can do 105, more than a direct hit (70). Up to 1.11 TRUnet had the same rule, and could also
turn a hit into such a near miss itself: when the shooter saw a miss and the server a hit, the time search goes to the nearest
moment where the bolt passes the player, often by less than 4 uu.

Since 1.12, with enhanced netcode:

- the arcs of one shot damage each player at most once (35),
- a player whose hit the time search took back gets no arc damage from that shot, since the shooter saw a miss.

Arcs still hit other players. With enhanced netcode off (and for bots) the stock rule stays.

`test/lg-arcs.sh` forces such shots on a server without clients, 4000 per case at 90 Hz (29 December 2026). Shots by damage to the
player aimed at:

| Case | 1.11: 0 / 35 / 70 / 105 | 1.12: 0 / 35 / 70 / 105 |
|---|---|---|
| server hit taken back by the time search | 2803 / 1055 / 136 / 6 | 4000 / 0 / 0 / 0 |
| both see a miss, 0.2 to 4 uu beside the body | 1891 / 1549 / 511 / 49 | 1841 / 2159 / 0 / 0 |
| shooter saw a hit, server refuses it | 2025 / 1549 / 395 / 31 | 2026 / 1974 / 0 / 0 |
| direct hit | 0 / 0 / 4000 / 0 | 0 / 0 / 4000 / 0 |
| enhanced netcode off (stock rule) | 1895 / 1562 / 487 / 56 | 1854 / 1606 / 492 / 48 |

## From UTComp V35

1.10 takes over the enhanced netcode of WSUTComp V35 (tag `V35`, 28bfc0b). Fixes are on. Whatever changes what a player
sees or how far the server trusts a client is off until it has been measured and approved.

| V35 | Setting (both hosts) | Default | What |
|---|---|---|---|
| EXACT-STAMP | `bExactStamp` | on | Lightning Gun, Classic Sniper, Shock and Super Shock beam go back to exactly what the shooter saw; 1.9 was half a server tick off on average |
| QUEUED-SHOT | none | on | A Shock beam or Flak shot held through the other mode's refire is sent when it fires, with the aim it fires along |
| lag-compensated traces | none | on | Rewound players on foot are tested directly instead of being moved into place for each shot; vehicles are moved only when the shot passes near them. Same hits, less server time |
| PUSH-GRACE | `bPushedFireStartGrace` | off | A shot fired while a hit pushes the shooter may start where the client was (up to 160 uu further than now), for at most the ping the server has for that player |
| LINK-AIM | `bClientLinkBeamHits` | off | The Link beam hits along the client's own aim and position |
| local Link beam | `bLocalLinkBeam` | off | The own Link beam is drawn from the press to the release, not a round trip late |
| COMBO-HIDE | `bHideComboedCore` | off | The own Shock core disappears when the beam hits it, not a round trip later |
| COMBO-BLAST | UTComp's F5 menu | off | The own Shock Combo is shown at once |
| Hit Mismatch Sound | UTComp's F5 menu | off | A sound when the server disagrees with the client about a hit |

The last two belong to the player (`TruSettings`); TUS has no menu for them. Not taken over: V35 skips the server's
aim pass of the Link beam when no bots play, which needs UTComp's player class.

The four `off` settings of the host were measured together (set `review-std2-v20on`, 16 runs on 22 December 2026, all off
against all on): no gain and no loss shown. Shock hits and Link hits only the server saw are equivalent; position jumps in
a duel, combo registration and lost Link hits stay open (Link: -0.6 pp [-11.4, +10.3]). What they change in the picture,
and Instant Combo Blast, NetBench does not judge.

The Assault Rifle grenade is now moved forward with its real launch speed (hold time and the shooter's run) instead of
the class default.

Also in 1.10, not from V35:

- Assault Rifle grenades, flak shells and bio goo that are moved ahead for lag keep the speed of a stock launch (up to
  5 % off before, when shot steeply up or down), and Link plasma keeps speeding up meanwhile (240 uu/s too slow before).
  `test/host.sh` compares them with the stock weapons.
- The local copy of Link and bio shots starts at 50 ms of ping and stays until it falls below 40. A ping around 50
  switched it on and off between shots.
- V35's movement (host side, `mod/patches/wsutcomp/0014`): moves are not joined during a dodge. NetBench
  (`review-std2-v20rep`, 80 runs) had shown more position jumps of the opponent than 1.9 when the ping varies.
  With the fix there is none left: `review-std2-v20rc` (124 runs, 1.9 against the candidate) gives x0.950 [0.899, 1.005]
  jumps in a duel and x1.003 [0.883, 1.139] at a wall, and body hits, headshots and ghost hits equivalent to 1.9.
  `NetMoveDelta` stays at the stock 0.011. Sending moves more often (0.007, about 15 % more packets than 1.9) brings
  nothing: with the fix, 0.011 against 0.007 gives x1.011 [0.965, 1.058] jumps in a duel and x0.936 [0.850, 1.031] at a
  wall (`review-std2-v20rate`, 36 runs).
- Two weapon rows were repeated (`review-std2-v20w`, 34 valid runs of 40; all sets of 22 and 23 December pooled):
  lost Link hits 20.3 % in 1.9 and 21.0 % in the 1.10 builds, and the same with and without the local copy (20.6 and
  21.1 %). Assault Rifle grenades: hits the shooter saw as a miss, 4.9 % in 1.9 and 8.0 % in 1.10; hits in total 65.3 and
  64.7 %. Server and client launch every grenade with the same speed and direction. The likely cause is the bench: it
  learns the arc from the launch speed it sees, which is now the stock one, and aims about 0.4 degrees higher.
- In TUS TAM (release files, 75 Hz, game speed 1.04, 1.10 against 1.8; `review-std2-v20tus2`, 76 runs): position jumps in
  a duel x1.011 [0.934, 1.094], equivalent; at a wall x0.933 [0.827, 1.053]. Lost hits in the headshot rows +0.04 pp
  [-0.76, +0.83], equivalent. Lost headshots 90 of 3310 in 1.8 and 112 of 3309 in 1.10, +0.67 pp [-0.43, +1.76]: no
  difference shown, equivalence not shown either. `review-std2-v20tus` (48 runs) shows no difference in the other
  weapons; its one flagged row, a single pair at the wall, did not repeat.
- Server load, 12 local clients that all run, dodge and shoot (90 ticks, 25 ms each way, `NetMoveDelta` 0.007,
  23 December 2026): 1.9 uses 16.3 and 16.5 % of a core, 1.10 uses 15.3 and 16.8 %. No difference.

## Origin

Started on 21 December 2026 from our WSUTComp V34 fork (zenakuten, commit
`90597b296288b10123a63e451c4790cbcf5ab500`, GPL-3.0) with TRUnet v15: the 78 enhanced netcode classes and the
74 weapon base and team colour classes they inherit from, 152 in all (`tools/from-fork.classes`). Class names and
inheritance are upstream's, so an upstream change can be compared file by file. `tools/from-fork.py` is the
one-off conversion, kept as a record: it routes what the classes used from UTComp through the three classes above
and applies the changes of the TUS port (Shock Core preview handoff, optional ground head-height limit,
projectile contact count, shot callbacks, test diagnostics). Changes of upstream's enhanced netcode are merged by
hand from here on (V35: 22 December 2026). Later the same day the award sounds and team colour textures went back to the fork
(`0011-trunet-core-host-assets.patch`): awards are reported by name, materials come through `TruSettings`.
