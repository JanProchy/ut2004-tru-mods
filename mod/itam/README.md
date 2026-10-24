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
- **Přechod do druhého týmu uprostřed kola = vyřazení** jako v TAM (jinak by hráč přešel ke silnějšímu týmu se zbytkem životů). `PlayerController.ServerChangeTeam` zabije pawna až po `ChangeTeam`, proto se pamatuje kdo a kdy přešel.

Nastavení v `TAMServer.ini`, sekce `[TRUiTAM_vN.iTeamArenaMaster]` (při instalaci kopie TAM sekce): `LivesPerRound=5`, `RespawnDelay=1.0`, `RespawnProtection=2.0`, `bSuddenDeathOvertime=True`, plus všechna TAM nastavení (`SecsPerRound`, `GoalScore`, kempování …). Životy a spawn protection (i pravidla zápasu a anti-camp z téže sekce) jdou měnit v ut-admin, Rules → záložka **iTAM** (ut-agent od 0.12.7, helper `rules iTAM`). URL volby `?Lives=N` a `?iTAMDebug=1` (= `bDebugLog=True`). Server log: `iTAM: <hráč> lost a life, N left`, `… respawned at <místo>`, `… is out`, `round N: 5 lives each`.

```bash
sudo bash mod/itam/build.sh TRUiTAM_v1     # → /srv/ut-build-itam/System, překládá se proti nasazenému forku (UT_GAME)
sudo bash mod/itam/install.sh TRUiTAM_v1   # jen při prázdném serveru (jinak --force), restart
sudo bash mod/itam/install.sh --remove     # iTAM pryč z map vote (sekce v ini zůstanou)
```

⚠️ Balíček je přeložený proti konkrétní verzi forku (`TRUTAM_v4` + `TRUUTComp_v4`). Po nasazení nové verze forku (`deploy-fork.sh`) sestavit a nainstalovat novou verzi TRUiTAM (`TRUiTAM_v2` …), jinak by iTAM dál tahal starý fork a klienti by ho stahovali navíc.

**Ladicí log** (`bDebugLog`, `?iTAMDebug=1`): ke každému respawnu kolik nepřátel místo vidí, vzdálenost k nejbližšímu nepříteli a spoluhráči a kolik míst bylo mimo dohled; délka spawn protection (nebo „ended early … (fired)“); smrti v overtimu; stav týmů na konci kola. Porušení pravidel hlásí řádkem `debug: VIOLATION …` (respawn na dohled, i když existovalo skryté místo; zabití chráněného hráče; konec kola, když oba týmy ještě mají hráče nebo čekající respawn).

## Ověřeno 23. 10. 2026

- Offline s 5 boty (headless klient se screenshoty, `tools/client-shots`): 5 životů, respawn, „LAST LIFE“, „YOU ARE OUT“, konec kola, v dalším kole zase 5 životů, scoreboard (kills = skóre, stats disabled).
- Online na testovací instanci (6 botů): stažení balíčku z redirectu, replikace životů, respawn s NewNet instagibem. Release `TRUiTAM_v1` s živou konfigurací (bez `ServerPackages`) se stáhne přes `AddToPackageMap`.
- Opraveno během testů: bot nad počet botů se v `RestartPlayer` zruší (Accessed None). `Accessed None 'P'` v `Team_GameBase.CheckForCampers` (trest za kempování hráče zabije nebo vyhodí) opravuje fork patch `ws3spn/0003`, v iTAM od `TRUiTAM_v3`.

### Delší test (v2), headless klient offline s boty, `iTAMDebug=1`

| Běh | Co | Výsledek |
|---|---|---|
| DM-Antalus, 9 botů, do 3 | 73 respawnů, 18 vyřazení, 2 kola s overtimem | 0 porušení; žádný respawn na dohled nepřítele (průměrně 2 900 uu od nepřítele, 400 uu od spoluhráče); protection 2,03–2,13 s, 17× ukončená výstřelem; overtime: 10 smrtí, všechny konečné |
| DM-Rankin-FE, 9 botů, do 2, 40 s kola, OTDamage 40 | celý zápas | 0 porušení, konec zápasu po 4 kolech (2 remízy, kdy overtime zabil všechny), ceremonie, restart |
| `Lives=1` | čistý instagib TAM | žádný respawn, normální vyřazení a konce kol |
| switchteam / spectate uprostřed kola | zneužití | přechod do druhého týmu bral jen 1 život → opraveno (vyřazení); spectate a návrat uprostřed kola nic nedělá |

Opraveno ve v2: postih za dohled nepřítele (−200 000) teď vždycky převáží vzdálenosti (dřív −60 000 a místo na dohled mohlo vyhrát), přechod týmu = vyřazení, opakované resetování životů během odpočtu warmupu. `install.sh` maže starší verze před startem serveru a odstraní jejich záznamy map listu.

**Na živém serveru:** od 23. 10. 2026 22:56 `TRUiTAM_v1`, od 23. 10. 23:51 `TRUiTAM_v2`, od 24. 10. 02:06 `TRUiTAM_v3` (přeložený proti `TRUTAM_v5` + `TRUUTComp_v5`; server prázdný, restart).
