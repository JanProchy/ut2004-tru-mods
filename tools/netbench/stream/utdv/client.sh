#!/bin/bash
# UTDV stream: spectator client on Xvfb :1, rendered on the GPU via VirtualGL EGL, sound to the private
# PulseAudio of utdv-stream-pulse. Runs as user ut.
export HOME=/mnt/data/stream/home DISPLAY=:1 VGL_DISPLAY=egl VGL_FPS=${VGL_FPS:-60}
export PULSE_SERVER=unix:/mnt/data/stream/run/pulse.sock ALSOFT_DRIVERS=pulse
TARGET=${TARGET:-159.195.136.120:7807}
# display :1 is utdv-stream-xvfb.service, so restarting the client never takes the stream's display away
for i in $(seq 1 20); do [[ -S /tmp/.X11-unix/X1 ]] && break; sleep 1; done
cd /mnt/data/stream/UT2004/System
# StreamConsole reconnects to this address by itself whenever the bench server restarts
printf '[TRUNetBenchStreamCam.StreamConsole]\nStreamServer=%s\n' "$TARGET" > StreamCam.ini
exec nice -n 10 vglrun ./ut2004-bin "$TARGET?SpectatorOnly=1" ini=Stream.ini userini=StreamUser.ini -nohomedir log=/mnt/data/stream/client.log
