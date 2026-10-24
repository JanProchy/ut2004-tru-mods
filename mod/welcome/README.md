# TRUWelcome: uvítání po připojení

Malý klientský balíček: hned po vstupu na server ztmaví obraz, ukáže logo (`brand/logo/the-real-unreal-raster-logo.png`), nápis *THE REAL UNREAL* a řádek `WELCOME, <jméno> - <hra> - <mapa>`; obraz trvá 6 s (odpočet začne až po načtení mapy, `LevelAction == LEVACT_None`) a hraní neblokuje. Znělka *The Black Gate* (15 s, dodal Morte, `brand/ingame/welcome-the-black-gate-15s.wav`, na konci přidaný 0,6 s fade-out) hraje dál přes hru. Nepotřebuje fork WS3SPN, jde nasadit na současný V30.

| Třída | Co dělá |
|---|---|
| `TRUWelcome` | ServerActor; každých 0,5 s najde nové hráče (jen síťové, ne boty a WebAdmin) a každému spawne `TRUWelcomeLink` |
| `TRUWelcomeLink` | replikuje se jen svému hráči; na klientu přidá interakci (jednou) |
| `TRUWelcomeInteraction` | kreslí uvítání v `PostRender`, pustí znělku, pak se odebere |

Hráč si to nastaví v F7 nebo v `System/TRUWelcome.ini`, od `_v5` v sekci `[Player TRUWelcomeSettings]` (bez verze, třída `TRUWelcomeSettings`, stejná je ve forku; do `_v4` `[TRUWelcome_vN.TRUWelcomeInteraction]`): `bShowWelcome`, `bPlayTune`, `RepeatMinutes=60` (uvítání se zopakuje až po hodině, střídání map ho nespouští), `LastShown` (čas posledního zobrazení podle hodin klienta). Přepínač v F7 přibude s forkem.

Zdroje assetů: znělka viz výše a `brand/ingame/welcome_textures.py` (`Emblem.dds` 512×512 a `Title.dds` 1024×256 s nápisem THE REAL UNREAL, DXT5, z `brand/logo`). Vygenerované soubory jsou v `TRUWelcome/Textures` a `TRUWelcome/Sounds`, build je nepotřebuje přegenerovat.

```bash
# assety (lokálně, Docker)
# znělka: ffmpeg afade=t=out (posledních 0,6 s) z brand/ingame/welcome-the-black-gate-15s.wav → Sounds/Welcome.wav
docker run --rm -v $PWD/brand:/brand:ro -v $PWD/mod/welcome/TRUWelcome/Textures:/out python:3.12-slim \
  sh -c 'pip -q install "pillow>=11.2"; python -I /brand/ingame/welcome_textures.py /brand/logo /out; chown -R '$(id -u):$(id -g)' /out'
# build na serveru jako root
bash mod/welcome/build.sh TRUWelcome_v3      # → /srv/ut-build-welcome/System/TRUWelcome_v3.u (+ .uz2)
```

## Nasazení na živý server

```bash
bash mod/welcome/install.sh TRUWelcome_v2   # jen když je server prázdný (jinak --force); restartuje ho
```

Nahraje `.u` do `System`, `.uz2` na redirect, v `TAMServer.ini` nastaví `ServerActors=<balíček>.TRUWelcome` a `ServerPackages=<balíček>` (starší TRUWelcome nahradí a jejich soubory smaže), před a po udělá snapshot konfigurace.

**Nasazeno 24. 10. 2026 02:06: `TRUWelcome_v5`** (nastavení v `[Player TRUWelcomeSettings]`, F7 přepínače z forku v5), od 22. 10. `TRUWelcome_v4` (textury TGA bez otřepů, volba serveru `bAlwaysShow`), předtím `_v2` (nové logo, 6 s) a `_v1` (starý znak, 7 s). Server option: `[TRUWelcome_vN.TRUWelcome] bAlwaysShow=True` ukáže uvítání při každém připojení (zapnuto jen na testu).

## Názvy

- Testovací buildy `TRUWelcome_t1`, `_t2`, …: každý build má jiné GUID, klient s balíčkem stejného jména v cache by dostal chybu nesouladu verzí. Proto každá iterace dostane nové číslo.
- Produkce `TRUWelcome_v1`, `_v2`, … Nikdy ne `RU…`, viz rozhodnutí o prefixu TRU.
- Velikost `_t2`: `.u` 3,2 MB, `.uz2` 2,6 MB (znělka 15 s stereo 44,1 kHz má 2,6 MB a skoro se nekomprimuje; OGG engine umí jen pro hudbu, ne pro zvuky).

## Ověřeno 22. 10. 2026

- `ucc-bin make` na 3374 Linuxu: 0 chyb, 0 varování. DDS (DXT5) i WAV se importují.
- Interaction není Actor, takže v ní nejsou vidět výčty z `Actor` (`ERenderStyle`, `ESoundSlot`): styl se nastavuje číslem (`5` = STY_Alpha, `1` = STY_Normal) a slot zvuku zůstává výchozí.
- `_t2` běžel na testovací instanci (`server/test/setup.sh`), Morte ho schválil; `_v1` jen prodloužilo obraz z 5 na 7 s.
- `_v2` ověřeno online vlastním klientem bez monitoru (`tools/client-shots/`): stažení z redirectu, uvítání s novým logem.
- F7 přepínač uvítání ve forku (`Menu_Settings.WelcomeClassName`) ukazuje na `TRUWelcome_v4`; při nové verzi uvítání upravit i patch 0002.
