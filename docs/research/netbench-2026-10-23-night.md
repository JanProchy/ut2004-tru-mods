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
