# Fork WS3SPN / WSUTComp (Real Unreal)

Upstream: [zenakuten/WS3SPN](https://github.com/zenakuten/WS3SPN) a [zenakuten/WSUTComp](https://github.com/zenakuten/WSUTComp), GPL-3.0. Fork je zatím jen sada patchů proti tagu upstreamu, vlastní GitHub repo zatím nevzniklo.

| Soubor | Co |
|---|---|
| `build-ws3spn.sh` | sestaví oba balíčky ze zdrojáků pod zvolenými názvy (`ucc-bin make` na serveru, kopie `/srv/ut-build-mod`) |
| `build-fork.sh` | stáhne upstream na tagu, aplikuje `patches/`, zavolá `build-ws3spn.sh` |
| `skin/ws3spn/`, `skin/wsutcomp/` | assety Real Unreal, které build přepíše přes upstream (rank ikony `Rank1..30.tga` a `srank-*.dds`, `ScoreBoard.dds`, `Shield.dds`, styly menu); generují je skripty v `brand/ingame/` |
| `patches/ws3spn/0002-real-unreal-skin.patch` | názvy ranků (Meat … Real Unreal), záložka Ranks i s Elo písmeny, barvy scoreboardu a menu |
| `patches/ws3spn/0001-admin-menu-save-applies-and-persists.patch` | F7 admin menu: *Save* nastavení hned aplikuje, uloží (`SaveConfig`) a propíše do GRI; upstream je jen odložil a nikdy neuložil |
| `patches/ws3spn/0003-camper-kick-accessed-none.patch` | `CheckForCampers` (TAM i AM): `PunishCamper` může kempaře vyhodit (`bKickExcessiveCampers`), kick zničí controller i pawna a smyčka pak zapisovala `p.ReWarnTime` přes None (`Accessed None 'P'` v logu, živě 24. 10. 00:03:17, když byl Grizz vyhozen). Další controller se bere před zpracováním, `ReWarnTime` jen pro živého pawna. Živě od v5 (ověřeno jako `TRUTAM_t36` = v4 + 0003) |
| `patches/wsutcomp/0002-shot-telemetry.patch` | telemetrie každé rány LG s NewNetem (řádky `TRUNET` v logu serveru, popis polí v `tools/netbench/README.md`); klient hlásí i viděný headshot. Netcode beze změny (v benchmarku WSUTComp+ = oficiální WSUTComp) |
| `patches/wsutcomp/0003-trunet-v7-head-2.0-body-tolerance.patch` | netcode TRUnet v7 (živě od v4; do 24. 10. jako `patches-wip/0008`), `build-fork.sh` teď staví totéž co živý server |
| `patches/wsutcomp/0004-import-other-utcomp-settings.patch` | první spuštění TRUUTComp převezme brightskiny, vynucené modely a barevná jména z jiného UTCompu na PC hráče (WSUTComp, UTCompOmni, UTComp 1.8c, náš `TRUUTComp_v4.ini`); čtecí balíčky v `compimport/` (viz `compimport/README.md`), `build-ws3spn.sh` je přidá do buildu. Kdo nemá co importovat (hráči z TUS, jejich nastavení přečíst nejde), dostane výchozí vzhled jako nový hráč na TUS. Ověřeno jako `t39`/`t40`, živě od v5 |
| `patches-wip/` | rozpracované úpravy netcode, build je nebere: `0003-delayed-shot-keeps-client-aim.patch` = TRUnet v2, bez měřitelného přínosu; `0004`–`0007` = TRUnet v3–v6 |

## Ověřeno 22. 10. 2026

- Build tagu **V30** ze zdrojáků na serveru (3374 Linux, nativně): 0 chyb, 0 varování.
- Proti oficiálnímu `WS3SPN_V30.zip`: **stejný počet exportů** (WS3SPN 6505, WSUTComp 10893). Rozdíly jen v malých/velkých písmenech názvů (`Textures`/`textures`, `MiniGun`/`Minigun`), bajtkódu pár funkcí (±75 B) a kompresi textur, tedy jiný překladač (Windows 3369 oproti Linux 3374). Velikost −0,35 %.
- Fork s patchem 0001 pod testovacími názvy (`RUTAMtest`, `RUUTCtest`) se přeloží bez chyb.

## ⚠️ Pravidla

- **Nikdy nenasazovat vlastní build pod upstream názvem** (`WS3SPN_V30` apod.). GUID se liší a klient s oficiálním balíčkem by dostal chybu nesouladu verzí. Každý náš build má vlastní název s verzí (`TRUTAM_v1`, `TRUTAM_v2`, …).
- Zdroje jsou Latin-1 (`.vscode/settings.json` upstreamu). Patche tak i ukládat.

## Nasazení

**Na živém serveru od 24. 10. 2026 02:05: `TRUTAM_v5` + `TRUUTComp_v5`** = `build-fork.sh V30` ze všech patchů v `patches/` (v4 + nastavení hráčů přes verze balíčků, oprava kempaře `ws3spn/0003`, import nastavení jiných UTCompů a výchozí vzhled jako TUS `wsutcomp/0004`), k tomu `TRUCompImport*_v1` (`compimport/`, `.u` v `System`, `.uz2` na redirect, ne v `ServerPackages`), `TRUWelcome_v5` (F7 přepínače uvítání v `[Player TRUWelcomeSettings]`) a `TRUiTAM_v3` (proti v5, sekce v2 přejmenovaná, LivesPerRound=3 zůstalo). Server prázdný, 3 restarty. Ověřeno předem na testovací instanci s vydanými balíčky (import z WSUTComp, F7, bez chyb v logu). Hráči z v4 přijdou jednou o ostatní F5/F7 nastavení (v4 je ještě ukládal per verze); brightskiny a barevná jména převezme import z `TRUUTComp_v4.ini`. Návrat: `deploy-fork.sh TRUTAM_v4 TRUUTComp_v4` + `welcome/install.sh TRUWelcome_v4` + `itam/install.sh TRUiTAM_v2`.

⚠️ `ucc dumpint` na `TRUTAM_v5` spadne (`IntExport`, backtrace v `ucc.log`) a u `TRUUTComp_v5` nic nezapíše, `build-ws3spn.sh` to tiše přejde. `.int` v5 vznikly z v4 přejmenováním balíčků (obsah t15 = v4 až na názvy, patche 0003/0004 nepřidávají lokalizované texty). Při dalším buildu `.int` zkontrolovat.

Předtím od 23. 10. 2026 17:46: `TRUTAM_v4` + `TRUUTComp_v4` = v3 + netcode TRUnet v7** (`patches-wip/0008-trunet-v7-head-2.0-body-tolerance.patch`: tolerance hlavy 2,0 poloměru + tolerance těla 10 uu pro rány, které klient viděl jako zásah; výsledky `reports/NetBench 2026-10-23 noc.md`). Sestaveno jako v3 ze stavu nasazení v2 (worktree `e103e84`) + `wsutcomp/0002` + `0008` do `/srv/ut-build-mod` (0 chyb, 0 varování); WSUTComp patche stejné jako bench build `TRUUTComp_t35`. Živý balíček ověřen na benchi (2 × 300 s: 0 unregů, 1,5 % ztracených headshotů, tolerance hlavy 2,0 a pole `md` v TRUNET). Nasazeno `sudo bash deploy-fork.sh TRUTAM_v4 TRUUTComp_v4` (server prázdný, 17 odkazů v `TAMServer.ini`); headless klient se připojil, stáhl oba balíčky z redirectu, bez chyb v logu. Návrat: `sudo bash deploy-fork.sh TRUTAM_v3 TRUUTComp_v3`. Po nasazení sledovat v ut-admin dlaždici „accepted on the client's word“ a označené hráče (podíl `TOL` > 3× bench, tolerance hlavy > 2× bench a nad zbytkem serveru).

**Na živém serveru od 23. 10. 2026 00:35: `TRUTAM_v3` + `TRUUTComp_v3`** = v2 + jen telemetrie `wsutcomp/0002-shot-telemetry.patch` (sestaveno ze stavu nasazení v2, commit `e103e84`; nastavení hráčů přes verze a TRUWelcome_v5 v něm nejsou). Předtím od 22. 10. `TRUTAM_v2` + `TRUUTComp_v2` (v1 téhož večera, v2 opravuje oříznutý název ve štítu skóre). Upstream `WS3SPN_V30`/`WSUTComp_V30` zůstávají v `System` pro návrat, stejně jako v2 (`deploy-fork.sh TRUTAM_v2 TRUUTComp_v2`).

Původní ruční postup (dnes ho dělá `deploy-fork.sh`):

Názvy: `TRUTAM_vN` a `TRUUTComp_vN` (TRU = The Real Unreal; samotné „RU“ v názvu balíčku hráči čtou jako Rusko). Testovací buildy `…_tN` na testovací instanci (`server/test/`).

1. `bash build-fork.sh V30 <WS3SPN název> <WSUTComp název>`
2. `.u`, `.ucl`, `.int` do `/opt/ut2004/System`, `.u.uz2` na redirect (klienti si jednorázově stáhnou ~13 MB).
3. Se zastaveným serverem přepsat v `TAMServer.ini` a `server.env` název balíčku:
   - `UT_GAME` v `server.env`
   - `GameConfig=` v `[xVoting.xVotingHandler]`
   - sekce `[WS3SPN_V30.TeamArenaMaster]`, `[WS3SPN_V30.ArenaMaster]` (CampThreshold=0 …), `[WS3SPN_V30.TAM_Mutator]` (bDisableCameraShake=True …), `[WS3SPN_V30.MapListTeamArenaMaster]`, `[WS3SPN_V30.MapListArenaMaster]` (pool!)
   - `POOL_GAMETYPES` v `admin/agent/ut_agent.py`, `OUR_GAMETYPES` ve frontendu podle názvu třídy (ten se nemění)
4. AntiTCC: vlastní balíčky jsou na serveru, whitelist by neměl být potřeba, ale ověřit v logu.

## Nasazení na živý server (`deploy-fork.sh`)

```bash
bash build-fork.sh V30 TRUTAM_v1 TRUUTComp_v1      # build
bash deploy-fork.sh TRUTAM_v1 TRUUTComp_v1         # jen při prázdném serveru (jinak --force), restart
bash deploy-fork.sh WS3SPN_V30 WSUTComp_V30        # návrat na upstream
```

Skript přejmenuje v `TAMServer.ini` všechny odkazy na dosavadní balíčky (sekce `[…TeamArenaMaster]`, `[…TAM_Mutator]`, `[…MutUTComp]`, GameConfig, maplisty), nastaví `ShortName=The Real Unreal` a `UT_GAME` v `server.env`. Zálohy `*.bak-<čas>` a snapshoty konfigurace před i po. ut-agent bere balíček z `UT_GAME` (od verze 0.8.1 i pool map). Statistiky `WS3SPN_Stats.ini` se nepřejmenovávají (název configu není celé slovo `WS3SPN`), hodnocení hráčů zůstává.

## Nastavení hráčů přes verze balíčků

UnrealScript ukládá config do sekce `[Balíček.Třída]`, takže každá nová verze (`TRUTAM_v2` → `_v3`) by hráčům nastavení vyresetovala. Proto (od patche 0002 z 22. 10. 2026, zatím nenasazeno):

| Co | Kde (klient) | Jak přežije novou verzi |
|---|---|---|
| F5 UTComp (skiny, hitsounds, zaměřovače, HUD…) | `TRUUTComp.ini`, `[ClientSettings UTComp_Settings]`, `[ClientHUDSettings UTComp_HUDSettings]` | `build-ws3spn.sh` dává `Config(WSUTComp)` stálý název bez verze; sekce jsou PerObjectConfig bez názvu balíčku |
| F7 3SPN (24 voleb `Misc_Player` + `Misc_Pawn.bPlayOwnLandings`) | `TRUTAM.ini`, `[Player TRU_PlayerSettings]` | kopie při každé změně (`TRUExportSettings`); nová verze si je při prvním startu načte (`TRUImportSettings`, příznak `bTRUSettingsImported`); zvuky z vlastního balíčku se přemapují na aktuální verzi |
| Uvítání (F7 přepínače, `LastShown`) | `TRUWelcome.ini`, `[Player TRUWelcomeSettings]` | stejná třída `TRUWelcomeSettings` ve forku i v TRUWelcome (od `TRUWelcome_v5`) |

Ověřeno klientem bez monitoru: změna ve `t14` (toggleteaminfo, setsavedspectatespeed 1234, F7 vypnuté uvítání) → `t15` má vše zachované. Přechod z `v2`/`v3` (staré sekce) se jednorázově nepřenese.

⚠️ Fork s touto změnou nasazovat **spolu s `TRUWelcome_v5`**: F7 přepínače už zapisují do `[Player TRUWelcomeSettings]`, které `TRUWelcome_v4` nečte. `build-ws3spn.sh` má navíc `BUILD_DIR=…` pro build vedle jiného (výchozí `/srv/ut-build-mod`).
