#!/bin/bash
# UTDV stream: spectator client on Xvfb :1, rendered on the GPU via VirtualGL EGL, sound to the private
# PulseAudio of utdv-stream-pulse. Runs as user ut.
export HOME=/mnt/data/stream/home DISPLAY=:1 VGL_DISPLAY=egl VGL_FPS=${VGL_FPS:-60}
export PULSE_SERVER=unix:/mnt/data/stream/run/pulse.sock ALSOFT_DRIVERS=pulse
TARGET=${TARGET:-159.195.136.120:7807}
pgrep -u ut -f "Xvfb :1 " >/dev/null || { Xvfb :1 -screen 0 1920x1080x24 -nolisten tcp >/mnt/data/stream/xvfb.log 2>&1 & sleep 1; }
cd /mnt/data/stream/UT2004/System
exec nice -n 10 vglrun ./ut2004-bin "$TARGET?SpectatorOnly=1" ini=Stream.ini userini=StreamUser.ini -nohomedir log=/mnt/data/stream/client.log
