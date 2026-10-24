# NetBench: měření registrace zásahů z LG

Opakovatelné měření, kolik zásahů Lightning Gunem, které klient viděl, server opravdu započítal. Slouží jako důkaz pro „abandon all lag.“: stejný scénář lze pustit proti stock netcode, upstream WSUTComp a našemu forku.

## Jak to funguje

- **Server** (netcup, oddělená instance `/opt/ut2004-bench`, port 7807/udp, mimo master servery): DeathMatch s mutátorem `TRUNetBench_tN.NBMut`, volitelně s `TRUUTComp_tN.MutUTComp` (NewNet ping kompenzace).
  - Mutátor najde na mapě dvojici míst s výhledem a volným prostorem pro úkroky (`NBSPOT`), postaví tam střelce a skriptovaný cíl.
  - **Cíl** (`NBTarget`) se dívá na střelce a úkročuje do stran v úsecích náhodné délky, občas s dodgem nebo skokem. Pohyb určuje vlastní generátor, takže stejný `seed` dá stejný pohyb.
  - Poškození se vynuluje (`NBRules`), nikdo neumře, každý zásah do cíle se zapíše jako `NBHIT` (hlava podle typu poškození).
- **Klient** (tento stroj, Docker `ut2004-netbench`, null renderer, volitelně `tc netem` na odchozí provoz): `NBClient` každý snímek míří přesně na cíl tak, jak ho klient zobrazuje. Míří na střed těla, nebo na hlavu podle kosti aktuální animace. Vystřelí, jen když jeho vlastní trace z oka cíl (a hlavu) trefí. Každá rána v `NBSHOT` je tedy rána, kterou by hráč považoval za zásah.
- **Výsledek**: unreg = rány, které klient viděl jako zásah, minus zásahy na serveru. S NewNetem k tomu přibude telemetrie forku (`TRUNET`, viz níže) s důvodem u každé rány.

- **Pohyb střelce** (volitelně, `MOVE=<seed>`): `NBMoveInteraction` na klientu nastavuje osu úkroku (`aStrafe`) stejně jako držená klávesa A/D, takže pohyb jde běžnou predikcí klienta a `ServerMove`. Úseky 0,2–0,9 s, 25 % začíná dodgem (dvojí ťuknutí), po 100 uu od výchozího místa se vrací. Server střelce vrátí na místo, když odejde dál než 450 uu nebo 2 s nevidí cíl (`shooter_resets`). Ovládání přes xdotool se neosvědčilo, hra stisky v kontejneru brala jen někdy.

Omezení: měří se netcode, ne herní mód (DM místo TAM, NewNet zbraně jsou stejné). Klient je jeden, server tak má malou zátěž. `netem` přidává zpoždění jen ve směru klient → server, nad skutečnou trasu (~17 ms ping). Ve stock režimu klient ukazuje cíl s animací běhu dopředu (rotace AI pawna se nereplikuje jako u UTComp), na tělo to vliv nemá.

## Spuštění

```bash
docker build -t ut2004-client-shots tools/client-shots      # jednou
docker build -t ut2004-netbench tools/netbench               # jednou
ssh ut2004 'sudo bash /tmp/netbench/build.sh TRUNetBench_t7' # po změně Classes (run.sh nahraje zdroje do /tmp/netbench)
bash tools/netbench/run.sh newnet-body newnet body 300 "delay 25ms 8ms distribution normal loss 0.5%" 3
bash tools/netbench/matrix.sh 300                             # všechny scénáře ze scenarios.txt
bash tools/netbench/matrix.sh 300 tools/netbench/scenarios-move.txt   # jiná sada
```

- `run.sh <popis> <newnet|stock> <body|head> <sekundy> ["netem"] [seed] [tick] [mapa]`, env `PU` (UTComp balíček; oficiální `WSUTComp_V30` se bere z `/opt/ut2004/System`), `PB` (bench balíček), `MOVE` (seed pohybu střelce), `FPS`, `NETSPEED`, `OUT` (výchozí `~/netbench-results`)
- scénáře (`scenarios*.txt`): řádek = `<popis> <newnet|stock> <body|head> "<netem>" [seed] [UTComp balíček] [seed pohybu]`
- výsledky: `<OUT>/<čas>-<popis>/` (`client.log`, `server.log`, `result.txt`, `result.json`, `run.txt`, `netem.txt`)
- unreg = vystřelené rány klienta (klient střílí jen na cíl) minus zásahy na serveru; headshot lost = rány mířené na hlavu (klient střílí jen při zásahu hlavy) minus headshoty na serveru; 95% interval Wilson
- `analyze.py <adresář>` souhrn znovu spočítá
- server bez benchmarku: `ssh ut2004 'sudo bash /tmp/netbench/server-bench.sh stop'`

Klient potřebuje hru v `~/ut2004-client` (viz `tools/client-shots/README.md`) a mapu DM-Rankin.

## Spuštění z ut-admin (runner)

