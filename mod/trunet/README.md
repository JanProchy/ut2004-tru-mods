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

## Players on a lift

The engine sends the position of another player every tick, but only every 0.09 s of game time while the player stands
on a mover (`APawn::GetOptimizedRepList`). Stock UT2004 has this too: at running speed the others see the player jump
by about 40 uu, ten times a second. `TruLiftRider` (new in 1.9) sends additional updates in between, about as often as
on the floor. Server movement, speed, jumps, the player's own view and everything off a lift stay stock.

What does change is where a client has *other* players on a lift, and the client's hit claims follow what it shows, as
on the floor. A host can turn it off with
`TruHistory.bLiftRiders` on the server (on by default); neither of our hosts has an ini setting for it in 1.9.

Measured in NetBench on 22 December 2026 (set `review-ride2-v19`, 80 runs, 1.8 against the 1.9 code built as
`TRUnet_t62`): position jumps on the lift x0.30 [0.21, 0.42], jump pads unchanged. Lost body hits -1.2 pp and lost
headshots -0.2 pp are within noise. With 16 players a rider costs as much bandwidth as a player on the floor. Not
tested: rotating movers.

## Origin

Started on 21 December 2026 from our WSUTComp V34 fork (zenakuten, commit
`90597b296288b10123a63e451c4790cbcf5ab500`, GPL-3.0) with TRUnet v15: the 78 enhanced netcode classes and the
74 weapon base and team colour classes they inherit from, 152 in all (`tools/from-fork.classes`). Class names and
inheritance are upstream's, so an upstream change can be compared file by file. `tools/from-fork.py` is the
one-off conversion, kept as a record: it routes what the classes used from UTComp through the three classes above
and applies the changes of the TUS port (Shock Core preview handoff, optional ground head-height limit,
projectile contact count, shot callbacks, test diagnostics). Changes of upstream's enhanced netcode are merged by
hand from here on. Later the same day the award sounds and team colour textures went back to the fork
(`0011-trunet-core-host-assets.patch`): awards are reported by name, materials come through `TruSettings`.
