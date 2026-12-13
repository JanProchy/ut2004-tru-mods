# TRUWelcome: Join Welcome Overlay

Small client package that fades in the emblem and the *THE REAL / UNREAL* wordmark (`Textures/`, made by `brand/ingame/welcome_textures.py` in the server repo from `brand/logo/tru-emblem.png` and `tru-wordmark.png`), and `WELCOME, <name> - <game> - <map>` for 6 seconds after map load without blocking input, accompanied by the 15 s welcome jingle (`Sounds/Welcome.wav`).

| Class | Role |
|---|---|
| `TRUWelcome` | `ServerActor` polling every 0.5 s for newly joined human players and spawning `TRUWelcomeLink` |
| `TRUWelcomeLink` | Replicated only to its owning player; attaches `TRUWelcomeInteraction` once |
| `TRUWelcomeInteraction` | Renders the overlay in `PostRender`, plays the jingle, and detaches itself |

Client settings are stored in `System/TRUWelcome.ini` under `[Player TRUWelcomeSettings]` (`bShowWelcome`, `bPlayTune`, `RepeatMinutes=60`, `LastShown`), configurable from the F7 menu. Server option `[TRUWelcome_vN.TRUWelcome] bAlwaysShow=True` forces display on every join (used on the test server).

## Build & Deploy

```bash
# Build on the server as root:
bash mod/welcome/build.sh TRUWelcome_v7      # -> /srv/ut-build-welcome/System/TRUWelcome_v7.u (+ .uz2)
# Deploy to live server (when empty, or --force):
bash mod/welcome/install.sh TRUWelcome_v7
```

Always increment the version suffix (`_vN`, test builds `_tN`) on every new build to avoid client package GUID mismatches.
