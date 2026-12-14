# TRUWelcome: Join Welcome Overlay

Small client package that fades in the emblem (`Textures/Emblem.tga`, made by `brand/ingame/welcome_textures.py` in the server repo from `brand/logo/tru-emblem.png`) with a small letter-spaced *THE REAL UNREAL*, `Welcome, <name>` and `<game> / <map>` in the engine font for 6 seconds after map load without blocking input, accompanied by the 15 s welcome jingle (`Sounds/Welcome.wav`).

| Class | Role |
|---|---|
| `TRUWelcome` | `ServerActor` polling every 0.5 s for newly joined human players and spawning `TRUWelcomeLink` |
| `TRUWelcomeLink` | Replicated only to its owning player; attaches `TRUWelcomeInteraction` once |
| `TRUWelcomeInteraction` | Renders the overlay in `PostRender`, plays the jingle, and detaches itself |

Client settings are stored in `System/TRUWelcome.ini` under `[Player TRUWelcomeSettings]` (`bShowWelcome`, `bPlayTune`, `RepeatMinutes=60`, `LastShown`), configurable from the F7 menu. Server option `[TRUWelcome_vN.TRUWelcome] bAlwaysShow=True` forces display on every join (used on the test server).

## Build & Deploy

```bash
# Build on the server as root:
bash mod/welcome/build.sh TRUWelcome_v10      # -> /srv/ut-build-welcome/System/TRUWelcome_v10.u (+ .uz2)
# Deploy to the live servers:
bash mod/welcome/install.sh TRUWelcome_v10    # TAM, Duel and TDM; skips a server with players unless --force
```

Always increment the version suffix (`_vN`, test builds `_tN`) on every new build to avoid client package GUID mismatches.
