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
    elif k in (";RenderDevice", ";ViewportManager"): continue
    out.append(l)
open(f"{sysdir}/BenchClient.ini", "w", encoding="latin-1").write("\n".join(out))
u = open(f"{sysdir}/DefUser.ini", encoding="latin-1").read().split("\n")
u = [f"ConfiguredInternetSpeed={netspeed}" if l.startswith("ConfiguredInternetSpeed=") else l for l in u]
u += ["[Engine.PlayerController]", "bEnableStatsTracking=True", "StatsUsername=trubench", "StatsPassword=trubench-local"]
open(f"{sysdir}/BenchUser.ini", "w", encoding="latin-1").write("\n".join(u))
print("BenchClient.ini fps", fps, "netspeed", netspeed)
