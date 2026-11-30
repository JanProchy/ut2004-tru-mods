#!/usr/bin/env python3
"""Prepares Client.ini and ClientUser.ini for the headless client (SDL, OpenGL, WxH window, no audio).
Usage: python3 -I setup-client.py <UT/System> <W> <H>"""
import sys
sysdir, W, H = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(f"{sysdir}/Default.ini", encoding="latin-1").read().split("\n")
out, sec = [], None
for l in lines:
    s = l.strip()
    if s.startswith("["): sec = s
    k = s.split("=")[0]
    if k == "RenderDevice": l = "RenderDevice=OpenGLDrv.OpenGLRenderDevice"
    elif k == "ViewportManager": l = "ViewportManager=SDLDrv.SDLClient"
    elif k == "AudioDevice": l = "AudioDevice=Engine.AudioSubsystem"
    elif k in ("WindowedViewportX", "FullscreenViewportX", "MenuViewportX"): l = f"{k}={W}"
    elif k in ("WindowedViewportY", "FullscreenViewportY", "MenuViewportY"): l = f"{k}={H}"
    elif k == "StartupFullscreen": l = "StartupFullscreen=False"
    elif k in (";RenderDevice", ";ViewportManager"): continue
    elif sec == "[Engine.GameReplicationInfo]" and k == "ShortName": l = "ShortName=The Real Unreal"   # same as on the server
    out.append(l)
open(f"{sysdir}/Client.ini", "w", encoding="latin-1").write("\n".join(out))
u = open(f"{sysdir}/DefUser.ini", encoding="latin-1").read()
# stats-enabled servers require clients to have "Track Stats" enabled
u += "\n[Engine.PlayerController]\nbEnableStatsTracking=True\nStatsUsername=trushots\nStatsPassword=trushots-local\n"
open(f"{sysdir}/ClientUser.ini", "w", encoding="latin-1").write(u)
print("Client.ini", W, "x", H)
