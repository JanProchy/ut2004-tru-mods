# TRUBrowser: server v záložce Deathmatch

Malý balíček jen pro server (hráči nic nestahují): server browser ukáže server pod jiným typem hry, výchozí je **xDeathMatch**. Záložku Deathmatch má každý klient, kdežto filtr TeamArenaMaster jen ti, kdo mají TAM nainstalovaný sami. Na 333networks bylo 23. 10. 2026 v DM 297 serverů, v TAM 17. Stejně to dělá několik dalších TAM serverů (ComboWhore Quebec TAM, SillyHatsOnly TAMv4.5, Fungus).

| Třída | Co dělá |
|---|---|
| `TRUBrowser` | ServerActor; do řetězu mutátorů přidá `TRUBrowserMut`. Config `[TRUBrowser_vN.TRUBrowser]`: `ReportAs=xDeathMatch`, `ForGames=TeamArenaMaster`, `ForGames=ArenaMaster` |
| `TRUBrowserMut` | `GetServerDetails`: `MasterServerUplink` volá nejdřív `GameInfo.GetServerInfo` (vyplní `GameType` názvem třídy) a pak `GetServerDetails` všech mutátorů. Ten tady typ přepíše a skutečný uloží do pravidel jako `GameType=TeamArenaMaster`. Sám se v seznamu mutátorů neukáže. Jiné typy (např. CTF z hlasování) nechá být |

Týká se hlášení master serverům i UDP dotazu (port 7778). Hra sama, hlasování ani mapy se nemění. ut-agent (od 0.12.4) bere skutečný typ z pravidla `GameType` a ten z browseru vrací jako `listed_as`.

```bash
sudo bash mod/browser/build.sh TRUBrowser_v2      # → /srv/ut-build-browser/System/TRUBrowser_v2.u
sudo bash mod/browser/install.sh TRUBrowser_v2    # jen při prázdném serveru (jinak --force), restart
sudo bash mod/browser/install.sh --remove         # návrat: server zase jako TeamArenaMaster
GT=xDeathMatch python3 -I tools/master_list.py ut2004master.333networks.com 159.195.136.120   # kontrola výpisu
```

**Nasazeno 23. 10. 2026 21:48: `TRUBrowser_v2`** (v1 o minutu dřív, bez pravidla `GameType`). Do 2 minut v xDeathMatch na 333networks, OpenSpy, frag-net a errorist, v TeamArenaMaster už není.

⚠️ Zkouška na testovací instanci s `MasterServerLauncher` (i s `DoUplink=False`) zabrala dotazový port **7778 živého serveru** (testovací instance odpovídala místo něj), proto ji zastavit hned po kontrole. Výchozí `server/test/setup.sh` launcher vynechává, tam problém není.
