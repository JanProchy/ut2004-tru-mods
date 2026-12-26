# TRUiTAM: Instagib TAM with Lives

Map-vote gametype (**iTAM**, "Instagib TAM", DM prefix, shares the TAM map pool). Team ArenaMaster with instagib where each player starts each round with multiple lives (`LivesPerRound`, default 5; live server uses 3). After dying with lives remaining, the player respawns after 1 s with 2 s of spawn protection (ending early on fire).

Small client package (~12 KB compressed on the redirect), added dynamically via `AddToPackageMap` (not in `ServerPackages`).

| Class | Role |
|---|---|
| `iTeamArenaMaster` | Subclass of `TeamArenaMaster`: lives, delayed respawn, enemy-LOS-aware spawn selection (`RateRespawnStart`), `NewNet_SuperShockRifle` loadout, bad-spawn avoidance (`BadStarts`) |
| `iTAM_Lives` | Replicated per-player lives actor (`PRI`, `Lives`, `MaxLives`); attaches the HUD overlay on clients |
| `iTAM_LivesOverlay` | Bottom-right HUD overlay showing remaining lives, `LAST LIFE`, or `OUT` |
| `iTAM_Message` | Center-screen localized death messages (`4 LIVES LEFT`, `LAST LIFE`) |
| `iTAM_MapList` | Dedicated map list kept in sync with TAM/AM by `ut-agent` |

Key differences from TAM:
- Adrenaline, Necro, pickups, friendly fire, and persistent stats are disabled.
- Score equals frags (`+1` kill, `-1` suicide).
- Overtime is sudden death (`bSuddenDeathOvertime=True`).
- Switching teams mid-round eliminates the player for that round.

Configuration lives in `TAMServer.ini` under `[TRUiTAM_vN.iTeamArenaMaster]` (editable in `ut-admin` → Rules → **iTAM**).

```bash
# before the fork is deployed: build against the fork's own build, then install with the same BUILD_DIR
sudo env FORK_SYSTEM=/srv/ut-build-trunet21/System BUILD_DIR=/srv/ut-build-itam19 \
  bash mod/itam/build.sh TRUiTAM_v19 TRUTAM_v24 TRUUTComp_v24
sudo env BUILD_DIR=/srv/ut-build-itam19 bash mod/itam/install.sh TRUiTAM_v19
sudo bash mod/itam/build.sh TRUiTAM_v6      # builds against the deployed fork (UT_GAME)
sudo bash mod/itam/install.sh TRUiTAM_v6    # installs when server is empty (or --force)
sudo bash mod/itam/install.sh --remove      # removes iTAM from map vote
```

Rebuild and reinstall `TRUiTAM` with a new version number whenever `TRUTAM`/`TRUUTComp` is upgraded.
