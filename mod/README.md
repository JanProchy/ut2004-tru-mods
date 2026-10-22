# Fork WS3SPN / WSUTComp (Real Unreal)

Upstream: [zenakuten/WS3SPN](https://github.com/zenakuten/WS3SPN) a [zenakuten/WSUTComp](https://github.com/zenakuten/WSUTComp), GPL-3.0. Fork je zatím jen sada patchů proti tagu upstreamu, vlastní GitHub repo zatím nevzniklo.

| Soubor | Co |
|---|---|
| `build-ws3spn.sh` | sestaví oba balíčky ze zdrojáků pod zvolenými názvy (`ucc-bin make` na serveru, kopie `/srv/ut-build-mod`) |
| `build-fork.sh` | stáhne upstream na tagu, aplikuje `patches/`, zavolá `build-ws3spn.sh` |
| `skin/ws3spn/`, `skin/wsutcomp/` | assety Real Unreal, které build přepíše přes upstream (rank ikony `Rank1..30.tga` a `srank-*.dds`, `ScoreBoard.dds`, `Shield.dds`, styly menu); generují je skripty v `brand/ingame/` |
| `patches/ws3spn/0002-real-unreal-skin.patch` | názvy ranků (Meat … Real Unreal), záložka Ranks i s Elo písmeny, barvy scoreboardu a menu |
| `patches/ws3spn/0001-admin-menu-save-applies-and-persists.patch` | F7 admin menu: *Save* nastavení hned aplikuje, uloží (`SaveConfig`) a propíše do GRI; upstream je jen odložil a nikdy neuložil |

## Ověřeno 22. 10. 2026

- Build tagu **V30** ze zdrojáků na serveru (3374 Linux, nativně): 0 chyb, 0 varování.
- Proti oficiálnímu `WS3SPN_V30.zip`: **stejný počet exportů** (WS3SPN 6505, WSUTComp 10893). Rozdíly jen v malých/velkých písmenech názvů (`Textures`/`textures`, `MiniGun`/`Minigun`), bajtkódu pár funkcí (±75 B) a kompresi textur, tedy jiný překladač (Windows 3369 oproti Linux 3374). Velikost −0,35 %.
- Fork s patchem 0001 pod testovacími názvy (`RUTAMtest`, `RUUTCtest`) se přeloží bez chyb.

## ⚠️ Pravidla

- **Nikdy nenasazovat vlastní build pod upstream názvem** (`WS3SPN_V30` apod.). GUID se liší a klient s oficiálním balíčkem by dostal chybu nesouladu verzí. Každý náš build má vlastní název s verzí (`TRUTAM_v1`, `TRUTAM_v2`, …).
- Zdroje jsou Latin-1 (`.vscode/settings.json` upstreamu). Patche tak i ukládat.

## Nasazení (zatím neproběhlo)

Názvy: `TRUTAM_vN` a `TRUUTComp_vN` (TRU = The Real Unreal; samotné „RU“ v názvu balíčku hráči čtou jako Rusko). Testovací buildy `…_tN` na testovací instanci (`server/test/`).

1. `bash build-fork.sh V30 <WS3SPN název> <WSUTComp název>`
2. `.u`, `.ucl`, `.int` do `/opt/ut2004/System`, `.u.uz2` na redirect (klienti si jednorázově stáhnou ~13 MB).
3. Se zastaveným serverem přepsat v `TAMServer.ini` a `server.env` název balíčku:
   - `UT_GAME` v `server.env`
   - `GameConfig=` v `[xVoting.xVotingHandler]`
   - sekce `[WS3SPN_V30.TeamArenaMaster]`, `[WS3SPN_V30.ArenaMaster]` (CampThreshold=0 …), `[WS3SPN_V30.TAM_Mutator]` (bDisableCameraShake=True …), `[WS3SPN_V30.MapListTeamArenaMaster]`, `[WS3SPN_V30.MapListArenaMaster]` (pool!)
   - `POOL_GAMETYPES` v `admin/agent/ut_agent.py`, `OUR_GAMETYPES` ve frontendu podle názvu třídy (ten se nemění)
4. AntiTCC: vlastní balíčky jsou na serveru, whitelist by neměl být potřeba, ale ověřit v logu.
