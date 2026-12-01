# MiA NewNet (standalone, from 3SPNv3225PIG)

MiA's servers run ukpiglet's 3SPN fork [3SPNv3225PIG](https://github.com/ukpiglet/3SPNv3225PIG). Its NewNet (ping compensation) lives inside `TAM_Mutator` and the 3SPN game types. The bench runs plain DeathMatch, so these scripts build only the NewNet part as a standalone mutator, the same way the older `MiA_NewNetv4` was built.

Use one package name per upstream commit, e.g. `MiA_NewNet_3e594e7`. Clients cache packages by name and GUID, so never reuse a name.

```bash
git clone https://github.com/ukpiglet/3SPNv3225PIG /tmp/pig            # pin a commit: git -C /tmp/pig checkout <sha>
python3 mod/mia-newnet/port.py /tmp/pig /tmp/mnn MiA_NewNet_3e594e7
ssh ut2004 'rm -rf /tmp/mnn-src && mkdir /tmp/mnn-src'
scp -r /tmp/mnn/MiA_NewNet_3e594e7 mod/mia-newnet/build.sh ut2004:/tmp/mnn-src/
ssh ut2004 'sudo bash /tmp/mnn-src/build.sh /tmp/mnn-src/MiA_NewNet_3e594e7 MiA_NewNet_3e594e7'
```

`build.sh` compiles in `/srv/ut-build-mia` and does not touch `/opt/ut2004`. The bench (`server-bench.sh`) takes the newest `/srv/ut-build-*/System/<package>.u` by itself. Mutator: `MiA_NewNet_3e594e7.NewNetMut`, lineup key `MiA_NewNet_3e594e7`.

## What port.py changes

It copies every upstream `NewNet_*.uc` except `NewNet_ShieldGun`, which is an armor tweak and has no netcode. It then rewrites the 3SPN glue in those files:

| 3SPN | Standalone |
|---|---|
| `TAM_Mutator` (timestamps, `AverDT`, pawn collision copies) | `NewNetMut.uc` in this directory: the NewNet part of `TAM_Mutator`, unchanged logic (10-sample `AverDT`, sent every 20 s) |
| `Misc_BaseGRI(Level.GRI).NewNetExp*` | `class'NewNetMut'.default.NewNetExp*`: config on the server, replicated to clients by the mutator (3SPN replicates it in its GRI) |
| `class'Misc_Player'.static.UseNewNet()` / `bEnableEnhancedNetCode` (the client's 3SPN setting, default on) | always on |
| `Misc_Player.NotifyServerStartFire` (3SPN shot stats) | removed |
| `WeaponFire_*` bases (3SPN accuracy stats), `Freon_BioGlob` (Freon thaw effect) | their stock parents (`SniperFire`, `ShockBeamFire`, `BioGlob`, …) |

The script fails if any 3SPN reference is left. Everything else is upstream code as is.

## Settings

The defaults are 3SPN's (`Team_GameBase`): `NewNetExp=True`, `NewNetExp_HSMult=1.0`, `NewNetExp_ThresholdHS=0.2`, `NewNetExp_ProjMult=-2.0`, `NewNetExp_ThresholdProj=0.045`. To measure other values, set them in `[MiA_NewNet_3e594e7.NewNetMut]` through `/opt/ut2004-bench*/extra-ini/MiA_NewNet_3e594e7.ini`. `NewNetExp=False` is the legacy rewind (delay + 1.75 ticks).

License: the NewNet classes come from UTComp (GPL-2.0-or-later) and keep their headers. The 3SPNv3225PIG repository has no license file of its own.
