# Klient UT2004 bez monitoru (screenshoty)

Fotí vzhled ve hře bez herního PC: klient OldUnreal 3374 (Linux) v Dockeru, Xvfb + Mesa llvmpipe (EGL), klávesy a myš přes xdotool.

- Herní data: `~/ut2004-client` (System, Textures, StaticMeshes, Animations, Sounds, Help, KarmaData, mapy Entry, NoIntro, DM-Rankin, DM-Rankin-FE, DM-Antalus; ~4,1 GB z `/opt/ut2004` na netcupu, není v repu).
- `Dockerfile` obraz `ut2004-client-shots` (Debian 13; `libopengl0` a `SDL_VIDEO_FORCE_EGL=1` jsou nutné, jinak „Couldn't find matching GLX visual“).
- `setup-client.py` vyrobí `Client.ini` (SDL, OpenGL, okno, bez zvuku) a `ClientUser.ini` (zapnuté „Track Stats“, jinak náš server klienta nepustí).
- `session.sh` kroky: `wait`, `key`, `click`, `clickat x y`, `cmd <konzole>` (přes Tab), `shot <název>`, `log`.
- `run.sh <data> <out> <kroky> [URL] [W H]`, `shoot.sh <TRUTAM_tN> <out>` (offline TAM s 9 boty: scoreboard, F7, Ranks, F5).

```bash
docker build -t ut2004-client-shots tools/client-shots
bash tools/client-shots/shoot.sh TRUTAM_t6 /tmp/shots/t6            # balíčky musí být v ~/ut2004-client/System
bash tools/client-shots/run.sh ~/ut2004-client /tmp/shots/on steps.txt "159.195.136.120:7797?password=…"   # online na testovací instanci
```

llvmpipe běží pár snímků za sekundu, časování animací na snímcích proto neodpovídá skutečnému PC.
