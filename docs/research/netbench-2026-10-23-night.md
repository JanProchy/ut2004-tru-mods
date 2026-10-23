# NetBench: noční měření 22./23. 10. 2026

Registrace zásahů Lightning Gunem u osmi netcode, měřeno současně na čtyřech bench instancích (01:50–06:42). Nástroj a metodika: `tools/netbench/README.md`. Data: `~/netbench-results/sets/20261022-2349*`, `20261022-2350*` (stroj, ze kterého se měří), průběh a srovnání v ut-admin (https://ut-admin.example/netbench).

## Podmínky

- 112 běhů po 600 s, **45 757 ran**, 0 chybných běhů, server tick 90 Hz, fps klientů 244–250.
- 7 scénářů × 2 opakování (jiné seedy), všechny netcode každého scénáře ve stejnou chvíli (4 instance paralelně, každý klient vlastní herní adresář).
- `pl-*` = cíl je druhý klient (hráč) se svou sítí a vlastním pohybem; `bot-*` = skriptovaný cíl na serveru. `jit` = 25 ± 8 ms + 0,5 % ztrát na obou klientech, `bad` = pareto 30 ± 15 ms + 1 % shlukových ztrát, `0` = bez přidané latence (skutečná trasa ~17 ms), `move` = střelec úkročuje a dodguje.
- Unreg = rána, kterou klient viděl jako zásah, server nezapočítal. Headshot lost = klient viděl zásah hlavy, server dal jen tělo nebo nic.

## Netcode

| název | co to je |
|---|---|
| WSUTComp+ | oficiální WSUTComp V30 netcode, náš build s telemetrií TRUNET (měří stejně jako oficiální) |
| MiA NewNet | MiA_NewNetv4 (cizí balíček, jen bench): přetočení = změřené zpoždění + 1,75 ticku, jedna trace, bez dohledávání |
| TUS Legacy | vzorec z TUS TAMv45 postavený na WSUTComp+: + 1,75 ticku, bez dohledávání |
| TUS Clamp | TAMv45 „Clamp“: celočíselný `clamp()` na ping/4 → buffer 0, bez dohledávání |
| … + search | totéž s dohledáváním ±čas z WSUTComp (náš hybrid pro srovnání) |
| TRUnet v4 | WSUTComp+ + headshot: dohledání ±čas pro hlavu a tolerance 1,5 poloměru hlavy, pokud klient headshot viděl |
| HexedNET | HexedNET v10rc1 (release, výchozí nastavení) |

## Výsledky (%, ~820 ran v buňce, 95% interval v datech)

| scénář | WSUTComp+ | MiA | TUS Leg. | TUS Leg.+s | TUS Clamp | TUS Clamp+s | TRUnet v4 | HexedNET |
|---|---|---|---|---|---|---|---|---|
| tělo, hráč, jitter | 0.0 | 0.4 | 1.1 | 0.5 | 0.7 | 0.1 | 0.2 | 0.9 |
| tělo, hráč, špatná síť | 0.1 | 0.6 | 1.5 | 0.1 | 1.0 | 0.1 | 0.6 | 0.5 |
| tělo, hráč, bez latence | 0.1 | 0.5 | 0.9 | 0.1 | 1.0 | 0.2 | 0.2 | 0.2 |
| tělo, hráč, střelec v pohybu | 0.4 | 0.4 | 1.5 | 0.2 | 1.2 | 0.4 | 0.6 | 0.9 |
| tělo, bot, jitter | 0.4 | 0.5 | 1.1 | 0.7 | 1.6 | 0.4 | 0.2 | 1.4 |
| míření na hlavu, celá rána ztracena (hráč) | 0.6 | 3.3 | 3.4 | 0.2 | 6.5 | 0.2 | 0.4 | 0.9 |
| míření na hlavu, celá rána ztracena (bot) | 0.9 | 3.0 | 4.0 | 0.7 | 9.8 | 0.7 | 0.5 | 2.0 |
| **headshot ztracen** (hráč) | 26.3 | 47.2 | 29.5 | 37.9 | 29.2 | 28.6 | **7.8** | 28.8 |
| **headshot ztracen** (bot) | 31.3 | 45.1 | 39.0 | 36.4 | 33.7 | 34.6 | **12.0** | 35.3 |

## Závěry

1. **Netcode bez dohledávání ±čas (TUS, MiA) ztrácí 3–10 % ran mířených na hlavu úplně** (paprsek projde hlavou, žádné poškození: typický „unreg“). Stejný vzorec TUS s dohledáváním: 0,2–0,7 %. Na tělo bez dohledávání 1–1,6 %, s ním 0,1–0,4 %. To je nejpravděpodobnější vysvětlení stížností na unregy na TUS.
2. **WSUTComp(+) má na tělo prakticky nulu (0,0–0,4 %)**, TRUnet v4 v rámci šumu stejně (v4 tělo nemění).
3. **TRUnet v4 ztrácí 4–5× méně headshotů než všechny ostatní** (8–12 % proti 26–47 %), i s hráčem jako cílem a jitterem. Headshoty ztrácí všechny netcode kvůli vymyšlené póze hlavy na dedikovaném serveru, ne kvůli lagu.
4. Větší buffer přetočení (MiA, TUS Legacy: +1,75 ticku) zhoršuje headshoty (39–47 %).
5. Telemetrie zbylých unregů na tělo: většinou cíl ve vzduchu (skok, dodge), kde klient svou extrapolací ukázal pozici, kterou server nikdy neměl; žádný posun času ji nenajde. Proto TRUnet v6 (tolerance pro tělo, v testu).

## Výhrady

- Jeden střelec a jeden cíl, server tedy bez zátěže 10–16 hráči; DM místo TAM (stejné NewNet zbraně).
- Střelec míří dokonale na to, co klient zobrazuje; skutečný hráč chybuje víc, unregy se ale počítají jen z ran, které klient viděl jako zásah.
- Všichni klienti vidí stejný model hráče jako server; vynucené modely (UTComp) headshoty v reálu zhorší, zatím neměřeno.
- `TUS Clamp`/`Legacy` jsou vzorce z TAMv45 přenesené na WSUTComp+, ne samotný balíček TUS.

## Navazující ranní sada (06:45–08:34, 4 části současně, ~410 ran na běh)

| otázka | výsledek |
|---|---|
| **Stock vs WSUTComp+, hráč jako cíl** | Stock: unreg **13,1 %** (jitter), **13,6 %** (špatná síť), **18,6 %** (střelec v pohybu), 0,7 % (bez latence); míření na hlavu: 19,1 % ran ztraceno, **68,5 % headshotů ztraceno**. WSUTComp+ ve stejné chvíli: 0,0–1,2 %, headshoty 22,5 %. |
| **Tick 120 vs 90** (WSUTComp+, tělo) | 120 Hz: 1 unreg z 1 638 ran (0,06 %); 90 Hz: 8 z 1 644 (0,5 %). Podíl „odložených“ ran (`rep0`) klesl z ~97 % na ~45 %. Headshoty beze změny (25,6 % vs 22,5 %). Slibné, malý počet ran, CPU serveru při 16 hráčích neověřeno. |
| **TRUnet v4 (1,5 poloměru) vs v5 (2,0)**, headshoty | v5 ztrácí méně: hráč/jitter 1,7 % vs 5,1 %, hráč v pohybu 4,4 % vs 5,9 %, špatná síť 3,7 % vs 6,4 %, bot 6,9 % vs 11,8 %. Tělo beze změny. Větší tolerance = víc důvěry klientovi. |
| **TRUnet v6 (tolerance pro tělo) vs WSUTComp+** | v6: 0 unregů z 2 051 ran, WSUTComp+: 7 z 2 046. ~~Tolerance se ani jednou neuplatnila~~ **Oprava (dopoledne):** uplatnila se 7× (`res=TOL` v logu serveru); `analyze.py` výsledek `TOL` do souhrnu nepočítal, proto chyběl v reportu i v ut-admin. Viz vyrovnávací sada níže. Headshoty v6 4,6–8,1 % (jako v4). |

### Co z toho plyne pro živý server

1. **Ping kompenzace je zásadní**: bez ní (Stock) s hráčem a jitterem 13–19 % unregů a 68 % ztracených headshotů.
2. **Tick 120 vypadá jako levné zlepšení** těla (méně odložených ran); ověřit delším během a zátěží CPU se 16 hráči.
3. **Headshoty**: TRUnet v4 (ověřeno, 6–12 % ztrát) nebo v5 (2–7 %, víc důvěry klientovi). Rozhodnutí o míře důvěry je na provozovateli.
4. ~~TRUnet v6 nepřináší měřitelný efekt~~ (chybný závěr kvůli chybějícímu `TOL` v souhrnu, viz níže).

## Vyrovnávací sada (10:58–12:22, 4 části současně) a souhrn všech dat

Cíl: stejné množství dat pro všechny netcode. 31 běhů po 600 s (0 chybných): TRUnet v6 a v5 doplněny na 2 běhy v každém ze 7 společných scénářů, headshot scénáře „špatná síť“ a „střelec v pohybu“ na 2 běhy pro v4, v5, v6 a WSUTComp+. Stock vynechán (jasně nejhorší), TRUnet v1–v3 ignorovány. Data celkem: noc + ráno + dopoledne, 183 běhů s bench `TRUNetBench_t16`; souhrn skriptem `tools/netbench/pooled.py`.

### Sdružené výsledky (95% interval)

Unreg, 9 scénářů společných pro naše buildy (90 Hz):

| netcode | unreg | ran |
|---|---|---|
| **TRUnet v6** | **0,05 %** [0,02–0,14] | 7 371 |
| TRUnet v4 | 0,33 % [0,23–0,47] | 8 596 |
| TRUnet v5 | 0,35 % [0,24–0,52] | 7 377 |
| WSUTComp+ | 0,38 % [0,29–0,50] | 13 111 |

Headshot ztracen, 4 headshot scénáře společné pro naše buildy:

| netcode | headshot ztracen | headshotů |
|---|---|---|
| **TRUnet v5** | **4,5 %** [3,8–5,2] | 3 272 |
| TRUnet v6 | 7,9 % [7,0–8,8] | 3 266 |
| TRUnet v4 | 8,2 % [7,4–9,1] | 4 083 |
| WSUTComp+ | 23,6 % [22,4–24,9] | 4 489 |

Všech 10 netcode, scénáře, které mají všechny (unreg 7, headshot 2): unreg v6 0,05 %, TUS Clamp+s 0,31 %, v5 0,33 %, v4 0,37 %, TUS Legacy+s 0,38 %, WSUTComp+ 0,39 %, HexedNET 0,95 %, MiA 1,24 %, TUS Legacy 1,92 %, TUS Clamp 3,11 %. Headshot ztracen: v5 5,4 %, v6 8,9 %, v4 9,4 %, WSUTComp+ 26,2 %, TUS Clamp(+s) 31,5 %, HexedNET 32,0 %, TUS Legacy 34,3 %, TUS Legacy+s 37,1 %, MiA 46,2 %.

### Proč (telemetrie TRUNET)

- **Tělo**: ve v6 tolerance 10 uu zachránila **22 ran** (`TOL`), zbyly 3 unregy s nejbližším minutím (`md`) 13, 141 a 154 uu. v4/v5/WSUTComp+ mají 23–48 unregů, všechny s prvním zásahem do světa (`first=W`), cíl napůl na zemi, napůl ve vzduchu. Tolerance tedy chytá většinu zbylých unregů; zbytek je daleko a větší tolerance by ho nezachránila (jen 13 uu by stálo za úvahu).
- **Hlava**: ztracené headshoty ve v4 mají vzdálenost paprsku od odhadu hlavy (`hd`) medián 18 uu, polovina by prošla s tolerancí 2,0 poloměru, a to přesně v5 ukazuje (4,5 % vs 8,2 %). Ve v5 zbylé ztráty mají medián 23 uu, 2/3 cíl ve vzduchu; další zvětšování tolerance už znamená uznat hlavu paprsku, který jde vedle hlavy, a riziko zneužití roste rychleji než přínos.
- Tolerance hlavy (v5) a těla (v6) jsou na sobě nezávislé (různé větve kódu, obě jen pro rány, které klient viděl jako zásah), takže se efekty mají sčítat.

### Doporučení

1. **Postavit TRUnet v7 = v4 + tolerance hlavy 2,0 poloměru (v5, patch 0006) + tolerance těla 10 uu (v6, patch 0007).** Očekávání: unreg ~0,05 %, ztracené headshoty ~4,5 % (WSUTComp dnes 0,4 % a 24 %).
2. **Ověřit v7 jednou sadou** (~1 h, 4 benche): v7 v 9 scénářích × 2 a WSUTComp+ jako reference ve stejnou chvíli. Projít `TOL` a `hd` v telemetrii.
3. **Před nasazením na živý server**: tolerance věří tvrzení klienta („viděl jsem zásah“), upravený klient by ho mohl posílat vždy. Hranice je pevná (10 uu od těla, 2 poloměry hlavy), ale na živém serveru sledovat podíl `TOL` a tolerančních headshotů na hráče v ut-admin (bench: `TOL` ~0,3 % ran); výrazně vyšší podíl u jednoho hráče = podezření.
4. **Zátěž**: bench je 1 na 1. Před nasazením krátký test se zaplněným serverem (CPU, tick) a delší ověření ticku 120 (zatím jen 1 běh na scénář, slibné na tělo, CPU neověřeno).
5. **Ukončit**: Stock, MiA, TUS a HexedNET jsou změřené dost (všechny horší než WSUTComp na headshoty, bez dohledávání ±čas i na tělo); v5 a v6 samostatně dál netestovat, jen v7.

## Ověřovací sada TRUnet v7 (13:21–17:11)

**TRUnet v7** = v6 s tolerancí hlavy 2,0 poloměru, tedy tolerance hlavy z v5 + tolerance těla 10 uu z v6 (`mod/patches-wip/0008-trunet-v7-head-2.0-body-tolerance.patch`, bench build `TRUUTComp_t35`).

- 88 běhů po 600 s, 0 chybných. 11 scénářů (dosavadních 9 + špatná síť se střelcem v pohybu, tělo i hlava) × 2 nové seedy.
- V každém kole běžely **současně** v7, v6, v5 a WSUTComp+ (= netcode dnešního živého serveru), netcode se mezi bench instancemi střídaly. Na netcode ~9 000 ran, ~4 100 headshotů.
- **Ztracené poškození** (nový celkový ukazatel, i v ut-admin jako „overall“): podíl poškození, které klient viděl a server neudělil; LG tělo 70, hlava 140, unreg ztratí celou ránu, ztracený headshot polovinu: (unregy + ztracené headshoty) / (viděné zásahy + viděné headshoty).

| netcode | unreg | headshot ztracen | ztracené poškození |
|---|---|---|---|
| **TRUnet v7** | **0,17 %** [0,10–0,27] | **4,9 %** [4,3–5,6] | **1,64 %** [1,44–1,87] |
| TRUnet v5 | 0,36 % [0,25–0,50] | 4,2 % [3,6–4,8] | 1,54 % [1,35–1,77] |
| TRUnet v6 | 0,13 % [0,08–0,23] | 6,9 % [6,2–7,7] | 2,24 % [2,00–2,51] |
| WSUTComp+ (live) | 0,48 % [0,35–0,64] | 27,0 % [25,6–28,4] | 8,74 % [8,27–9,24] |

Se všemi daty dne (271 běhů, 9 společných scénářů): unreg v6 0,09 %, v7 0,14 %, v4 0,33 %, v5 0,35 %, WSUTComp+ 0,41 %; headshot ztracen v5 4,3 %, v7 4,9 %, v6 7,5 %, v4 8,2 %, WSUTComp+ 24,8 %; ztracené poškození v5 1,57 %, v7 1,61 %, v6 2,37 %, v4 2,87 %, WSUTComp+ 7,11 %.

### Závěr

1. **v7 je jediný build v nejlepší skupině v obou ukazatelích**: unregy jako v6 (polovina oproti v5 a WSUTComp+), headshoty jako v5 (intervaly se překrývají). V žádném z 11 scénářů není jasně horší než v5, v6 ani WSUTComp+.
2. **Proti dnešnímu živému serveru** (WSUTComp+): ztracené poškození **5,3× nižší** (1,6 % vs 8,7 %), ztracené headshoty 27 % → 5 %, unregy 0,48 % → 0,17 %.
3. Celkově (ztracené poškození) je v7 statisticky stejně dobrý jako v5: ukazatel táhnou headshoty, unregy jsou malá část. v7 navíc proti v5 odstraní zhruba polovinu unregů (celá ztracená rána, nejvíc frustrující případ).
4. Headshoty v7 vycházejí o 0,6–0,7 pp hůř než v5, v obou datových sadách, ale v rámci šumu (z ≈ 1,6). Mechanismus v kódu není: tolerance těla se volá jen když server nenašel žádný zásah, rány trefující tělo místo hlavy neovlivní.
5. Zbylé unregy ve v7 (11): minutí 10–36 uu (6) a 120–300 uu (5), vždy první trace do světa (`first=W`); větší tolerance těla by přidala jen pár ran a víc důvěry klientovi.

### Doporučení pro živý server

**Nasadit TRUnet v7** (živý název `TRUUTComp_v4`, sestavený ze stavu dnešního nasazení v3 + patch 0008). Před nasazením / s ním:

1. **Sledování zneužití**: obě tolerance věří tvrzení klienta („viděl jsem zásah“). Hranice je pevná (10 uu od těla, 2 poloměry hlavy), ale upravený klient by tvrzení mohl posílat vždy. Live telemetrie v ut-admin zatím `TOL` ani toleranční headshoty nepočítá → doplnit podíl `TOL` a tolerančních headshotů na hráče (bench v7: `TOL` 0,36 % ran; headshoty uznané až dodatečnou kontrolou, `hd` ≥ 0, ~24 % viděných headshotů) a upozornit na výrazné odchylky.
2. **Zátěž**: bench je 1 na 1; po nasazení sledovat tick a CPU serveru při plném serveru (tolerance těla přidává ~13 přetočení a výpočtů vzdálenosti, bez trace, jen u ran, které server nenašel, tj. < 1 % ran).
3. **Návrat**: `deploy-fork.sh TRUTAM_v3 TRUUTComp_v3` (stejný postup jako dosud).
4. Dál netestovat v4–v6 samostatně; další benchmark až s novým nápadem (např. tick 120 delším během).

### Nasazeno

23. 10. 2026 17:46: **TRUnet v7 na živém serveru** jako `TRUTAM_v4` + `TRUUTComp_v4` (= v3 + patch 0008). Balíček ověřen předem na benchi (0 unregů, 1,5 % ztracených headshotů) a po nasazení připojením headless klienta (stažení z redirectu, bez chyb). ut-admin: živá LG telemetrie má referenci bench TRUnet v7 (a pro srovnání WSUTComp) a hlídání zneužití tolerancí (podíl `TOL` a tolerančních headshotů na hráče). Návrat: `deploy-fork.sh TRUTAM_v3 TRUUTComp_v3`.
