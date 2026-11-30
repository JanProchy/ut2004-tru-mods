# Headless UT2004 Client (Screenshots & Automated Tests)

Runs the OldUnreal 3374 Linux client inside Docker with Xvfb + Mesa llvmpipe (EGL), driven by `xdotool` for screenshots and automated online tests.

- Game data: `~/ut2004-client` (~4.1 GB copied from `/opt/ut2004`, not in repo).
- `Dockerfile` image `ut2004-client-shots` (Debian 13; `libopengl0` and `SDL_VIDEO_FORCE_EGL=1` are required).
- `setup-client.py` generates `Client.ini` (SDL, OpenGL, windowed, no audio) and `ClientUser.ini` ("Track Stats" enabled).
- `session.sh` steps: `wait`, `key`, `click`, `clickat x y`, `cmd <console>` (Tab), `con <console>` (grave), `shot <name>`, `log`.
- `run.sh <data> <out> <steps> [URL] [W H]`, `shoot.sh <TRUTAM_tN> <out>` (offline TAM with 9 bots).

```bash
docker build -t ut2004-client-shots tools/client-shots
bash tools/client-shots/shoot.sh TRUTAM_t6 /tmp/shots/t6
bash tools/client-shots/run.sh ~/ut2004-client /tmp/shots/on steps.txt "159.195.136.120:7797"
```

Note: software rendering (`llvmpipe`) runs at low FPS, so animation timings differ from a real GPU.
