# TRUnet core

The one source of TRUnet. `build.sh` compiles `Classes/` into a package that depends on stock UT2004 only
(`TRUnet.u`, test builds `TRUnet_tN`, releases `TRUnet_vN`). Game types use it through a thin adapter:

| Adapter | Host |
|---|---|
| `../tus-hexednet` (`TUSNetSelect`) | TUS TAM (`TAMv45_Alpha`), per-player choice in the F7 menu |

Fix netcode here and nowhere else. An adapter holds only what its host needs: which weapons a player gets,
the player and pawn subclasses for the knockback correction, statistics and menus.

## Build

```bash
export UT2004_HOME=/path/to/UT2004
./build.sh              # dist/TRUnet.u
./build.sh TRUnet_v16   # a release
```

Every build gives the package a new identity. Build a release once and put that same file into every bundle.

## Origin

Started on 21 December 2026 from WSUTComp V34 (zenakuten, commit `90597b296288b10123a63e451c4790cbcf5ab500`,
GPL-3.0) with TRUnet v15 (`../patches/wsutcomp/0002-trunet.patch`, `0009-keep-knockback-taken-in-own-move.patch`)
and the changes of the TUS port: Shock Core preview handoff, optional ground head-height limit, projectile
contact count, statistics callbacks and test diagnostics. Changes of upstream's enhanced netcode are merged by
hand from here on.