Netcode benchmark → **Start a session** zařadí sadu scénářů nebo jeden běh do fronty v ut-admin. `runner.py` na tomto stroji (systemd user služba `ut-netbench-runner`, `tools/netbench/ut-netbench-runner.service`) se každých 30 s ptá `POST https://ut-admin.example/api/runner/next` s vlastním tokenem (`data/runner_token` v ut-admin, kopie `~/.config/ut-netbench/runner_token`), pustí `matrix.sh` nebo `run.sh` a výsledek nahlásí `POST /api/runner/done`. Vždy jen jedna úloha; průběh je vidět jako obvykle přes status feed. ut-admin ukazuje, kdy se runner naposledy ozval.

**Sady scénářů** jsou uložené v ut-admin (Netcode benchmark → Scenario sets, editor: tabulka i textový formát souborů `scenarios*.txt`). Sada má 1–4 části, část k běží na bench instanci k a všechny běží současně (`BENCH_INSTANCE=k matrix.sh`, start po 15 s). Runner dostane řádky přímo v úloze (snapshot při zařazení), soubor si zapíše sám a každé pole znovu ověří, protože `matrix.sh` řádky `eval`uje. `status.py` zapíše do feedu `scenario: {name, part, parts, rev}` a ut-admin podle toho u každé session ukáže, kterou sadu použila („edited since“, když se sada od té doby změnila). Starší sety bez tohoto pole se poznají podle labelů běhů (shoda s částí sady, se starší verzí souboru z gitu nebo 60 %+ labelů = „≈“).

`import-scenarios.py` přidá soubory z repa do ut-admin (`<název>-1.txt … -N.txt` = jedna sada s N částmi, prefix `scenarios-`/`scen-` pryč, `scenarios.txt` = `default`); existující názvy nepřepisuje, editace v ut-admin mají přednost.

```bash
python3 -I tools/netbench/import-scenarios.py        # po přidání nového souboru scénářů do repa
systemctl --user enable --now ut-netbench-runner     # jednou (linger je zapnutý)
journalctl --user -u ut-netbench-runner -f
```

## Průběh v ut-admin (status feed)

`matrix.sh` vede `status.py`: `<OUT>/sets/<set id>/status.json` se při startu sady, startu a konci každého běhu a na konci sady zkopíruje na netcup do `/var/lib/ut-netbench/status.json`. ut-agent ho čte (`GET /v1/netbench/status`, živé počty z journalu `ut2004-bench` přes `/v1/netbench/live`) a ut-admin ho ukazuje na https://ut-admin.example/netbench včetně uložené historie sad (stejné `set_id` znovu odeslané s jiným obsahem přepíše uloženou sadu).

Formát: `{schema: 1, set_id, state: running|done|aborted, started, updated, scenario?: {name, part, parts, rev}, runs: [{label, mode, aim, netem, package, netcode, move, secs, state: pending|running|done|failed|skipped, started, finished, dir, result}]}`, `result` = obsah `result.json`: `shots, hits, unreg_pct, unreg_ci, head_shots, head_lost_pct, head_lost_ci, tel {HIT, FIX, UNREG, …, rep0_pct}, ping_ms` (medián), `tick, client_fps, moving_pct, shooter_resets`.

Názvy netcode (`netcode`, `NETCODE` v `status.py`, stejná tabulka v `admin/web/frontend/src/app/netbench/netcodes.ts`): **Stock**, **WSUTComp** (oficiální V30), **WSUTComp+** (náš build s telemetrií, netcode beze změny, `TRUUTComp_t23`), **TRUnet vN** jen pro skutečné úpravy netcode (v1 = `t22`, v2 = `t24`, další = v3).

## Telemetrie TRUNET (fork, patch `mod/patches/wsutcomp/0002-shot-telemetry.patch`)

Jedna řádka v logu serveru na každou ránu LG s NewNetem:

| pole | význam |
|---|---|
| `bel`, `belh` | klient viděl zásah, viděl headshot |
| `res` | `HIT` shoda, `FIX` shoda až po dohledání ±čas, `UNREG` klient zásah, server ne, `GHOST` server zásah, který klient neviděl, `REV` zásah serveru odebrán, protože klient minul, `MISS` |
| `head` | server dal headshot |
| `first` | co trefil první trace ve vypočteném čase (`B` cíl klienta, `P` jiný pawn, `W` svět, `N` nic) |
| `fix` | posun v ms, při kterém dohledání změnilo výsledek |
| `pdt`, `adt` | přetočení v ms, průměrný tick serveru v ms |
| `dly`, `dlyms` | jen TRUnet v2+: rána čekala na refire timer serveru, jak dlouho |
| `rep`, `err` | server použil klientovu pozici oka a míření; vzdálenost klientova a serverova oka v uu (`-1` = odložená rána, kontrola neproběhla a server použil vlastní) |
| `ping`, `sv`, `sph`, `vv`, `vph`, `dist` | ping střelce, rychlost a fyzika střelce a oběti, vzdálenost |

Klient posílá i `belh` (viděl headshot), počítá ho vlastní kopií výpočtu `IsHeadShot`, protože ta v enginu není `simulated` a na klientu pro cizí pawny vůbec neběží.

Na živém serveru z ní půjde počítat míru unregů ze skutečných zápasů (ut-admin, fáze 4).

`mod/patches-wip/0003-delayed-shot-keeps-client-aim.patch` (TRUnet v2) se do buildu nedostane; build-fork.sh bere jen `mod/patches/`.
