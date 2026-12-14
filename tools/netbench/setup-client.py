#!/usr/bin/env python3
"""Writes BenchClient.ini and BenchUser.ini for the bench client: null renderer, small window, no sound,
frame rate cap, netspeed, Track Stats on (our servers require it).
Usage: python3 -I setup-client.py <UT/System> <fps cap> <netspeed>"""
import sys
sysdir, fps, netspeed = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(f"{sysdir}/Default.ini", encoding="latin-1").read().split("\n")
out, sec = [], None
for l in lines:
    s = l.strip()
    if s.startswith("["): sec = s
    k = s.split("=")[0]
    if k == "RenderDevice": l = "RenderDevice=Engine.NullRenderDevice"
    elif k == "ViewportManager": l = "ViewportManager=SDLDrv.SDLClient"
    elif k == "AudioDevice": l = "AudioDevice=Engine.AudioSubsystem"
    elif k in ("WindowedViewportX", "FullscreenViewportX", "MenuViewportX"): l = f"{k}=320"
    elif k in ("WindowedViewportY", "FullscreenViewportY", "MenuViewportY"): l = f"{k}=240"
    elif k == "StartupFullscreen": l = "StartupFullscreen=False"
    elif sec == "[Engine.LevelInfo]" and k == "MaxClientFrameRate": l = f"MaxClientFrameRate={fps}"
    # the online cap that applies is MaxOnlineFrameRate (250 by default); raised only for caps above it
    elif k == "MaxOnlineFrameRate" and int(fps) > 250: l = f"MaxOnlineFrameRate={fps}"
    elif k in (";RenderDevice", ";ViewportManager"): continue
    out.append(l)
# the Linux client reads its cap from [SDLDrv.SDLClient] (not in Default.ini: class default 250, written back on exit);
# a key already in that section was rewritten above
if int(fps) > 250:
    i = next((n for n, l in enumerate(out) if l.strip() == "[SDLDrv.SDLClient]"), None)
    if i is None:
        out += ["", "[SDLDrv.SDLClient]", f"MaxOnlineFrameRate={fps}"]
    else:
        end = next((n for n in range(i + 1, len(out)) if out[n].startswith("[")), len(out))
        if not any(l.split("=", 1)[0].strip() == "MaxOnlineFrameRate" for l in out[i + 1:end]):
            out.insert(i + 1, f"MaxOnlineFrameRate={fps}")
open(f"{sysdir}/BenchClient.ini", "w", encoding="latin-1").write("\n".join(out))
u = open(f"{sysdir}/DefUser.ini", encoding="latin-1").read().split("\n")
u = [f"ConfiguredInternetSpeed={netspeed}" if l.startswith("ConfiguredInternetSpeed=") else l for l in u]
u += ["[Engine.PlayerController]", "bEnableStatsTracking=True", "StatsUsername=trubench", "StatsPassword=trubench-local"]
open(f"{sysdir}/BenchUser.ini", "w", encoding="latin-1").write("\n".join(u))
print("BenchClient.ini fps", fps, "netspeed", netspeed)
