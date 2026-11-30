# ut2004-tru-mods

UT2004 server packages, the **TRUnet** Lightning Gun netcode and the **NetBench** hit registration benchmark from **The Real Unreal** (TAM / AM / iTAM, Duel and TDM servers, EU).

Everything targets UT2004 3369/3374 (OldUnreal) dedicated servers. Package names carry a version suffix (`TRUTAM_v8`, `TRUUTComp_v8`, test builds `…_tN`), so a new build never collides with what clients already have cached.

## What is here

| Path | What |
|---|---|
| [`mod/`](mod/README.md) | WS3SPN / WSUTComp fork as a patch series on upstream tags: **TRUTAM** (TAM/AM/Freon game types) and **TRUUTComp** (UTComp with TRUnet), plus build and deploy scripts |
| [`mod/patches/wsutcomp/`](mod/patches/wsutcomp/) | TRUnet: per-shot `TRUNET` telemetry (0002), TRUnet v7 headshot search and tolerances (0003), UTComp settings import (0004) |
| [`mod/patches/ws3spn/`](mod/patches/ws3spn/) | TAM fixes and features: admin menu save, skin and rank titles, camper kick fix, bots, force-res, Elo changes, Speed/Berserk combo fix |
| [`mod/itam/`](mod/itam/README.md) | **TRUiTAM**: instagib Team ArenaMaster with several lives per round |
| [`mod/welcome/`](mod/welcome/README.md) | **TRUWelcome**: short join overlay with emblem, player/game/map line and jingle |
| [`mod/browser/`](mod/browser/README.md) | **TRUBrowser**: server-only package that lists TAM servers in the Deathmatch tab of the server browser |
| [`mod/compimport/`](mod/compimport/README.md) | **TRUCompImport**: first-run import of brightskins, forced models and coloured names from other UTComp installs |
| [`mod/duel/`](mod/duel/README.md) | Duel (1v1) map-vote entry for a shared TAM server |
| [`tools/netbench/`](tools/netbench/README.md) | **NetBench**: automated LG hit registration benchmark (scripted or client target, headless shooter, `tc netem`, per-shot telemetry) |
| [`tools/client-shots/`](tools/client-shots/README.md) | Headless UT2004 client in Docker for screenshots and automated online tests |
| `tools/ueexports.py` | Lists UE2 package exports, for diffing two builds |
| [`docs/trunet/`](docs/trunet/README.md) | **TRUnet research write-up**: how UT2004 registers hitscan shots, NetBench method, TRUnet v1–v7, the final 9-netcode benchmark, other netcodes, client trust |
| [`docs/research/`](docs/research/) | Original research notes and the first night benchmark report |
| [`docs/netbench-showcase.html`](docs/netbench-showcase.html) | Interactive page with the final benchmark data (open locally in a browser) |

## TRUnet in one paragraph

TRUnet is WSUTComp's NewNet ping compensation plus three changes, all gated on the client having seen a hit: a ±time search for headshots, a 2.0× head radius tolerance against the server's head pose, and a 10 UU body tolerance against the rewound collision cylinder. On 145,643 benchmark shots it cut dropped headshots from 24.3 % to 3.7 % and body unregs from 0.39 % to 0.09 % compared to WSUTComp V30, with ghost hits unchanged. Details and all numbers: [`docs/trunet/`](docs/trunet/README.md).

## Building

The build scripts expect a Linux UT2004 server install (`/opt/ut2004`) and build in isolated copies under `/srv/ut-build-*`, so the live server is never touched by a build. See [`mod/README.md`](mod/README.md):

```bash
bash mod/build-fork.sh V30 TRUTAM_v8 TRUUTComp_v8    # fetch upstream tag, apply patches, overlay skin, compile
bash mod/deploy-fork.sh TRUTAM_v8 TRUUTComp_v8       # deploy when the server is empty (or --force)
```

## Upstream and license

- WS3SPN and WSUTComp by zenakuten and contributors: [zenakuten/WS3SPN](https://github.com/zenakuten/WS3SPN), [zenakuten/WSUTComp](https://github.com/zenakuten/WSUTComp) (GPL-3.0). This repo keeps only patches against them.
- Licensed under [GPL-3.0](LICENSE), same as upstream.
