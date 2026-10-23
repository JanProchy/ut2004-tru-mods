# TRUiTAM: Instagib TAM se životy

Herní typ pro map vote (zkratka **iTAM**, „Instagib TAM“, prefix DM, stejné mapy jako TAM). Team ArenaMaster s instagibem: každý hráč má v kole **5 životů**. Po smrti se za 1 s sám respawne s 2 s spawn protection (končí i výstřelem), vyřazený je až po ztrátě posledního života. Kolo vyhraje tým, kterému zbude poslední živý hráč.

Malý klientský balíček (~12 KB z redirectu). Hra si ho přidá do package mapy sama (`AddToPackageMap`), v `ServerPackages` není, takže se stahuje jen při hraní iTAM.

| Třída | Co dělá |
|---|---|
| `iTeamArenaMaster` | podtřída `TeamArenaMaster` z forku: životy, respawn (`Killed` s dočasným `bRespawning`, `RestartPlayer` čeká na čas respawnu), výběr místa (`RateRespawnStart`: blízko vlastního týmu, daleko od nepřítele, hlavně mimo jeho dohled; PlayerStart, PathNode i JumpSpot jako v TAM), výbava jen `NewNet_SuperShockRifle` (bez NewNetu `UTComp_SuperShockRifle`) |
| `iTAM_Lives` | replikovaný počet životů jednoho hráče (`PRI`, `Lives`, `MaxLives`); první na klientovi přidá overlay do HUD |
| `iTAM_LivesOverlay` | `HudOverlay` vpravo dole nad municí: „LIVES n“ a čtverečky v barvě týmu, poslední život žlutě „LAST LIFE“, po vyřazení „OUT“. Ukazuje sledovaného hráče (sebe, nebo koho spectuješ) |
| `iTAM_Message` | „4 LIVES LEFT“ / „LAST LIFE“ uprostřed obrazovky po smrti |
| `iTAM_MapList` | vlastní mapový seznam (jako TAM a AM), ut-agent (od 0.12.5) drží všechny tři stejné |

Pravidla navíc proti TAM:

- **Adrenalin vypnutý** (`bAdrenalineEnabled=false`, žádná komba), **Necro vypnuté** natvrdo, `PickupMode=0`.
- **Skóre = fragy** (1 za kill, −1 za sebevraždu). Instagib v `Team_GameBase.ReduceDamageOld` přeskakuje počítání poškození, sloupec Damage je proto 0.
- **Statistiky se nezapisují** (`DisablePersistentStatsForMatch`): ranky, PPR a Elo zůstávají jen z TAM. Scoreboard ukazuje „Stats are disabled“.
- **Overtime = sudden death** (`bSuddenDeathOvertime=True`): v overtimu je každá smrt konečná, jinak by overtime s respawny neskončil.
- Smrt v prvních sekundách kola (TAM respawn okno `bRespawning`) a ve warmupu život nebere, stejně jako v TAM.
- Friendly fire 0 (s instagibem by každý zásah spoluhráče zabil).

Nastavení v `TAMServer.ini`, sekce `[TRUiTAM_vN.iTeamArenaMaster]` (při instalaci kopie TAM sekce): `LivesPerRound=5`, `RespawnDelay=1.0`, `RespawnProtection=2.0`, `bSuddenDeathOvertime=True`, plus všechna TAM nastavení (`SecsPerRound`, `GoalScore`, kempování …). URL volba `?Lives=N`. Server log: `iTAM: <hráč> lost a life, N left`, `… respawned at <místo>`, `… is out`, `round N: 5 lives each`.

```bash
sudo bash mod/itam/build.sh TRUiTAM_v1     # → /srv/ut-build-itam/System, překládá se proti nasazenému forku (UT_GAME)
sudo bash mod/itam/install.sh TRUiTAM_v1   # jen při prázdném serveru (jinak --force), restart
sudo bash mod/itam/install.sh --remove     # iTAM pryč z map vote (sekce v ini zůstanou)
```

⚠️ Balíček je přeložený proti konkrétní verzi forku (`TRUTAM_v4` + `TRUUTComp_v4`). Po nasazení nové verze forku (`deploy-fork.sh`) sestavit a nainstalovat novou verzi TRUiTAM (`TRUiTAM_v2` …), jinak by iTAM dál tahal starý fork a klienti by ho stahovali navíc.

## Ověřeno 23. 10. 2026

- Offline s 5 boty (headless klient se screenshoty, `tools/client-shots`): 5 životů, respawn, „LAST LIFE“, „YOU ARE OUT“, konec kola, v dalším kole zase 5 životů, scoreboard (kills = skóre, stats disabled).
- Online na testovací instanci (6 botů): stažení balíčku z redirectu, replikace životů, respawn s NewNet instagibem. Release `TRUiTAM_v1` s živou konfigurací (bez `ServerPackages`) se stáhne přes `AddToPackageMap`.
- Opraveno během testů: bot nad počet botů se v `RestartPlayer` zruší (Accessed None). Zbývá neškodné `Accessed None 'P'` v `Team_GameBase.CheckForCampers`, když trest za kempování zabije hráče, který se pak respawne.

**Na živém serveru od 23. 10. 2026 22:56: `TRUiTAM_v1`** v map vote (server prázdný, jeden restart).
