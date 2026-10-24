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

Nasazeno s forkem v5 (24. 10. 2026 02:05): `.u` v `/opt/ut2004/System`, `.u.uz2` na redirectu, v `ServerPackages` **nejsou**.

## Bez importu: výchozí vzhled jako na TUS

Většina hráčů přichází z TUS (TAM v4.5, balíček `TAMv45_Alpha`). TUS má nastavení v `User.ini`, sekce `[TAMv45_Alpha.PlayerSettings]` (brightskiny, nahrazené modely) a `[TAMv45_Alpha.RePlayer]` (barevná jména, stejný formát jako UTComp). Sekce nese název jejich balíčku, takže přečíst by ji šlo jen balíčkem jménem `TAMv45_Alpha`: to neděláme (hráč s jejich balíčkem v `System` by dostal nesoulad verzí a k nám se nepřipojil, a byl by to cizí název). `get ini:…` čte jen vlastnosti tříd, ne libovolné hodnoty (a špatná syntaxe shodí klienta: `Assertion failed: Key != Section`).

Kdo nemá co importovat, dostane proto při prvním spuštění vzhled nového hráče na TUS (`BS_xPlayer.TRUSetTUSLikeSkins`, log `TRUCompImport: nothing to import, TUS-like brightskins`). Výchozí hodnoty TUS vyčtené z jejich `PlayerSettings` (commandlet + `StaticSaveConfig` v kopii buildu, balíček není v repu ani na serveru): `CustomSkinType=ES_Relative`, `bUnlitCharacters=True`, ambient glow 255, nepřátelé + zelená (`CustomEnemySkinColor` G=127), spoluhráči + barva vlastního týmu (`StandardTeamSkinColor`, vlastní barva spoluhráče 0 = vypnutá), spoluhráči jako Gorge (`bReplaceTeammateCharacters=True`), nepřátelé bez náhrady. Na TUS je tělo skin + konstantní barva (`Combiner CO_Add`), tedy totéž co UTComp styl.

| TUS | UTComp (TRUUTComp) |
|---|---|
| relativní barvy | `bEnemyBasedSkins=True`, `bEnemyBasedModels=True` |
| nepřátelé + zelená, unlit | `ClientSkinModeBlueEnemy=3` (UTComp style), `BlueEnemyUTCompSkinColor=(R=0,G=127,B=0)` |
| spoluhráči + barva týmu, unlit | `ClientSkinModeRedTeammate=2` (Brighter Epic: jasná červená/modrá podle týmu) |
| spoluhráči jako Gorge | `bRedTeammateModelsForced=True`, `RedTeammateModelName=Gorge`, `bBlueEnemyModelsForced=False` |

Server musí povolit UTComp styl (`EnableBrightSkinsMode=3` v `[…MutUTComp]`, živě ano). Kdo si na TUS nastavil něco jiného, upraví si to jednou v F5.

## Nepokryto

- **3SPN v3223 / v3225PIG / vSoL** (`User.ini`, `[<balíček>.Misc_Player]`): barevná jména mají stejný formát, brightskiny jiné schéma (`bUseBrightSkins`, `RedOrEnemy` …). Sekce nese název balíčku, čtečka by musela mít stejný název balíčku.
- **HexedUT**, **UTComp 1.6/1.7a** (jiné schéma, resp. sekce s názvem balíčku). **TUS** viz výše.

## Gotchas (ověřeno commandletem na serveru)

- Objekt musí mít outer `None`: `new(self, "ClientSettings")` per-object config **nenačte** (všechny hodnoty výchozí).
- Dva objekty `ClientSettings` v `None` různých tříd vedle sebe nevadí, náš `TRUUTComp.UTComp_Settings` zůstane netknutý.
- `SaveConfig` píše statické pole malými písmeny (`colorname[0]=`), FName je case-insensitive a první pravopis vyhrává; čtení funguje s oběma.

## Ověřeno 24. 10. 2026

Testovací instance, `TRUTAM_t39` + `TRUUTComp_t39` (živý v4 + patche v repu), balíčky jen v `System` (ne v `ServerPackages`), headless klient se smazaným `TRUUTComp.ini` a upraveným `WSUTComp.ini` (skin mode 3, zelení nepřátelé, vynucený Gorge, barevné jméno): klient stáhl všechny 4 balíčky, `TRUUTComp_v4.ini` přeskočil (jen výchozí), import z WSUTComp, vše uložené v `TRUUTComp.ini`, jméno ve scoreboardu barevné.

`TRUTAM_t40` + `TRUUTComp_t40` (navíc výchozí vzhled jako TUS): klient bez jiného UTCompu → `nothing to import, TUS-like brightskins`, hodnoty v `TRUUTComp.ini` podle tabulky; offline s boty ve 3rd person vlastní pawn i spoluhráč jako Gorge, jasně červení, unlit. Spectator v warmupu modely nevynucuje (model se volí při spawnu pawna podle týmu diváka, ten je 255 = všichni nepřátelé).
