# TRUCompImport: Import Settings from Other UTComp Installs

On a player's first join (`bFirstRun` in `TRUUTComp.ini`), `TRUUTComp` imports brightskins, forced models, and colored names from any existing UTComp config on the client's machine (fork patch `wsutcomp/0004-import-other-utcomp-settings.patch`, `BS_xPlayer.TRUImportOtherUTComp`).

Because UnrealScript cannot dynamically choose a config filename at runtime, each source is a tiny client package containing a `UTComp_Settings` class with a different `Config(...)` target (read-only, never writes to third-party `.ini` files):

| Package (priority order) | Reads | Source |
|---|---|---|
| `TRUCompImportV4_v1` | `TRUUTComp_v4.ini` | Legacy versioned config from our server up to v4 |
| `TRUCompImport_v1` | `WSUTComp.ini` | WSUTComp V1–V31 (WS3SPN servers); also provides `TRUCompSource` base class |
| `TRUCompImportOmni_v1` | `UTCompOmni.ini` | UTCompOmni 1.40–1.71 |
| `TRUCompImportUTComp_v1` | `UTComp.ini` | UTComp 1.8c (Deaod) |

If no prior UTComp config with non-default settings is found (e.g. players coming from TUS), `BS_xPlayer.TRUSetTUSLikeSkins` applies TUS-like defaults (`bEnemyBasedSkins=True`, green unlit enemies in UTComp style, bright team-colored Gorge teammates).

Packages are added dynamically via `MutUTComp.AddTRUImportPackages` (not in `ServerPackages`).

```bash
sudo bash mod/compimport/build.sh   # -> /srv/ut-build-compimport/System/TRUCompImport*_v1.{u,u.uz2,ucl,int}
```
