# TRUCompImport: nastavení z jiných UTCompů

Nový hráč má po prvním připojení brightskiny, vynucené modely a barevné jméno tak, jak si je nastavil na jiných serverech. TRUUTComp při svém prvním spuštění (`bFirstRun`, tj. když `TRUUTComp.ini` ještě nemá sekci `[ClientSettings UTComp_Settings]`) přečte ini jiného UTCompu na PC hráče a hodnoty si zkopíruje (fork patch `wsutcomp/0004-import-other-utcomp-settings.patch`, `BS_xPlayer.TRUImportOtherUTComp`).

Server soubory klienta nevidí, čte je klient. UnrealScript neumí za běhu zvolit jiný config soubor, proto pro každý zdroj jeden malý balíček s třídou **`UTComp_Settings`** (stejný název třídy jako v UTCompu) a jiným `Config(...)`: objekt `ClientSettings` pak čte `[ClientSettings UTComp_Settings]` z cizího ini. Do cizích souborů se nikdy nezapisuje.

| Balíček | Čte | Odkud hráč má |
|---|---|---|
| `TRUCompImportV4_v1` | `TRUUTComp_v4.ini` | náš server do v4 (nastavení bylo do v5 per verze balíčku) |
| `TRUCompImport_v1` | `WSUTComp.ini` | WSUTComp V1–V31 = servery s WS3SPN; obsahuje i základ `TRUCompSource` |
| `TRUCompImportOmni_v1` | `UTCompOmni.ini` | UTCompOmni 1.40–1.71 |
| `TRUCompImportUTComp_v1` | `UTComp.ini` | UTComp 1.8c (Deaod) |

Pořadí = priorita. Zdroj se vezme, když tam ten UTComp běžel (`bFirstRun=False`) **a** nastavení se liší od našich výchozích (jinak by vyhrál `TRUUTComp_v4.ini`, který si s výchozími hodnotami uložil každý, kdo u nás byl). Kopíruje se: `bEnemyBasedSkins`, `ClientSkinMode*`, `PreferredSkinColor*`, `*UTCompSkinColor` (i spawn protection), vynucené modely (`b*ModelsForced`, `*ModelName`, `bEnemyBasedModels`), `bEnableDarkSkinning`, barevná jména (`ColorName[20]` = aktivní barvy, seznam `ColoredName`, `CurrentSelectedColoredName`, `bEnableColoredNames*`, `ballowcoloredmessages`). Klíč, který zdroj nemá (UTCompOmni nemá `OnHUD` ani barvy spawn protection), se zkopíruje jako náš výchozí. Upstream při prvním spuštění vypíná vynucené modely, po importu to nedělá.

Log klienta (`UTComp:`): `TRUCompImport: brightskins and colored names from TRUCompImport_v1.UTComp_Settings (1 saved names)`, u ostatních zdrojů `not available` / `never ran on this PC` / `has only default settings`.

Balíčky stahuje klient z redirectu (stovky bajtů). `MutUTComp.AddTRUImportPackages` je přidá do package mapy (načítají se jen na klientovi, sami by v ní nebyli); chybí-li na serveru, zaloguje `TRUCompImport: … missing on the server`. TRUUTComp je importuje (`TRUCompSource`), proto musí být v `System` před buildem forku: `build-ws3spn.sh` je vezme z `/opt/ut2004/System`, jinak z `/srv/ut-build-compimport/System`.

```bash
sudo bash mod/compimport/build.sh       # → /srv/ut-build-compimport/System, na forku nezávisí
```

Nasazení se forkem (v5): `.u` do `/opt/ut2004/System`, `.u.uz2` na redirect, do `ServerPackages` **ne**.

## Nepokryto

- **3SPN v3223 / v3225PIG / vSoL** (`User.ini`, `[<balíček>.Misc_Player]`): barevná jména mají stejný formát, brightskiny jiné schéma (`bUseBrightSkins`, `RedOrEnemy` …). Sekce nese název balíčku, čtečka by musela mít stejný název balíčku.
- **HexedUT**, **UTComp 1.6/1.7a** (jiné schéma, resp. sekce s názvem balíčku), **TUS TAM v4.5** (zdroj není veřejný, formát neznámý).

## Gotchas (ověřeno commandletem na serveru)

- Objekt musí mít outer `None`: `new(self, "ClientSettings")` per-object config **nenačte** (všechny hodnoty výchozí).
- Dva objekty `ClientSettings` v `None` různých tříd vedle sebe nevadí, náš `TRUUTComp.UTComp_Settings` zůstane netknutý.
- `SaveConfig` píše statické pole malými písmeny (`colorname[0]=`), FName je case-insensitive a první pravopis vyhrává; čtení funguje s oběma.

## Ověřeno 24. 10. 2026

Testovací instance, `TRUTAM_t39` + `TRUUTComp_t39` (živý v4 + patche v repu), balíčky jen v `System` (ne v `ServerPackages`), headless klient se smazaným `TRUUTComp.ini` a upraveným `WSUTComp.ini` (skin mode 3, zelení nepřátelé, vynucený Gorge, barevné jméno): klient stáhl všechny 4 balíčky, `TRUUTComp_v4.ini` přeskočil (jen výchozí), import z WSUTComp, vše uložené v `TRUUTComp.ini`, jméno ve scoreboardu barevné.
