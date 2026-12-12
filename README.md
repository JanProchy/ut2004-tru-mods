# ut2004-tru-mods

UT2004 server packages, the **TRUnet** netcode and the **NetBench** automated benchmark from **[The Real Unreal](https://therealunreal.net/)** (TAM / AM / iTAM, Duel and TDM servers, EU).

**Live benchmark results:** [therealunreal.net/netcode/](https://therealunreal.net/netcode/)

Everything targets UT2004 3369/3374 (OldUnreal) dedicated servers. Package names carry a version suffix (`TRUTAM_v14`, `TRUUTComp_v14`, test builds `…_tN`), so a new build never collides with what clients already have cached.

## What is here

| Path | What |
|---|---|
| [`mod/`](mod/README.md) | WS3SPN / WSUTComp fork as a patch series on upstream tags (`V34`): **TRUTAM** (TAM/AM/Freon) and **TRUUTComp** (UTComp with **TRUnet**), plus build and deploy scripts |
| [`mod/patches/wsutcomp/`](mod/patches/wsutcomp/) | TRUnet patches on WSUTComp V34: per-shot `TRUNET` telemetry, adaptive headshot & tight body tolerance, rewound projectile `ProcessTouch`, UTComp settings import |
| [`mod/patches/ws3spn/`](mod/patches/ws3spn/) | TAM fixes and features: admin menu save, skin and rank titles, camper kick fix, bots, force-res, Elo changes, Speed/Berserk combo fix |
| [`mod/itam/`](mod/itam/README.md) | **TRUiTAM**: instagib Team ArenaMaster with several lives per round |
| [`mod/welcome/`](mod/welcome/README.md) | **TRUWelcome**: short join overlay with emblem, player/game/map line and jingle |
| [`mod/browser/`](mod/browser/README.md) | **TRUBrowser**: server-only package that lists TAM servers in the Deathmatch tab of the server browser |
| [`mod/compimport/`](mod/compimport/README.md) | **TRUCompImport**: first-run import of brightskins, forced models and coloured names from other UTComp installs |
| [`mod/duel/`](mod/duel/README.md) | Duel (1v1) map-vote entry for a shared TAM server |
| [`tools/netbench/`](tools/netbench/README.md) | **NetBench**: automated 13-netcode benchmark — **Hitreg & Move** (LG hitreg + movement smoothness), **Weapons** (all 22 fire modes), and **Client trust** (lying-client exploit stress test), using headless Linux clients and `tc netem` |
| [`tools/client-shots/`](tools/client-shots/README.md) | Headless UT2004 client in Docker for screenshots and automated online tests |
| `tools/ueexports.py` | Lists UE2 package exports, for diffing two builds |
| [`docs/trunet/`](docs/trunet/README.md) | **TRUnet research write-up**: how UT2004 registers hitscan shots, NetBench method, TRUnet evolution, and client trust analysis |
| [`docs/research/`](docs/research/) | Original research notes and benchmark reports |
| [`docs/netbench-showcase.html`](docs/netbench-showcase.html) | Interactive showcase page published at [therealunreal.net/netcode/](https://therealunreal.net/netcode/) |

## TRUnet in one paragraph

TRUnet is built on WSUTComp V34's NewNet server rewind with client-gated, server-bounded improvements: an adaptive headshot tolerance across the ±time search window (`1.45×` head radius grounded, `1.90×` airborne/dodging on LG & Classic Sniper), a tight line-of-sight body near-miss tolerance (`2 UU` grounded, `4 UU` airborne on LG, Classic Sniper and Shock primary), and immediate `ProcessTouch` on rewound projectile pawn hits (Link, Bio, Flak alt, Rocket). All tolerances are gated on hits the shooter's client actually saw, bounded by server geometry, and logged per shot (`TRUNET` telemetry). Live comparison across 13 netcodes: [therealunreal.net/netcode/](https://therealunreal.net/netcode/).

## Building

The build scripts expect a Linux UT2004 server install (`/opt/ut2004`) and build in isolated copies under `/srv/ut-build-*`, so the live server is never touched by a build. See [`mod/README.md`](mod/README.md):

```bash
bash mod/build-fork.sh V34 TRUTAM_v14 TRUUTComp_v14    # fetch upstream tag, apply patches, overlay skin, compile
bash mod/deploy-fork.sh TRUTAM_v14 TRUUTComp_v14       # deploy when the server is empty (or --force)
```

## Upstream and license

- WS3SPN and WSUTComp by zenakuten and contributors: [zenakuten/WS3SPN](https://github.com/zenakuten/WS3SPN), [zenakuten/WSUTComp](https://github.com/zenakuten/WSUTComp) (GPL-3.0). This repo keeps only patches against upstream tags so every change is auditable in isolation.
- Licensed under [GPL-3.0](LICENSE), same as upstream.
